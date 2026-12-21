import io
import json
import tempfile
import zipfile
from pathlib import Path
from types import ModuleType
from unittest import TestCase
from unittest.mock import patch

from behave import given, then, when
from django.conf.urls.i18n import i18n_patterns
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.template import Context, Template
from django.test import Client, RequestFactory, override_settings
from django.urls import include, path, resolve, reverse
from django.utils import translation


def enable_settings(context, **settings):
    override = override_settings(**settings)
    override.enable()
    context.add_cleanup(override.disable)


def post_json(context, endpoint, data):
    with translation.override(getattr(context, "language", "en")):
        context.response = context.client.post(
            reverse("filemanager-api-" + endpoint),
            data=json.dumps(data),
            content_type="application/json",
            HTTP_ACCEPT_LANGUAGE=getattr(context, "language", "en"),
        )


@given("an isolated Django file manager")
def isolated_api(context):
    directory = tempfile.TemporaryDirectory(prefix="api-bdd-")
    context.add_cleanup(directory.cleanup)
    context.root = Path(directory.name)
    enable_settings(context, FILEMANAGER_ROOT_PATH=str(context.root), FILEMANAGER_G3W_MODE=False)
    atomic = transaction.atomic()
    atomic.__enter__()

    def rollback():
        transaction.set_rollback(True)
        atomic.__exit__(None, None, None)

    context.add_cleanup(rollback)
    user = get_user_model()
    context.users = {
        "staff": user.objects.create_user(username="staff", is_staff=True),
        "regular": user.objects.create_user(username="regular"),
    }
    context.client = Client()


@given('the API client is "{role}"')
def login(context, role):
    if role == "anonymous":
        context.client.logout()
    else:
        context.client.force_login(context.users[role])


@given('the API client is "{role}" with CSRF enforcement')
def csrf_login(context, role):
    context.client = Client(enforce_csrf_checks=True)
    login(context, role)


@given("G3W editor roles are configured")
def g3w_roles(context):
    from django.contrib.auth.models import Group

    configs = ModuleType("usersmanage.configs")
    configs.G3W_EDITOR1 = "Editor Level 1"
    configs.G3W_EDITOR2 = "Editor Level 2"
    usersmanage = ModuleType("usersmanage")
    usersmanage.configs = configs
    modules = patch.dict("sys.modules", {"usersmanage": usersmanage, "usersmanage.configs": configs})
    modules.start()
    context.add_cleanup(modules.stop)
    enable_settings(context, FILEMANAGER_G3W_MODE=True)
    user = get_user_model()
    for role, name in (("editor1", configs.G3W_EDITOR1), ("editor2", configs.G3W_EDITOR2)):
        context.users[role] = user.objects.create_user(username=role)
        group, _ = Group.objects.get_or_create(name=name)
        context.users[role].groups.add(group)
    context.users["admin"] = user.objects.create_superuser(username="admin")


@given("the administrator is also a level 1 editor")
def admin_as_editor(context):
    from django.contrib.auth.models import Group

    context.users["admin"].groups.add(Group.objects.get(name="Editor Level 1"))


@given("the API accepts all authenticated users")
def custom_permission(context):
    enable_settings(context, FILEMANAGER_PERMISSION_CHECK="filemanager.permissions.is_authenticated_user")


@given("the API uses DATASOURCE_PATH as its root")
def datasource_root(context):
    enable_settings(context, FILEMANAGER_ROOT_PATH=None, DATASOURCE_PATH=str(context.root))


@given("the API uses a configured filesystem storage backend")
def configured_storage(context):
    enable_settings(context, FILEMANAGER_STORAGE=FileSystemStorage(location=context.root))


@given('API storage has a folder "{name}"')
def api_folder(context, name):
    (context.root / name).mkdir()


@given('API storage has a file "{name}" containing "{content}"')
def api_file(context, name, content):
    (context.root / name).write_text(content, encoding="utf-8")


@given("editor1's root is a symlink to editor2's root")
def editor_symlink(context):
    try:
        (context.root / "editor1").symlink_to(context.root / "editor2", target_is_directory=True)
    except OSError as error:
        if getattr(error, "winerror", None) == 1314:
            context.scenario.skip("Creating symlinks requires Windows developer mode or elevated privileges")
            return
        raise


@given("the home is configured with an English language prefix")
def localized_home(context):
    urls = ModuleType("localized_filemanager_urls")
    urls.urlpatterns = i18n_patterns(path("filemanager/", include("filemanager.urls")))
    urls.urlpatterns += [path("filemanager/", include("filemanager.apiurls"))]
    enable_settings(context, ROOT_URLCONF=urls)
    context.language = "en"


@given('the API language is "{language}"')
def api_language(context, language):
    context.language = language


@given('the legacy route is "{url}"')
def legacy_route(context, url):
    assert reverse("filemanager-logic") == url


@when('the client requests the "{endpoint}" endpoint using {method}')
def request_endpoint(context, endpoint, method):
    name = "filemanager-home" if endpoint == "home" else "filemanager-api-" + endpoint
    context.response = getattr(context.client, method.lower())(reverse(name))


@when("the client opens the existing file manager home")
def open_home(context):
    with translation.override(getattr(context, "language", "en")):
        context.home_url = reverse("filemanager-home")
        context.response = context.client.get(
            context.home_url, HTTP_ACCEPT_LANGUAGE=getattr(context, "language", "en")
        )


@when('the client reads legacy folder "{folder}"')
def read_legacy(context, folder):
    call_legacy(context, "readfolder", folder)


@when('the client calls the legacy route with mode "{mode}" and path "{folder}"')
def call_legacy(context, mode, folder):
    context.response = context.client.get(
        reverse("filemanager-logic"), {"mode": mode, "path": folder}
    )


@when("the client requests the editor listing with incompatible storage")
def incompatible_storage(context):
    try:
        context.client.get(reverse("filemanager-api-list"))
    except ImproperlyConfigured as error:
        context.configuration_error = error
    else:
        raise AssertionError("Incompatible storage was accepted")


@when('the client creates API folder "{name}" in "{folder}"')
def create_folder(context, name, folder):
    post_json(context, "mkdir", {"path": folder, "name": name})


@when('the client creates API folder "{name}" in ""')
def create_root_folder(context, name):
    create_folder(context, name, "")


@when('the client creates API file "{name}" containing "{content}"')
def create_root_file(context, name, content):
    create_file(context, name, "", content)


@when('the client creates API file "{name}" in "{folder}" containing \'{content}\'')
def create_file(context, name, folder, content):
    post_json(context, "content", {"action": "create", "path": folder, "name": name, "content": content})


@when('the client reads API file "{name}"')
def read_file(context, name):
    context.response = context.client.get(reverse("filemanager-api-content"), {"path": name})


@when('the client saves API file "{name}" with content "{content}"')
def save_file(context, name, content):
    post_json(context, "content", {"action": "save", "path": name, "content": content})


@when('the client uploads "{name}" to "{folder}" with content "{content}" and conflict "{conflict}"')
def upload(context, name, folder, content, conflict):
    context.response = context.client.post(
        reverse("filemanager-api-upload"),
        data={"path": folder, "conflict": conflict, "files": [SimpleUploadedFile(name, content.encode())]},
    )


@when('the client renames API file "{name}" to "{new_name}"')
def rename(context, name, new_name):
    post_json(context, "rename", {"path": name, "new_name": new_name})


@when('the client copies API file "{name}" to "{destination}"')
def copy_file(context, name, destination):
    post_json(context, "transfer", {"sources": [name], "destination": destination, "mode": "copy", "conflict": "fail"})


@when('the client copies API file "{name}" to ""')
def copy_file_to_root(context, name):
    copy_file(context, name, "")


@when('the client moves API file "{name}" to "{destination}"')
def move_file(context, name, destination):
    post_json(context, "transfer", {"sources": [name], "destination": destination, "mode": "move", "conflict": "fail"})


@given("API storage has batch transfer files")
def batch_files(context):
    for folder in ("source", "destination"):
        (context.root / folder).mkdir()
    for name in ("a.txt", "b.txt"):
        (context.root / "source" / name).write_text(name)


@given("the API transfer copy fails with a disk error")
def fail_copy(context):
    context.transfer_failure = ("filemanager.service.FileManagerService._copy_single", "disk full")


@given("the API transfer cleanup fails")
def fail_cleanup(context):
    context.transfer_failure = ("filemanager.service.shutil.rmtree", "cleanup failed")


@when('the client moves the batch to "{destination}"')
def move_batch(context, destination):
    target, message = context.transfer_failure
    with TestCase().assertLogs("filemanager.service", level="ERROR"), \
         patch(target, side_effect=OSError(message)):
        post_json(context, "transfer", {
            "sources": ["source/a.txt", "source/b.txt"], "destination": destination, "mode": "move",
        })


@when("the client requests an invalid API transfer")
def invalid_transfer(context):
    post_json(context, "transfer", {"sources": ["a"], "destination": "", "mode": "bad"})


@given('API storage has a ZIP "{archive}" containing "{name}" with content "{content}"')
def create_zip(context, archive, name, content):
    with zipfile.ZipFile(context.root / archive, "w") as zipped:
        zipped.writestr(name, content)


@when('the client extracts API archive "{name}"')
def extract(context, name):
    post_json(context, "extract", {"path": name, "overwrite": True})


@when('the client lists API folder "{name}"')
def list_folder(context, name):
    context.response = context.client.get(reverse("filemanager-api-list"), {"path": name})


@given('API storage has a PNG image "{name}"')
def create_png(context, name):
    (context.root / name).write_bytes(b"\x89PNG\r\n\x1a\n")


@when('the client downloads API file "{name}" inline')
def download(context, name):
    context.response = context.client.get(reverse("filemanager-api-download"), {"path": name, "inline": "1"})


@when('the client downloads API folder "{name}" as a ZIP')
def download_zip(context, name):
    post_json(context, "zip", {"paths": [name]})


@when('the client deletes API paths "{names}"')
def delete_paths(context, names):
    post_json(context, "delete", {"paths": names.split(", ")})


@when('the file manager template tag is rendered with label "{label}"')
def render_tag(context, label):
    request = RequestFactory().get("/custom-page/")
    request.user = context.users["staff"]
    request.session = {}
    template = Template("{% load filemanager_tags %}{% render_filemanager root_label=label %}")
    context.rendered = template.render(Context({"request": request, "label": label}))


@then("the API response status is {status:d}")
def response_status(context, status):
    assert context.response.status_code == status, (context.response.status_code, status)


@then("the API response is not successful")
def not_successful(context):
    assert context.response.status_code != 200


@then("the home route resolves correctly and contains the file manager and list API")
def home_application(context):
    assert resolve(context.home_url).url_name == "filemanager-home"
    content = context.response.content.decode()
    assert context.response.status_code == 200
    assert "data-fb-app" in content
    assert "fb-config-data" in content
    assert reverse("filemanager-api-list") in content


@then("the home page includes the CodeMirror Python assets")
def home_assets(context):
    content = context.response.content.decode()
    assert "vendor/codemirror/lib/codemirror.js" in content
    assert "vendor/codemirror/mode/python/python.js" in content


@then('the home URL is "{url}" and renders the file manager')
def localized_application(context, url):
    assert context.home_url == url
    assert context.response.status_code == 200
    assert b"data-fb-app" in context.response.content


@then('the legacy entries are "{names}"')
def legacy_entries(context, names):
    assert context.response.json()["data"] == [{"id": name} for name in names.split(", ")]


@then('the API listing names are "{names}"')
def listing_names(context, names):
    assert sorted(entry["name"] for entry in context.response.json()["entries"]) == sorted(names.split(", "))


@then("the API listing is empty")
def empty_listing(context):
    assert context.response.json()["entries"] == []


@then("the API rejects the incompatible storage configuration")
def check_storage_error(context):
    assert isinstance(context.configuration_error, ImproperlyConfigured)


@then('API storage file "{name}" exists')
def file_exists(context, name):
    assert (context.root / name).exists()


@then('API storage path "{name}" does not exist')
def path_missing(context, name):
    assert not (context.root / name).exists()


@then('API storage file "{name}" contains "{content}"')
def file_contents(context, name, content):
    assert (context.root / name).read_text(encoding="utf-8") == content


@then('the API file content is "{content}"')
def api_content(context, content):
    assert context.response.json()["entry"]["content"] == content


@then('the API upload reports "{status}"')
def upload_status(context, status):
    assert context.response.json()["results"][0]["status"] == status


@then("the API transfer reports that changes were rolled back")
def transfer_rollback(context):
    assert context.response.json()["error"] == "Transfer failed; changes were rolled back."


@then("the API transfer reports completion despite cleanup failure")
def transfer_completed(context):
    assert context.response.json()["completed"]
    assert "Transfer completed" in context.response.json()["error"]


@then("the API response is not cacheable")
def not_cacheable(context):
    assert context.response["Cache-Control"] == "no-store"


@then('the first API tree node is "{name}"')
def tree_node(context, name):
    assert context.response.json()["nodes"][0]["name"] == name


@then('the API download is "{disposition}" and prevents MIME sniffing')
def safe_download(context, disposition):
    assert context.response["X-Content-Type-Options"] == "nosniff"
    download_disposition(context, disposition)


@then('the API download is "{disposition}"')
def download_disposition(context, disposition):
    assert disposition in context.response["Content-Disposition"]
    b"".join(context.response.streaming_content)


@then('the API ZIP contains "{names}"')
def zip_contents(context, names):
    assert context.response["Content-Type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(b"".join(context.response.streaming_content))) as zipped:
        assert sorted(zipped.namelist()) == sorted(names.split(", "))


@then('the embedded file manager displays "{label}"')
def embedded_label(context, label):
    assert "data-fb-app" in context.rendered
    assert label in context.rendered


@then('the API home contains "{first}" and "{second}"')
def translated_home(context, first, second):
    assert context.response.status_code == 200
    content = context.response.content.decode()
    assert first in content
    assert second in content


@then('the API error is "{message}"')
def api_error(context, message):
    assert context.response.json()["error"] == message
