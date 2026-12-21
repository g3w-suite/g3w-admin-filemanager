import zipfile
from dataclasses import replace
from unittest.mock import patch

from behave import given, then, when
from django.core.files.base import ContentFile
from django.core.files.storage import InMemoryStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from filemanager.exceptions import (
    EntryConflictError, EntryNotFoundError, FileTooLargeError, InvalidPathError,
    PermissionDeniedError, UnsupportedOperationError,
)
from filemanager.service import FileManagerService


@when('the path "{path}" is checked')
def check_path(context, path):
    try:
        context.service.normalize_rel_path(path.replace("<NUL>", "\x00"))
        context.error = None
    except InvalidPathError as error:
        context.error = error


@then("the path is rejected")
def path_rejected(context):
    assert isinstance(context.error, InvalidPathError)


@given("hidden and visible files and folders")
def hidden_and_visible(context):
    (context.root / ".git").mkdir()
    (context.root / ".env").write_text("SECRET=1")
    (context.root / "visible_dir").mkdir()
    (context.root / "visible.txt").write_text("hello")


@when("the root is listed and its folder tree is requested")
def list_and_tree(context):
    context.entries = context.service.list_dir("")["entries"]
    context.nodes = context.service.tree("")


@then("only the visible entries are listed")
def visible_entries(context):
    assert [entry["name"] for entry in context.entries] == ["visible_dir", "visible.txt"]


@then("only the visible folder appears in the tree")
def visible_tree(context):
    assert [node["name"] for node in context.nodes] == ["visible_dir"]


@given("folders and files of different sizes and types")
def sorting_files(context):
    for folder in ("b_dir", "a_dir"):
        (context.root / folder).mkdir()
    (context.root / "alpha.txt").write_text("12345")
    (context.root / "beta.txt").write_text("1")


@when("image and archive files are added")
def add_sorting_files(context):
    (context.root / "archive.zip").write_bytes(b"PK")
    (context.root / "photo.png").write_bytes(b"PNG")


@when("the root is sorted by descending size")
def sort_size(context):
    context.entries = context.service.list_dir("", sort_by="size", order="desc")["entries"]


@when('the root is searched for "{query}"')
def search(context, query):
    context.entries = context.service.list_dir("", query=query)["entries"]


@when("the root is sorted by descending actions")
def sort_actions_desc(context):
    context.entries = context.service.list_dir("", sort_by="actions", order="desc")["entries"]


@when("the root is sorted by ascending actions")
def sort_actions_asc(context):
    context.entries = context.service.list_dir("", sort_by="actions", order="asc")["entries"]


@then('the entries are "{names}"')
def check_entries(context, names):
    assert [entry["name"] for entry in context.entries] == names.split(", ")


@then('the files are "{names}"')
def check_files(context, names):
    assert [entry["name"] for entry in context.entries if not entry["is_dir"]] == names.split(", ")


@when('a folder "{name}" is created')
def create_folder(context, name):
    try:
        context.entry = context.service.create_folder("", name)
        context.error = None
    except (EntryConflictError, PermissionDeniedError) as error:
        context.error = error


@when('a file "{path}" is created with content "{content}"')
def create_file(context, path, content):
    parent, name = path.rsplit("/", 1)
    context.entry = context.service.create_file(parent, name, content)


@when('"{path}" is renamed to "{name}"')
def rename_file(context, path, name):
    context.entry = context.service.rename(path, name)


@when('"{path}" is deleted')
def delete_entry(context, path):
    try:
        context.service.delete([path])
        context.error = None
    except PermissionDeniedError as error:
        context.error = error


@then("the created entry is a folder")
def check_folder(context):
    assert context.entry["is_dir"]


@then('the created path is "{path}"')
def check_created_path(context, path):
    assert context.entry["path"] == path


@then("the operation is rejected because the entry exists")
def entry_conflict(context):
    assert isinstance(context.error, EntryConflictError)


@then("the operation is denied")
def operation_denied(context):
    assert isinstance(context.error, PermissionDeniedError)


@given('uploads are limited to 5 bytes and the ".txt" extension')
def limit_uploads(context):
    with override_settings(FILEMANAGER_MAX_UPLOAD_SIZE=5, FILEMANAGER_ALLOWED_EXTENSIONS=[".txt"]):
        context.service = FileManagerService(root_dir=context.root)


@given('a concurrent file appears during a "{strategy}" upload')
def concurrent_upload(context, strategy):
    context.concurrent_upload = strategy


@when('"{name}" is uploaded with content "{content}" using "{strategy}"')
def upload(context, name, content, strategy):
    original_exists = context.service._entry_exists

    def create_concurrent(path):
        exists = original_exists(path)
        if path == name and not exists:
            (context.root / path).write_text("concurrent")
        return exists

    try:
        if getattr(context, "concurrent_upload", None) == strategy:
            with patch.object(context.service, "_entry_exists", side_effect=create_concurrent):
                context.upload = context.service.upload_files(
                    "", [SimpleUploadedFile(name, content.encode())], conflict=strategy
                )[0]
        else:
            context.upload = context.service.upload_files(
                "", [SimpleUploadedFile(name, content.encode())], conflict=strategy
            )[0]
        context.error = None
    except (UnsupportedOperationError, FileTooLargeError) as error:
        context.error = error


@then('the upload is "{status}" as "{name}"')
def check_upload(context, status, name):
    assert context.error is None
    assert context.upload["status"] == status
    assert context.upload["name"] == name


@then('the concurrent upload is "{status}"')
def check_concurrent_upload(context, status):
    assert context.upload["status"] == status
    if status == "renamed":
        assert (context.root / context.upload["path"]).read_text() == "uploaded"


@then("the upload is rejected as unsupported")
@then("the operation is rejected as unsupported")
def unsupported(context):
    assert isinstance(context.error, UnsupportedOperationError)


@then("the upload is rejected as too large")
def upload_too_large(context):
    assert isinstance(context.error, FileTooLargeError)


@given('binary data named "{name}"')
def binary_file(context, name):
    (context.root / name).write_bytes(b"\x00\x01\x02binary" if name.endswith(".txt") else b"PNGDATA")


@when('"{name}" is read in the editor')
def read_editor(context, name):
    try:
        context.content = context.service.read_text(name)["content"]
        context.error = None
    except UnsupportedOperationError as error:
        context.error = error


@when('"{name}" is saved with content "{content}"')
def save_editor(context, name, content):
    try:
        context.service.write_text(name, content)
        context.error = None
    except UnsupportedOperationError as error:
        context.error = error


@then('the editor content is "{content}"')
def editor_content(context, content):
    assert context.error is None
    assert context.content == content


@then("the editor operation is rejected")
def editor_rejected(context):
    assert isinstance(context.error, UnsupportedOperationError)


@when('"{name}" is prepared for download')
def prepare_download(context, name):
    handle = context.service.open_for_download(name)
    try:
        context.allow_inline = handle.allow_inline
    finally:
        handle.stream.close()


@then('inline display is "{allowed}"')
def inline_allowed(context, allowed):
    assert context.allow_inline is (allowed == "yes")


@given('a folder "bundle" containing "one.txt" and "two.txt"')
def zip_files(context):
    context.service.create_folder("", "bundle")
    context.service.create_file("bundle", "one.txt", "111")
    context.service.create_file("bundle", "two.txt", "222")


@given('an empty folder "{path}"')
def empty_folder(context, path):
    (context.root / path).mkdir(parents=True)


@when('"{path}" is prepared as a ZIP download')
def build_zip(context, path):
    stream, context.zip_name = context.service.build_zip_stream([path])
    with stream, zipfile.ZipFile(stream) as archive:
        context.zip_names = sorted(archive.namelist())
        context.zip_contents = {name: archive.read(name) for name in context.zip_names}


@then('the ZIP is named "bundle.zip" and contains both files')
def check_zip(context):
    assert context.zip_name == "bundle.zip"
    assert context.zip_names == ["bundle/one.txt", "bundle/two.txt"]
    assert context.zip_contents["bundle/one.txt"] == b"111"


@then('the ZIP contains the empty folder "{name}"')
def check_zip_empty(context, name):
    assert context.zip_names == [name]


@when("the ZIP limit is reduced to one entry")
def limit_zip(context):
    config = replace(context.service.config, zip_max_files=1)
    context.service = FileManagerService(root_dir=context.root, config=config)


@then('preparing "{path}" as a ZIP is rejected as too large')
def zip_too_large(context, path):
    try:
        stream, _ = context.service.build_zip_stream([path])
    except FileTooLargeError:
        return
    stream.close()
    raise AssertionError("ZIP exceeded the configured limit")


@given("the file manager is read-only")
def read_only(context):
    with override_settings(FILEMANAGER_READ_ONLY=True):
        context.service = FileManagerService(root_dir=context.root)


@given('an in-memory storage containing "folder/hello.txt"')
def memory_storage(context):
    context.storage = InMemoryStorage()
    context.storage.save("folder/hello.txt", ContentFile(b"from memory"))
    context.service = FileManagerService(storage=context.storage)


@when("the in-memory folder is listed and read")
def list_memory(context):
    context.memory_entries = context.service.list_dir("folder")["entries"]
    context.memory_content = context.service.read_text("folder/hello.txt")["content"]


@then('it contains "hello.txt" with content "from memory"')
def check_memory(context):
    assert [entry["name"] for entry in context.memory_entries] == ["hello.txt"]
    assert context.memory_content == "from memory"


@when("the in-memory file is edited")
def edit_memory(context):
    try:
        context.service.write_text("folder/hello.txt", "updated memory")
        context.error = None
    except UnsupportedOperationError as error:
        context.error = error


@then('the in-memory file still contains "{content}"')
def check_memory_content(context, content):
    assert context.service.read_text("folder/hello.txt")["content"] == content


@when("the in-memory file is copied and deleted")
def copy_delete_memory(context):
    context.service.transfer(["folder/hello.txt"], "", mode="copy")
    assert context.service.read_text("hello.txt")["content"] == "from memory"
    context.service.delete(["hello.txt"])


@then("the copied in-memory file no longer exists")
def check_deleted_memory(context):
    try:
        context.service.read_text("hello.txt")
    except EntryNotFoundError:
        return
    raise AssertionError("Deleted file is still readable")


@given("an in-memory source and destination with the same file name")
def memory_conflicts(context):
    context.storage = InMemoryStorage()
    context.storage.save("source/report.txt", ContentFile(b"new"))
    context.storage.save("target/report.txt", ContentFile(b"original"))
    context.service = FileManagerService(storage=context.storage)


@when("an in-memory file is copied with overwrite")
def memory_overwrite_copy(context):
    try:
        context.service.transfer(["source/report.txt"], "target", mode="copy", conflict="overwrite")
        context.error = None
    except UnsupportedOperationError as error:
        context.error = error


@when("an in-memory file is uploaded with overwrite")
def memory_overwrite_upload(context):
    try:
        context.service.upload_files("target", [SimpleUploadedFile("report.txt", b"new")], "overwrite")
        context.error = None
    except UnsupportedOperationError as error:
        context.error = error


@then('the in-memory destination still contains "{content}"')
def memory_original(context, content):
    with context.storage.open("target/report.txt", "rb") as file:
        assert file.read() == content.encode()
