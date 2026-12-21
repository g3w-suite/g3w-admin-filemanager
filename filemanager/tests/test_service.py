"""Unit tests for FileManagerService (security, CRUD, editor, ZIP, custom storage)."""

import io
import gzip
import os
import tarfile
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

import py7zr
from django.core.files.base import ContentFile
from django.core.files.storage import InMemoryStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings

from filemanager.conf import FileManagerConfigData
from filemanager.exceptions import (
    EntryConflictError,
    EntryNotFoundError,
    FileTooLargeError,
    InvalidPathError,
    PermissionDeniedError,
    TransferError,
    UnsupportedOperationError,
)
from filemanager.service import FileManagerService


class FileManagerServiceTests(SimpleTestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.service = FileManagerService(root_dir=self.root)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_path_traversal_and_malformed_paths_rejected(self):
        bad_paths = [
            "../etc/passwd",
            "docs/../../secret",
            "/etc/passwd",
            "docs\\file.txt",
            "bad\x00name.txt",
            "docs/./file.txt",
            ".hidden",
            "docs/.env",
            "__pycache__/mod.pyc",
        ]
        for bad in bad_paths:
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidPathError):
                    self.service.normalize_rel_path(bad)

    def test_extract_zip_here_rejects_unsafe_paths_and_conflicts(self):
        (self.root / "folder").mkdir()
        archive = self.root / "folder" / "bundle.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("nested/readme.txt", "hello")
        entries = self.service.extract_zip("folder/bundle.zip")
        self.assertEqual(entries[0]["path"], "folder/nested/readme.txt")
        self.assertEqual((self.root / "folder" / "nested" / "readme.txt").read_text(), "hello")

        with self.assertRaises(EntryConflictError):
            self.service.extract_zip("folder/bundle.zip")
        (self.root / "folder" / "nested" / "readme.txt").write_text("old")
        entries = self.service.extract_zip("folder/bundle.zip", overwrite=True)
        self.assertEqual(entries[0]["path"], "folder/nested/readme.txt")
        self.assertEqual((self.root / "folder" / "nested" / "readme.txt").read_text(), "hello")

        unsafe = self.root / "folder" / "unsafe.zip"
        with zipfile.ZipFile(unsafe, "w") as zf:
            zf.writestr("../escape.txt", "bad")
        with self.assertRaises(InvalidPathError):
            self.service.extract_zip("folder/unsafe.zip")
        self.assertFalse((self.root / "escape.txt").exists())

        conflict = self.root / "folder" / "conflict.zip"
        with zipfile.ZipFile(conflict, "w") as zf:
            zf.writestr("entry", "file")
            zf.writestr("entry/child.txt", "child")
        with self.assertRaises(InvalidPathError):
            self.service.extract_zip("folder/conflict.zip")

    def test_extract_supported_archive_formats(self):
        tar_path = self.root / "bundle.tar.gz"
        with tarfile.open(tar_path, "w:gz") as archive:
            content = b"tar content"
            info = tarfile.TarInfo("nested/from-tar.txt")
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
        self.assertEqual(
            self.service.extract_archive("bundle.tar.gz")[0]["path"],
            "nested/from-tar.txt",
        )

        with gzip.open(self.root / "single.txt.gz", "wb") as archive:
            archive.write(b"gzip content")
        self.assertEqual(
            self.service.extract_archive("single.txt.gz")[0]["path"], "single.txt"
        )

        with py7zr.SevenZipFile(self.root / "bundle.7z", "w") as archive:
            archive.writestr(b"7z content", "nested/from-7z.txt")
        self.assertEqual(
            self.service.extract_archive("bundle.7z")[0]["path"],
            "nested/from-7z.txt",
        )

    def test_extract_preserves_empty_directories(self):
        with zipfile.ZipFile(self.root / "empty.zip", "w") as archive:
            archive.writestr("empty/nested/", "")
        self.service.extract_archive("empty.zip")
        self.assertTrue((self.root / "empty" / "nested").is_dir())

        with tarfile.open(self.root / "empty.tar", "w") as archive:
            info = tarfile.TarInfo("tar-empty")
            info.type = tarfile.DIRTYPE
            archive.addfile(info)
        self.service.extract_archive("empty.tar")
        self.assertTrue((self.root / "tar-empty").is_dir())

        (self.root / "source-empty").mkdir()
        with py7zr.SevenZipFile(self.root / "empty.7z", "w") as archive:
            archive.write(self.root / "source-empty", "seven-empty")
        self.service.extract_archive("empty.7z")
        self.assertTrue((self.root / "seven-empty").is_dir())

        (self.root / "occupied").write_text("original")
        with zipfile.ZipFile(self.root / "conflict-empty.zip", "w") as archive:
            archive.writestr("occupied/nested/", "")
        with self.assertRaises(EntryConflictError):
            self.service.extract_archive("conflict-empty.zip")
        self.assertEqual((self.root / "occupied").read_text(), "original")

    def test_extract_restores_overwritten_files_after_failure(self):
        for name in ("a.txt", "b.txt"):
            (self.root / name).write_text("old " + name)
        with zipfile.ZipFile(self.root / "bundle.zip", "w") as archive:
            archive.writestr("a.txt", "new a")
            archive.writestr("b.txt", "new b")
        link = os.link

        def fail_second(source, target):
            if Path(target).name == "b.txt":
                raise OSError("disk failure")
            return link(source, target)

        with patch("filemanager.service.os.link", side_effect=fail_second):
            with self.assertRaises(OSError):
                self.service.extract_archive("bundle.zip", overwrite=True)
        self.assertEqual((self.root / "a.txt").read_text(), "old a.txt")
        self.assertEqual((self.root / "b.txt").read_text(), "old b.txt")
        self.assertEqual(list(self.root.glob(".fb-extract-backup-*")), [])

    def test_extract_preserves_backup_if_restore_fails(self):
        (self.root / "a.txt").write_text("original")
        with zipfile.ZipFile(self.root / "bundle.zip", "w") as archive:
            archive.writestr("a.txt", "new")
        replace = os.replace

        def fail_restore(source, target):
            if Path(source).parent.name.startswith(".fb-extract-backup-"):
                raise OSError("restore failed")
            return replace(source, target)

        with patch("filemanager.service.os.link", side_effect=OSError("write failed")), \
             patch("filemanager.service.os.replace", side_effect=fail_restore):
            with self.assertRaisesRegex(OSError, "backup remains at"):
                self.service.extract_archive("bundle.zip", overwrite=True)
        backups = list(self.root.glob(".fb-extract-backup-*/0"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "original")

    def test_extract_does_not_overwrite_concurrent_file(self):
        with zipfile.ZipFile(self.root / "bundle.zip", "w") as archive:
            archive.writestr("a.txt", "archive")
        link = os.link

        def concurrent_create(source, target):
            Path(target).write_text("concurrent")
            return link(source, target)

        with patch("filemanager.service.os.link", side_effect=concurrent_create):
            with self.assertRaises(EntryConflictError):
                self.service.extract_archive("bundle.zip")
        self.assertEqual((self.root / "a.txt").read_text(), "concurrent")

    def test_symlink_escape_outside_root_blocked(self):
        with tempfile.TemporaryDirectory() as outside_dir:
            secret = Path(outside_dir) / "secret.txt"
            secret.write_text("top secret", encoding="utf-8")
            link = self.root / "escape.txt"
            broken_link = self.root / "broken_escape.txt"
            try:
                os.symlink(secret, link)
                os.symlink(Path(outside_dir) / "nonexistent.txt", broken_link)
            except OSError as exc:
                if getattr(exc, "winerror", None) == 1314:
                    self.skipTest("Creating symlinks requires Windows developer mode or elevated privileges")
                raise

            listing = self.service.list_dir("")
            names = [e["name"] for e in listing["entries"]]
            self.assertNotIn("escape.txt", names)
            self.assertNotIn("broken_escape.txt", names)

            with self.assertRaises(InvalidPathError):
                self.service.read_text("escape.txt")
            with self.assertRaises(InvalidPathError):
                self.service.normalize_rel_path("broken_escape.txt")

    def test_copy_folder_does_not_follow_external_symlinks(self):
        (self.root / "source").mkdir()
        (self.root / "target").mkdir()
        with tempfile.TemporaryDirectory() as outside:
            (Path(outside) / "secret.txt").write_text("outside")
            try:
                (self.root / "source" / "link").symlink_to(outside, target_is_directory=True)
            except OSError as exc:
                if getattr(exc, "winerror", None) == 1314:
                    self.skipTest("Creating symlinks requires Windows developer mode")
                raise
            self.service.transfer(["source"], "target", mode="copy")
            self.assertTrue((self.root / "target" / "source" / "link").is_symlink())
            self.assertEqual(self.service.list_dir("target/source")["entries"], [])

        (self.root / "target" / "source" / "internal").symlink_to(
            self.root / "source", target_is_directory=True
        )
        self.service.delete(["target/source/internal"])
        self.assertTrue((self.root / "source").is_dir())

    def test_hidden_entries_filtered_from_listing_and_tree(self):
        (self.root / ".git").mkdir()
        (self.root / ".env").write_text("SECRET=1", encoding="utf-8")
        (self.root / "visible_dir").mkdir()
        (self.root / "visible.txt").write_text("hello", encoding="utf-8")

        listing = self.service.list_dir("")
        self.assertEqual([e["name"] for e in listing["entries"]], ["visible_dir", "visible.txt"])
        tree = self.service.tree("")
        self.assertEqual([n["name"] for n in tree], ["visible_dir"])

    def test_list_dir_sort_and_search(self):
        (self.root / "b_dir").mkdir()
        (self.root / "a_dir").mkdir()
        (self.root / "alpha.txt").write_text("12345", encoding="utf-8")
        (self.root / "beta.txt").write_text("1", encoding="utf-8")

        by_size_desc = self.service.list_dir("", sort_by="size", order="desc")
        self.assertEqual(
            [e["name"] for e in by_size_desc["entries"]],
            ["b_dir", "a_dir", "alpha.txt", "beta.txt"],
        )

        filtered = self.service.list_dir("", query="alp")
        self.assertEqual([e["name"] for e in filtered["entries"]], ["alpha.txt"])

        (self.root / "archive.zip").write_bytes(b"PK")
        (self.root / "photo.png").write_bytes(b"PNG")
        by_actions_desc = self.service.list_dir("", sort_by="actions", order="desc")
        file_names_desc = [e["name"] for e in by_actions_desc["entries"] if not e["is_dir"]]
        # Editable (.txt) -> Previewable (.png) -> Download-only (.zip)
        self.assertEqual(file_names_desc, ["beta.txt", "alpha.txt", "photo.png", "archive.zip"])
        by_actions_asc = self.service.list_dir("", sort_by="actions", order="asc")
        file_names_asc = [e["name"] for e in by_actions_asc["entries"] if not e["is_dir"]]
        self.assertEqual(file_names_asc, ["archive.zip", "photo.png", "alpha.txt", "beta.txt"])

    def test_mkdir_create_file_rename_delete(self):
        folder = self.service.create_folder("", "projects")
        self.assertTrue(folder["is_dir"])

        created = self.service.create_file("projects", "notes.txt", "initial content")
        self.assertEqual(created["path"], "projects/notes.txt")

        renamed = self.service.rename("projects/notes.txt", "todo.txt")
        self.assertEqual(renamed["path"], "projects/todo.txt")
        self.assertTrue((self.root / "projects" / "todo.txt").exists())

        with self.assertRaises(EntryConflictError):
            self.service.create_folder("", "projects")

        self.service.delete(["projects"])
        self.assertFalse((self.root / "projects").exists())

    def test_upload_conflict_strategies_and_limits(self):
        f1 = SimpleUploadedFile("report.txt", b"v1")
        res1 = self.service.upload_files("", [f1], conflict="rename")
        self.assertEqual(res1[0]["name"], "report.txt")
        self.assertEqual(res1[0]["status"], "uploaded")

        f2 = SimpleUploadedFile("report.txt", b"v2-renamed")
        res2 = self.service.upload_files("", [f2], conflict="rename")
        self.assertEqual(res2[0]["name"], "report (1).txt")
        self.assertEqual(res2[0]["status"], "renamed")

        f3 = SimpleUploadedFile("report.txt", b"v3-overwritten")
        res3 = self.service.upload_files("", [f3], conflict="overwrite")
        self.assertEqual(res3[0]["name"], "report.txt")
        self.assertEqual(res3[0]["status"], "overwritten")
        self.assertEqual((self.root / "report.txt").read_bytes(), b"v3-overwritten")

        f4 = SimpleUploadedFile("report.txt", b"v4-skipped")
        res4 = self.service.upload_files("", [f4], conflict="skip")
        self.assertEqual(res4[0]["status"], "skipped")
        self.assertEqual((self.root / "report.txt").read_bytes(), b"v3-overwritten")

    @override_settings(
        FILEMANAGER_MAX_UPLOAD_SIZE=5,
        FILEMANAGER_ALLOWED_EXTENSIONS=[".txt"],
    )
    def test_upload_size_and_extension_restrictions(self):
        svc = FileManagerService(root_dir=self.root)
        with self.assertRaises(UnsupportedOperationError):
            svc.upload_files("", [SimpleUploadedFile("run.sh", b"hi")])
        with self.assertRaises(FileTooLargeError):
            svc.upload_files("", [SimpleUploadedFile("big.txt", b"123456")])

    def test_upload_race_respects_rename_and_skip(self):
        original_exists = self.service._entry_exists
        for strategy in ("rename", "skip"):
            name = strategy + ".txt"

            def concurrent_create(path):
                exists = original_exists(path)
                if path == name and not exists:
                    (self.root / path).write_text("concurrent")
                return exists

            with self.subTest(strategy=strategy), \
                 patch.object(self.service, "_entry_exists", side_effect=concurrent_create):
                result = self.service.upload_files(
                    "", [SimpleUploadedFile(name, b"uploaded")], conflict=strategy
                )
            self.assertEqual((self.root / name).read_text(), "concurrent")
            self.assertEqual(result[0]["status"], "renamed" if strategy == "rename" else "skipped")
            if strategy == "rename":
                self.assertEqual((self.root / result[0]["path"]).read_text(), "uploaded")

    def test_transfer_move_copy_and_cycle_guard(self):
        self.service.create_folder("", "src")
        self.service.create_folder("src", "nested")
        self.service.create_file("src/nested", "a.txt", "hello")
        self.service.create_folder("", "dst")

        with self.assertRaises(InvalidPathError):
            self.service.transfer(["src"], "src/nested", mode="move")
        with self.assertRaises(InvalidPathError):
            self.service.transfer(["src"], "src", mode="copy")

        copied = self.service.transfer(["src/nested/a.txt"], "dst", mode="copy")
        self.assertEqual(copied[0]["path"], "dst/a.txt")
        self.assertTrue((self.root / "src" / "nested" / "a.txt").exists())

        moved = self.service.transfer(["src/nested"], "dst", mode="move")
        self.assertEqual(moved[0]["path"], "dst/nested")
        self.assertFalse((self.root / "src" / "nested").exists())
        self.assertTrue((self.root / "dst" / "nested" / "a.txt").exists())

    def test_transfer_checks_all_conflicts_before_moving(self):
        (self.root / "src").mkdir()
        (self.root / "dst").mkdir()
        for name in ("a.txt", "b.txt"):
            (self.root / "src" / name).write_text(name)
        (self.root / "dst" / "b.txt").write_text("existing")
        with self.assertRaises(EntryConflictError):
            self.service.transfer(["src/a.txt", "src/b.txt"], "dst", mode="move")
        self.assertTrue((self.root / "src" / "a.txt").exists())
        self.assertFalse((self.root / "dst" / "a.txt").exists())

    def test_transfer_reserves_names_when_renaming_multiple_sources(self):
        for folder in ("one", "two", "dst"):
            (self.root / folder).mkdir()
        (self.root / "one" / "item.txt").write_text("one")
        (self.root / "two" / "item.txt").write_text("two")
        self.service.transfer(
            ["one/item.txt", "two/item.txt"], "dst", mode="copy", conflict="rename"
        )
        self.assertEqual((self.root / "dst" / "item.txt").read_text(), "one")
        self.assertEqual((self.root / "dst" / "item (1).txt").read_text(), "two")

    def test_batch_transfer_rolls_back_after_commit_failure(self):
        for mode in ("copy", "move"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / "src").mkdir()
                (root / "dst").mkdir()
                for name in ("a.txt", "b.txt"):
                    (root / "src" / name).write_text("new " + name)
                    (root / "dst" / name).write_text("old " + name)
                service = FileManagerService(root_dir=root)
                link = os.link

                def fail_second(source, target):
                    if Path(target).name == "b.txt":
                        raise OSError("commit failed")
                    return link(source, target)

                with self.assertLogs("filemanager.service", level="ERROR"), \
                     patch("filemanager.service.os.link", side_effect=fail_second):
                    with self.assertRaises(TransferError):
                        service.transfer(
                            ["src/a.txt", "src/b.txt"], "dst",
                            mode=mode, conflict="overwrite"
                        )
                for name in ("a.txt", "b.txt"):
                    self.assertEqual((root / "src" / name).read_text(), "new " + name)
                    self.assertEqual((root / "dst" / name).read_text(), "old " + name)
                self.assertEqual(list(root.rglob(".fb-transfer-*")), [])

    def test_batch_transfer_keeps_backup_if_rollback_fails(self):
        (self.root / "src").mkdir()
        (self.root / "dst").mkdir()
        for name in ("a.txt", "b.txt"):
            (self.root / "src" / name).write_text(name)
        link = os.link
        replace = os.replace

        def fail_second(source, target):
            if Path(target).name == "b.txt":
                raise OSError("commit failed")
            return link(source, target)

        def fail_restore(source, target):
            if Path(source).parent.name.startswith(".fb-transfer-source-") and Path(target).name == "a.txt":
                raise OSError("restore failed")
            return replace(source, target)

        with self.assertLogs("filemanager.service", level="ERROR") as logs, \
             patch("filemanager.service.os.link", side_effect=fail_second), \
             patch("filemanager.service.os.replace", side_effect=fail_restore):
            with self.assertRaisesRegex(TransferError, "could not be fully restored"):
                self.service.transfer(["src/a.txt", "src/b.txt"], "dst", mode="move")
        backups = list((self.root / "src").glob(".fb-transfer-source-*/original"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "a.txt")
        self.assertIn(str(backups[0].parent), "\n".join(logs.output))
        self.assertEqual((self.root / "src" / "b.txt").read_text(), "b.txt")
        self.assertFalse((self.root / "dst" / "a.txt").exists())

    def test_batch_transfer_rolls_back_directory_after_failure(self):
        (self.root / "src" / "folder").mkdir(parents=True)
        (self.root / "dst" / "folder").mkdir(parents=True)
        (self.root / "src" / "folder" / "new.txt").write_text("new")
        (self.root / "dst" / "folder" / "old.txt").write_text("old")
        (self.root / "src" / "file.txt").write_text("file")
        with self.assertLogs("filemanager.service", level="ERROR"), \
             patch("filemanager.service.os.link", side_effect=OSError("commit failed")):
            with self.assertRaises(TransferError):
                self.service.transfer(
                    ["src/folder", "src/file.txt"], "dst", mode="move", conflict="overwrite"
                )
        self.assertEqual((self.root / "src" / "folder" / "new.txt").read_text(), "new")
        self.assertEqual((self.root / "dst" / "folder" / "old.txt").read_text(), "old")
        self.assertEqual((self.root / "src" / "file.txt").read_text(), "file")

    def test_batch_transfer_rejects_nonfilesystem_storage(self):
        storage = InMemoryStorage()
        storage.save("source/a.txt", ContentFile(b"a"))
        storage.save("source/b.txt", ContentFile(b"b"))
        service = FileManagerService(storage=storage)
        with self.assertRaises(UnsupportedOperationError):
            service.transfer(["source/a.txt", "source/b.txt"], "", mode="move")
        self.assertTrue(storage.exists("source/a.txt"))
        self.assertTrue(storage.exists("source/b.txt"))
        self.assertFalse(storage.exists("a.txt"))

    def test_batch_move_restores_sources_if_staging_fails(self):
        (self.root / "src").mkdir()
        (self.root / "dst").mkdir()
        for name in ("a.txt", "b.txt"):
            (self.root / "src" / name).write_text(name)
        for error in (OSError("disk full"), RuntimeError("unexpected failure")):
            with self.subTest(error=type(error).__name__), \
                 patch("filemanager.service.logger") as logger, \
                 patch.object(self.service, "_copy_single", side_effect=error):
                expected = TransferError if isinstance(error, OSError) else type(error)
                with self.assertRaises(expected):
                    self.service.transfer(["src/a.txt", "src/b.txt"], "dst", mode="move")
                if isinstance(error, OSError):
                    logger.exception.assert_called_once()
            for name in ("a.txt", "b.txt"):
                self.assertEqual((self.root / "src" / name).read_text(), name)
                self.assertFalse((self.root / "dst" / name).exists())
            self.assertEqual(list(self.root.rglob(".fb-transfer-*")), [])

    def test_batch_move_succeeds_and_cleans_backups(self):
        (self.root / "src").mkdir()
        (self.root / "dst").mkdir()
        for name in ("a.txt", "b.txt"):
            (self.root / "src" / name).write_text(name)
        self.service.transfer(["src/a.txt", "src/b.txt"], "dst", mode="move")
        for name in ("a.txt", "b.txt"):
            self.assertFalse((self.root / "src" / name).exists())
            self.assertEqual((self.root / "dst" / name).read_text(), name)
        self.assertEqual(list(self.root.rglob(".fb-transfer-*")), [])

    def test_batch_move_preserves_symlinks_and_rejects_escaping_targets(self):
        (self.root / "src" / "nested").mkdir(parents=True)
        (self.root / "dst").mkdir()
        (self.root / "reference").mkdir()
        (self.root / "reference" / "data.txt").write_text("data")
        (self.root / "src" / "nested" / "file.txt").write_text("file")
        link = self.root / "src" / "nested" / "link"
        try:
            link.symlink_to(self.root / "reference", target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Creating symlinks requires Windows developer mode")
            raise
        self.service.transfer(["src/nested/link", "src/nested/file.txt"], "dst", mode="move")
        self.assertTrue((self.root / "dst" / "link").is_symlink())
        self.assertEqual((self.root / "dst" / "link" / "data.txt").read_text(), "data")

        link.symlink_to("../../reference", target_is_directory=True)
        (self.root / "src" / "nested" / "file.txt").write_text("file")
        (self.root / "other").mkdir()
        with self.assertRaises(InvalidPathError):
            self.service.transfer(["src/nested/link", "src/nested/file.txt"], "other", mode="move")
        self.assertTrue(link.is_symlink())
        self.assertEqual((self.root / "src" / "nested" / "file.txt").read_text(), "file")
        self.assertEqual(list((self.root / "other").iterdir()), [])

    def test_batch_cleanup_failure_reports_completed_transfer(self):
        (self.root / "src").mkdir()
        (self.root / "dst").mkdir()
        for name in ("a.txt", "b.txt"):
            (self.root / "src" / name).write_text(name)
        with self.assertLogs("filemanager.service", level="ERROR"), \
             patch("filemanager.service.shutil.rmtree", side_effect=OSError("cleanup failed")):
            with self.assertRaisesRegex(TransferError, "Transfer completed"):
                self.service.transfer(["src/a.txt", "src/b.txt"], "dst", mode="move")
        for name in ("a.txt", "b.txt"):
            self.assertEqual((self.root / "dst" / name).read_text(), name)
        self.assertEqual(len(list((self.root / "src").glob(".fb-transfer-source-*"))), 2)

    def test_transfer_rejects_overlapping_sources_and_targets(self):
        (self.root / "src" / "folder").mkdir(parents=True)
        (self.root / "dst" / "folder").mkdir(parents=True)
        (self.root / "src" / "folder" / "item.txt").write_text("source")
        (self.root / "dst" / "folder" / "item.txt").write_text("destination")
        for paths in (
            ["src/folder", "src/folder/item.txt"],
            ["src/folder", "src/folder"],
            ["src/folder", "dst/folder/item.txt"],
        ):
            with self.subTest(paths=paths), self.assertRaises(InvalidPathError):
                self.service.transfer(paths, "dst", mode="move", conflict="overwrite")
        self.assertEqual((self.root / "src" / "folder" / "item.txt").read_text(), "source")
        self.assertEqual((self.root / "dst" / "folder" / "item.txt").read_text(), "destination")

    def test_transfer_overwrite_preserves_original_if_copy_fails(self):
        (self.root / "src").mkdir()
        (self.root / "dst").mkdir()
        (self.root / "src" / "a.txt").write_text("new")
        (self.root / "dst" / "a.txt").write_text("original")
        with patch.object(self.service, "_copy_single", side_effect=OSError("copy failed")):
            with self.assertRaises(OSError):
                self.service.transfer(["src/a.txt"], "dst", mode="copy", conflict="overwrite")
        self.assertEqual((self.root / "dst" / "a.txt").read_text(), "original")
        self.service.transfer(["src/a.txt"], "dst", mode="move", conflict="overwrite")
        self.assertEqual((self.root / "dst" / "a.txt").read_text(), "new")
        self.assertFalse((self.root / "src" / "a.txt").exists())

        (self.root / "src" / "folder").mkdir()
        (self.root / "dst" / "folder").mkdir()
        (self.root / "src" / "folder" / "new.txt").write_text("new")
        (self.root / "dst" / "folder" / "old.txt").write_text("old")
        self.service.transfer(["src/folder"], "dst", mode="copy", conflict="overwrite")
        self.assertTrue((self.root / "dst" / "folder" / "new.txt").exists())
        self.assertFalse((self.root / "dst" / "folder" / "old.txt").exists())

        (self.root / "outer" / "inner" / "outer").mkdir(parents=True)
        with self.assertRaises(InvalidPathError):
            self.service.transfer(["outer/inner/outer"], "", mode="copy", conflict="overwrite")

    def test_transfer_overwrite_restores_destination_if_commit_fails(self):
        (self.root / "src").mkdir()
        (self.root / "dst").mkdir()
        (self.root / "src" / "a.txt").write_text("new")
        (self.root / "dst" / "a.txt").write_text("original")
        replace = os.replace
        calls = 0

        def fail_commit(source, target):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("commit failed")
            return replace(source, target)

        with patch("filemanager.service.os.replace", side_effect=fail_commit):
            with self.assertRaises(OSError):
                self.service.transfer(["src/a.txt"], "dst", mode="copy", conflict="overwrite")
        self.assertEqual((self.root / "dst" / "a.txt").read_text(), "original")

    def test_transfer_overwrite_preserves_backup_if_rollback_fails(self):
        (self.root / "src").mkdir()
        (self.root / "dst").mkdir()
        (self.root / "src" / "a.txt").write_text("new")
        (self.root / "dst" / "a.txt").write_text("original")
        replace = os.replace
        calls = 0

        def fail_commit_and_restore(source, target):
            nonlocal calls
            calls += 1
            if calls >= 2:
                raise OSError("replacement failed")
            return replace(source, target)

        with patch("filemanager.service.os.replace", side_effect=fail_commit_and_restore):
            with self.assertRaisesRegex(OSError, "backup remains at"):
                self.service.transfer(["src/a.txt"], "dst", mode="copy", conflict="overwrite")
        backups = list((self.root / "dst").glob(".fb-transfer-*/backup"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "original")
        self.assertEqual((self.root / "src" / "a.txt").read_text(), "new")

    def test_move_overwrite_preserves_backup_if_source_removal_fails(self):
        (self.root / "src").mkdir()
        (self.root / "dst").mkdir()
        (self.root / "src" / "a.txt").write_text("new")
        (self.root / "dst" / "a.txt").write_text("original")
        with patch.object(self.service, "_delete_single", side_effect=OSError("delete failed")):
            with self.assertRaisesRegex(OSError, "backup remains at"):
                self.service.transfer(["src/a.txt"], "dst", mode="move", conflict="overwrite")
        backups = list((self.root / "dst").glob(".fb-transfer-*/backup"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "original")
        self.assertEqual((self.root / "dst" / "a.txt").read_text(), "new")

    def test_file_overwrite_preserves_permissions(self):
        if os.name == "nt":
            self.skipTest("POSIX permission bits are not available on Windows")
        path = self.root / "report.txt"
        path.write_text("original")
        path.chmod(0o644)
        self.service.write_text("report.txt", "edited")
        self.assertEqual(path.stat().st_mode & 0o777, 0o644)
        self.service.upload_files("", [SimpleUploadedFile("report.txt", b"upload")], "overwrite")
        self.assertEqual(path.stat().st_mode & 0o777, 0o644)

    def test_text_editor_read_write_and_binary_guard(self):
        self.service.create_file("", "app.py", "print('v1')\n")
        loaded = self.service.read_text("app.py")
        self.assertEqual(loaded["content"], "print('v1')\n")

        self.service.write_text("app.py", "print('v2')\n")
        self.assertEqual((self.root / "app.py").read_text(encoding="utf-8"), "print('v2')\n")

        (self.root / "fake.txt").write_bytes(b"\x00\x01\x02binary")
        with self.assertRaises(UnsupportedOperationError):
            self.service.read_text("fake.txt")

        (self.root / "image.png").write_bytes(b"PNGDATA")
        with self.assertRaises(UnsupportedOperationError):
            self.service.read_text("image.png")

    def test_read_non_editable_text_without_allowing_writes(self):
        (self.root / "source.c").write_text("int main() {}", encoding="utf-8")
        self.assertEqual(self.service.read_text("source.c")["content"], "int main() {}")
        with self.assertRaises(UnsupportedOperationError):
            self.service.write_text("source.c", "replacement")

    def test_download_inline_allowlist(self):
        (self.root / "pic.png").write_bytes(b"png")
        (self.root / "xss.svg").write_text("<svg/>", encoding="utf-8")
        (self.root / "page.html").write_text("<h1>hi</h1>", encoding="utf-8")

        h_png = self.service.open_for_download("pic.png")
        try:
            self.assertTrue(h_png.allow_inline)
        finally:
            h_png.stream.close()

        for fname in ("xss.svg", "page.html"):
            h = self.service.open_for_download(fname)
            try:
                self.assertFalse(h.allow_inline)
            finally:
                h.stream.close()

    def test_zip_streaming_and_limits(self):
        self.service.create_folder("", "bundle")
        self.service.create_file("bundle", "one.txt", "111")
        self.service.create_file("bundle", "two.txt", "222")

        stream, zip_name = self.service.build_zip_stream(["bundle"])
        try:
            self.assertEqual(zip_name, "bundle.zip")
            with zipfile.ZipFile(stream, "r") as zf:
                self.assertEqual(sorted(zf.namelist()), ["bundle/one.txt", "bundle/two.txt"])
                self.assertEqual(zf.read("bundle/one.txt"), b"111")
        finally:
            stream.close()

        limited_cfg = FileManagerConfigData(
            read_only=False,
            max_upload_size=1024,
            max_edit_size=1024,
            allowed_extensions=None,
            blocked_extensions=(),
            editable_extensions=(".txt",),
            hidden_patterns=(".*",),
            zip_max_files=1,
            zip_max_size=1024,
            root_label="Root",
        )
        limited_svc = FileManagerService(root_dir=self.root, config=limited_cfg)
        with self.assertRaises(FileTooLargeError):
            limited_svc.build_zip_stream(["bundle"])

    def test_zip_download_preserves_empty_directories(self):
        (self.root / "bundle" / "empty").mkdir(parents=True)
        stream, _ = self.service.build_zip_stream(["bundle"])
        with stream, zipfile.ZipFile(stream) as archive:
            self.assertEqual(archive.namelist(), ["bundle/empty/"])

    @override_settings(FILEMANAGER_READ_ONLY=True)
    def test_read_only_blocks_mutations(self):
        ro_svc = FileManagerService(root_dir=self.root)
        with self.assertRaises(PermissionDeniedError):
            ro_svc.create_folder("", "blocked")
        with self.assertRaises(PermissionDeniedError):
            ro_svc.delete(["anything"])

    def test_custom_in_memory_storage_backend(self):
        mem = InMemoryStorage()
        mem.save("folder/hello.txt", ContentFile(b"from memory"))
        svc = FileManagerService(storage=mem)
        listing = svc.list_dir("folder")
        self.assertEqual([e["name"] for e in listing["entries"]], ["hello.txt"])
        self.assertEqual(svc.read_text("folder/hello.txt")["content"], "from memory")
        with self.assertRaises(UnsupportedOperationError):
            svc.write_text("folder/hello.txt", "updated memory")
        self.assertEqual(svc.read_text("folder/hello.txt")["content"], "from memory")
        svc.transfer(["folder/hello.txt"], "", mode="copy")
        self.assertEqual(svc.read_text("hello.txt")["content"], "from memory")
        svc.delete(["hello.txt"])
        with self.assertRaises(EntryNotFoundError):
            svc.read_text("hello.txt")

    def test_storage_overwrite_does_not_remove_existing_files(self):
        mem = InMemoryStorage()
        mem.save("source/report.txt", ContentFile(b"new"))
        mem.save("target/report.txt", ContentFile(b"original"))
        svc = FileManagerService(storage=mem)
        with self.assertRaises(UnsupportedOperationError):
            svc.transfer(["source/report.txt"], "target", mode="copy", conflict="overwrite")
        with self.assertRaises(UnsupportedOperationError):
            svc.upload_files("target", [SimpleUploadedFile("report.txt", b"new")], "overwrite")
        with mem.open("target/report.txt", "rb") as file:
            self.assertEqual(file.read(), b"original")
