"""Integration tests for filemanager views, permissions, CSRF, and endpoints."""

import io
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.template import Context, Template
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import translation

User = get_user_model()


class FileManagerViewTests(TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.staff_user = User.objects.create_user(
            username="staff", password="secret", is_staff=True
        )
        self.normal_user = User.objects.create_user(
            username="regular", password="secret", is_staff=False
        )
        self.override = override_settings(FILEMANAGER_ROOT_PATH=str(self.root))
        self.override.enable()
        self.g3w_override = override_settings(FILEMANAGER_G3W_MODE=False)
        self.g3w_override.enable()

    def tearDown(self):
        self.g3w_override.disable()
        self.override.disable()
        self.tmp_dir.cleanup()

    def test_authentication_and_staff_permissions(self):
        index_url = reverse("filemanager-home")
        list_url = reverse("filemanager-api-list")

        # Anonymous user
        self.assertEqual(self.client.get(index_url).status_code, 302)
        self.assertEqual(self.client.get(list_url).status_code, 401)

        # Authenticated non-staff user
        self.client.force_login(self.normal_user)
        self.assertEqual(self.client.get(index_url).status_code, 403)
        self.assertEqual(self.client.get(list_url).status_code, 403)

        # Staff user
        self.client.force_login(self.staff_user)
        resp = self.client.get(index_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "fb-config-data")
        self.assertContains(resp, "vendor/codemirror/lib/codemirror.js")
        self.assertContains(resp, "vendor/codemirror/mode/python/python.js")

    def test_existing_filemanager_home_uses_new_api(self):
        self.assertEqual(reverse("filemanager-home"), "/filemanager/")
        self.client.force_login(self.staff_user)
        response = self.client.get(reverse("filemanager-home"))
        self.assertContains(response, "data-fb-app")
        self.assertContains(response, reverse("filemanager-api-list"))
        self.assertEqual(self.client.get(reverse("filemanager-api-list")).status_code, 200)

    def test_legacy_readfolder(self):
        url = reverse("filemanager-logic")
        self.assertEqual(url, "/filemanager/api/files/")
        self.assertEqual(self.client.get(url, {"mode": "readfolder", "path": "/"}).status_code, 401)
        self.client.force_login(self.normal_user)
        self.assertEqual(self.client.get(url, {"mode": "readfolder", "path": "/"}).status_code, 403)
        self.client.force_login(self.staff_user)
        (self.root / "example.txt").write_text("example")
        self.assertEqual(
            self.client.get(url, {"mode": "readfolder", "path": "/"}).json()["data"],
            [{"id": "/example.txt"}],
        )
        (self.root / "folder").mkdir()
        (self.root / "folder" / "example.txt").write_text("example")
        self.assertEqual(
            self.client.get(url, {"mode": "readfolder", "path": "/"}).json()["data"],
            [{"id": "/folder/"}, {"id": "/example.txt"}],
        )
        self.assertEqual(
            self.client.get(url, {"mode": "readfolder", "path": "/folder/"}).json()["data"],
            [{"id": "/folder/example.txt"}],
        )
        self.assertEqual(self.client.get(url, {"mode": "delete"}).status_code, 400)
        self.assertEqual(
            self.client.get(url, {"mode": "readfolder", "path": "/../"}).status_code, 400
        )

    @override_settings(
        FILEMANAGER_PERMISSION_CHECK="filemanager.permissions.is_authenticated_user"
    )
    def test_custom_permission_check_setting(self):
        self.client.force_login(self.normal_user)
        resp = self.client.get(reverse("filemanager-api-list"))
        self.assertEqual(resp.status_code, 200)

    def test_g3w_roles_and_editor_isolation(self):
        configs = ModuleType("usersmanage.configs")
        configs.G3W_EDITOR1 = "Editor Level 1"
        configs.G3W_EDITOR2 = "Editor Level 2"
        usersmanage = ModuleType("usersmanage")
        usersmanage.configs = configs
        editor1 = User.objects.create_user(username="editor1")
        editor2 = User.objects.create_user(username="editor2")
        admin = User.objects.create_superuser(username="admin", password="secret")
        editor1_group, _ = Group.objects.get_or_create(name=configs.G3W_EDITOR1)
        editor2_group, _ = Group.objects.get_or_create(name=configs.G3W_EDITOR2)
        editor1.groups.add(editor1_group)
        editor2.groups.add(editor2_group)
        (self.root / "shared.txt").write_text("admin")
        endpoints = [
            ("index", "get"), ("api-list", "get"), ("api-tree", "get"),
            ("api-mkdir", "post"), ("api-upload", "post"), ("api-rename", "post"),
            ("api-transfer", "post"), ("api-delete", "post"), ("api-content", "get"),
            ("api-content", "post"), ("api-download", "get"), ("api-zip", "post"),
        ]

        with override_settings(FILEMANAGER_G3W_MODE=True), \
             patch.dict("sys.modules", {"usersmanage": usersmanage, "usersmanage.configs": configs}):
            for name, method in endpoints:
                url = reverse("filemanager-home" if name == "index" else f"filemanager-{name}")
                with self.subTest(role="anonymous", endpoint=name, method=method):
                    self.client.logout()
                    response = getattr(self.client, method)(url)
                    self.assertEqual(response.status_code, 302 if name == "index" else 401)
                with self.subTest(role="staff viewer", endpoint=name, method=method):
                    self.client.force_login(self.staff_user)
                    self.assertEqual(getattr(self.client, method)(url).status_code, 403)

            for editor in (editor1, editor2):
                with self.subTest(role=editor.username):
                    self.client.force_login(editor)
                    self.assertEqual(self.client.get(reverse("filemanager-home")).status_code, 200)
                    response = self.client.post(
                        reverse("filemanager-api-content"),
                        data=json.dumps({"action": "create", "name": "own.txt", "content": editor.username}),
                        content_type="application/json",
                    )
                    self.assertEqual(response.status_code, 201)
                    self.assertEqual((self.root / editor.username / "own.txt").read_text(), editor.username)
                    self.assertEqual(
                        self.client.get(reverse("filemanager-api-list")).json()["entries"][0]["name"],
                        "own.txt",
                    )
                    self.assertEqual(
                        self.client.get(
                            reverse("filemanager-logic"), {"mode": "readfolder", "path": "/"}
                        ).json()["data"],
                        [{"id": "/own.txt"}],
                    )
                    self.assertNotEqual(
                        self.client.get(reverse("filemanager-api-content"), {"path": "../shared.txt"}).status_code,
                        200,
                    )

            self.client.force_login(admin)
            self.assertEqual(
                {entry["name"] for entry in self.client.get(reverse("filemanager-api-list")).json()["entries"]},
                {"shared.txt", "editor1", "editor2"},
            )
            admin.groups.add(Group.objects.get(name=configs.G3W_EDITOR1))
            self.assertEqual(self.client.get(reverse("filemanager-api-list")).json()["entries"], [])

            with override_settings(FILEMANAGER_PERMISSION_CHECK="filemanager.permissions.is_authenticated_user"):
                self.client.force_login(self.staff_user)
                self.assertEqual(self.client.get(reverse("filemanager-api-list")).status_code, 403)

            self.client.force_login(editor1)
            with override_settings(FILEMANAGER_ROOT_PATH=None, DATASOURCE_PATH=str(self.root)):
                response = self.client.get(reverse("filemanager-api-content"), {"path": "own.txt"})
                self.assertEqual(response.json()["entry"]["content"], "editor1")
                response = self.client.get(
                    reverse("filemanager-api-content"), {"path": "../editor2/own.txt"}
                )
                self.assertNotEqual(response.status_code, 200)

            with override_settings(FILEMANAGER_STORAGE=FileSystemStorage(location=self.root)):
                with self.assertRaises(ImproperlyConfigured):
                    self.client.get(reverse("filemanager-api-list"))

            shutil.rmtree(self.root / "editor1")
            try:
                (self.root / "editor1").symlink_to(self.root / "editor2", target_is_directory=True)
            except OSError as exc:
                if getattr(exc, "winerror", None) == 1314:
                    self.skipTest("Creating symlinks requires Windows developer mode or elevated privileges")
                raise
            self.assertEqual(self.client.get(reverse("filemanager-api-list")).status_code, 403)

    def test_csrf_enforced_on_mutations(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.staff_user)
        resp = csrf_client.post(
            reverse("filemanager-api-mkdir"),
            data=json.dumps({"path": "", "name": "nocsrf"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 403)

    def test_batch_transfer_failure_returns_recovery_message(self):
        self.client.force_login(self.staff_user)
        (self.root / "source").mkdir()
        (self.root / "destination").mkdir()
        for name in ("a.txt", "b.txt"):
            (self.root / "source" / name).write_text(name)
        payload = {
            "sources": ["source/a.txt", "source/b.txt"],
            "destination": "destination",
            "mode": "move",
        }
        with translation.override("en"), \
             self.assertLogs("filemanager.service", level="ERROR"), \
             patch("filemanager.service.FileManagerService._copy_single", side_effect=OSError("disk full")):
            response = self.client.post(
                reverse("filemanager-api-transfer"),
                data=json.dumps(payload),
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["error"], "Transfer failed; changes were rolled back.")
        self.assertTrue((self.root / "source" / "a.txt").exists())
        self.assertTrue((self.root / "source" / "b.txt").exists())

    def test_batch_transfer_reports_completion_if_cleanup_fails(self):
        self.client.force_login(self.staff_user)
        (self.root / "source").mkdir()
        (self.root / "destination").mkdir()
        for name in ("a.txt", "b.txt"):
            (self.root / "source" / name).write_text(name)
        payload = {
            "sources": ["source/a.txt", "source/b.txt"],
            "destination": "destination",
            "mode": "move",
        }
        with translation.override("en"), \
             self.assertLogs("filemanager.service", level="ERROR"), \
             patch("filemanager.service.shutil.rmtree", side_effect=OSError("cleanup failed")):
            response = self.client.post(
                reverse("filemanager-api-transfer"),
                data=json.dumps(payload),
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 500)
        self.assertTrue(response.json()["completed"])
        self.assertIn("Transfer completed", response.json()["error"])
        self.assertTrue((self.root / "destination" / "a.txt").exists())
        self.assertTrue((self.root / "destination" / "b.txt").exists())

    def test_full_api_workflow(self):
        self.client.force_login(self.staff_user)

        # 1. Create folder
        resp = self.client.post(
            reverse("filemanager-api-mkdir"),
            data=json.dumps({"path": "", "name": "docs"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)

        # 2. Upload and overwrite (ricarica file)
        up1 = SimpleUploadedFile("readme.txt", b"first version")
        resp = self.client.post(
            reverse("filemanager-api-upload"),
            data={"path": "docs", "conflict": "rename", "files": [up1]},
        )
        self.assertEqual(resp.status_code, 201)

        up2 = SimpleUploadedFile("readme.txt", b"reloaded version")
        resp = self.client.post(
            reverse("filemanager-api-upload"),
            data={"path": "docs", "conflict": "overwrite", "files": [up2]},
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["results"][0]["status"], "overwritten")

        # 3. Read & edit via api/content/
        resp = self.client.get(
            reverse("filemanager-api-content"),
            {"path": "docs/readme.txt"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["entry"]["content"], "reloaded version")

        resp = self.client.post(
            reverse("filemanager-api-content"),
            data=json.dumps(
                {
                    "action": "save",
                    "path": "docs/readme.txt",
                    "content": "edited in browser",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual((self.root / "docs" / "readme.txt").read_text(), "edited in browser")

        # 4. Create new text file via api/content/
        resp = self.client.post(
            reverse("filemanager-api-content"),
            data=json.dumps(
                {
                    "action": "create",
                    "path": "docs",
                    "name": "extra.json",
                    "content": '{"ok": true}',
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)

        # 5. Rename & transfer
        resp = self.client.post(
            reverse("filemanager-api-rename"),
            data=json.dumps({"path": "docs/extra.json", "new_name": "meta.json"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

        resp = self.client.post(
            reverse("filemanager-api-transfer"),
            data=json.dumps(
                {
                    "sources": ["docs/meta.json"],
                    "destination": "",
                    "mode": "copy",
                    "conflict": "fail",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue((self.root / "meta.json").exists())

        (self.root / "target").mkdir()
        resp = self.client.post(
            reverse("filemanager-api-transfer"),
            data=json.dumps(
                {
                    "sources": ["meta.json"],
                    "destination": "target",
                    "mode": "move",
                    "conflict": "fail",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse((self.root / "meta.json").exists())
        self.assertTrue((self.root / "target" / "meta.json").exists())

        with zipfile.ZipFile(self.root / "archive.zip", "w") as zf:
            zf.writestr("unpacked.txt", "extracted")
        resp = self.client.post(
            reverse("filemanager-api-extract"),
            data=json.dumps({"path": "archive.zip", "overwrite": True}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual((self.root / "unpacked.txt").read_text(), "extracted")

        # 6. List & tree
        resp = self.client.get(reverse("filemanager-api-list"), {"path": "docs"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Cache-Control"], "no-store")
        self.assertEqual(
            sorted(e["name"] for e in resp.json()["entries"]),
            ["meta.json", "readme.txt"],
        )
        resp_tree = self.client.get(reverse("filemanager-api-tree"))
        self.assertEqual(resp_tree.status_code, 200)
        self.assertEqual(resp_tree.json()["nodes"][0]["name"], "docs")

        # 7. Download with nosniff & safe inline handling
        (self.root / "img.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        resp_inline = self.client.get(
            reverse("filemanager-api-download"),
            {"path": "img.png", "inline": "1"},
        )
        self.assertEqual(resp_inline.status_code, 200)
        self.assertEqual(resp_inline["X-Content-Type-Options"], "nosniff")
        self.assertIn("inline", resp_inline["Content-Disposition"])
        b"".join(resp_inline.streaming_content)

        (self.root / "bad.html").write_text("<script>alert(1)</script>")
        resp_html = self.client.get(
            reverse("filemanager-api-download"),
            {"path": "bad.html", "inline": "1"},
        )
        self.assertEqual(resp_html.status_code, 200)
        self.assertIn("attachment", resp_html["Content-Disposition"])
        b"".join(resp_html.streaming_content)

        # 8. ZIP download
        resp_zip = self.client.post(
            reverse("filemanager-api-zip"),
            data=json.dumps({"paths": ["docs"]}),
            content_type="application/json",
        )
        self.assertEqual(resp_zip.status_code, 200)
        self.assertEqual(resp_zip["Content-Type"], "application/zip")
        zip_bytes = b"".join(resp_zip.streaming_content)
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            self.assertEqual(sorted(zf.namelist()), ["docs/meta.json", "docs/readme.txt"])

        # 9. Delete
        resp_del = self.client.post(
            reverse("filemanager-api-delete"),
            data=json.dumps({"paths": ["docs", "target", "archive.zip", "unpacked.txt"]}),
            content_type="application/json",
        )
        self.assertEqual(resp_del.status_code, 200)
        self.assertFalse((self.root / "docs").exists())
        self.assertFalse((self.root / "target").exists())
        self.assertFalse((self.root / "archive.zip").exists())
        self.assertFalse((self.root / "unpacked.txt").exists())

    def test_render_filemanager_template_tag(self):
        rf = RequestFactory()
        request = rf.get("/custom-page/")
        request.user = self.staff_user
        request.session = {}
        tpl = Template("{% load filemanager_tags %}{% render_filemanager root_label='Custom' %}")
        rendered = tpl.render(Context({"request": request}))
        self.assertIn("data-fb-app", rendered)
        self.assertIn("Custom", rendered)

    def test_english_default_and_italian_translations(self):
        self.client.force_login(self.staff_user)

        # Default English UI and API error
        with translation.override("en"):
            index_url = reverse("filemanager-home")
            transfer_url = reverse("filemanager-api-transfer")
            resp_en = self.client.get(index_url, headers={"Accept-Language": "en"})
            self.assertContains(resp_en, "New folder")
            self.assertContains(resp_en, "Refresh")
            err_en = self.client.post(
                transfer_url,
                data=json.dumps({"sources": ["a"], "destination": "", "mode": "bad"}),
                content_type="application/json",
                headers={"Accept-Language": "en"},
            )
            self.assertEqual(err_en.json()["error"], "Transfer mode must be 'move' or 'copy'.")

        # Italian UI, JS i18n catalog, and API error
        with translation.override("it"):
            index_url = reverse("filemanager-home")
            transfer_url = reverse("filemanager-api-transfer")
            resp_it = self.client.get(index_url, headers={"Accept-Language": "it"})
            self.assertContains(resp_it, "Nuova cartella")
            self.assertContains(resp_it, "Ricarica vista")
            err_it = self.client.post(
                transfer_url,
                data=json.dumps({"sources": ["a"], "destination": "", "mode": "bad"}),
                content_type="application/json",
                headers={"Accept-Language": "it"},
            )
            self.assertEqual(
                err_it.json()["error"],
                "La modalità di trasferimento deve essere 'move' o 'copy'.",
            )
