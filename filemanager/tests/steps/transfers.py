import os
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from behave import given, then, when
from django.core.files.base import ContentFile
from django.core.files.storage import InMemoryStorage
from django.core.files.uploadedfile import SimpleUploadedFile

from filemanager.exceptions import (
    EntryConflictError, InvalidPathError, TransferError, UnsupportedOperationError,
)
from filemanager.service import FileManagerService


def rejected(function, exception):
    try:
        function()
    except exception as error:
        return error
    raise AssertionError(f"Expected {exception.__name__}")


def symlink(context, link, target, directory=False):
    try:
        link.symlink_to(target, target_is_directory=directory)
    except OSError as error:
        if getattr(error, "winerror", None) == 1314:
            context.scenario.skip("Creating symlinks requires Windows developer mode")
            return
        raise


@given("files linked to targets outside the root")
def external_links(context):
    outside = tempfile.TemporaryDirectory()
    context.add_cleanup(outside.cleanup)
    secret = Path(outside.name) / "secret.txt"
    secret.write_text("top secret")
    symlink(context, context.root / "escape.txt", secret)
    if not context.scenario.status.name == "skipped":
        symlink(context, context.root / "broken_escape.txt", Path(outside.name) / "missing.txt")


@then("external links are not listed or accessible")
def external_links_blocked(context):
    names = [entry["name"] for entry in context.entries]
    assert "escape.txt" not in names and "broken_escape.txt" not in names
    rejected(lambda: context.service.read_text("escape.txt"), InvalidPathError)
    rejected(lambda: context.service.normalize_rel_path("broken_escape.txt"), InvalidPathError)


@given("a source folder containing an external symlink")
def source_external_link(context):
    (context.root / "source").mkdir()
    (context.root / "target").mkdir()
    outside = tempfile.TemporaryDirectory()
    context.add_cleanup(outside.cleanup)
    (Path(outside.name) / "secret.txt").write_text("outside")
    symlink(context, context.root / "source" / "link", outside.name, directory=True)


@when("the folder is copied to the destination")
def copy_external_link(context):
    context.service.transfer(["source"], "target", mode="copy")


@then("the external symlink is preserved but its target is hidden")
def external_link_hidden(context):
    assert (context.root / "target" / "source" / "link").is_symlink()
    assert context.service.list_dir("target/source")["entries"] == []


@when("an internal symlink in the copy is deleted")
def delete_internal_link(context):
    link = context.root / "target" / "source" / "internal"
    symlink(context, link, context.root / "source", directory=True)
    context.service.delete(["target/source/internal"])


@then("its target folder remains")
def target_remains(context):
    assert (context.root / "source").is_dir()


@given("a nested source folder with a file and an empty destination")
def nested_source(context):
    (context.root / "src" / "nested").mkdir(parents=True)
    (context.root / "src" / "nested" / "a.txt").write_text("hello")
    (context.root / "dst").mkdir()


@when("the source is moved into its child or copied into itself")
def invalid_cycles(context):
    rejected(lambda: context.service.transfer(["src"], "src/nested", mode="move"), InvalidPathError)
    rejected(lambda: context.service.transfer(["src"], "src", mode="copy"), InvalidPathError)


@then("both transfers are rejected as unsafe")
def cycles_rejected(context):
    assert (context.root / "src" / "nested" / "a.txt").exists()


@when("the nested file is copied to the destination")
def copy_nested(context):
    context.result = context.service.transfer(["src/nested/a.txt"], "dst", mode="copy")


@then("both the original and the copy exist")
def check_nested_copy(context):
    assert context.result[0]["path"] == "dst/a.txt"
    assert (context.root / "src" / "nested" / "a.txt").exists()
    assert (context.root / "dst" / "a.txt").exists()


@when("the nested folder is moved to the destination")
def move_nested(context):
    context.result = context.service.transfer(["src/nested"], "dst", mode="move")


@then("the original folder is gone and the moved file exists")
def check_nested_move(context):
    assert context.result[0]["path"] == "dst/nested"
    assert not (context.root / "src" / "nested").exists()
    assert (context.root / "dst" / "nested" / "a.txt").exists()


@given("two source files and an empty destination")
def two_sources(context):
    (context.root / "src").mkdir()
    (context.root / "dst").mkdir()
    for name in ("a.txt", "b.txt"):
        (context.root / "src" / name).write_text(name)


@given("two source files and a conflicting destination file")
def conflicting_sources(context):
    two_sources(context)
    (context.root / "dst" / "b.txt").write_text("existing")


@when("both files are moved without overwriting")
def reject_conflict(context):
    context.error = rejected(
        lambda: context.service.transfer(["src/a.txt", "src/b.txt"], "dst", mode="move"),
        EntryConflictError,
    )


@then("the transfer is rejected because a destination exists")
def transfer_conflict(context):
    assert isinstance(context.error, EntryConflictError)


@then("the first source remains without a destination copy")
def first_source_remains(context):
    assert (context.root / "src" / "a.txt").exists()
    assert not (context.root / "dst" / "a.txt").exists()


@given('two folders each containing a different "item.txt"')
def duplicate_sources(context):
    for folder in ("one", "two", "dst"):
        (context.root / folder).mkdir()
    for folder in ("one", "two"):
        (context.root / folder / "item.txt").write_text(folder)


@when("both items are copied using automatic renaming")
def rename_copies(context):
    context.service.transfer(
        ["one/item.txt", "two/item.txt"], "dst", mode="copy", conflict="rename"
    )


@then("the destination contains both uniquely named items")
def renamed_copies(context):
    assert (context.root / "dst" / "item.txt").read_text() == "one"
    assert (context.root / "dst" / "item (1).txt").read_text() == "two"


@given("two source files and two destination files with older content")
def batch_overwrites(context):
    two_sources(context)
    for name in ("a.txt", "b.txt"):
        (context.root / "src" / name).write_text("new " + name)
        (context.root / "dst" / name).write_text("old " + name)


def fail_second_link(source, target):
    if Path(target).name == "b.txt":
        raise OSError("commit failed")
    return original_link(source, target)


original_link = os.link


@when("the second batch {mode} fails during installation")
def failed_batch_commit(context, mode):
    with TestCase().assertLogs("filemanager.service", level="ERROR"), \
         patch("filemanager.service.os.link", side_effect=fail_second_link):
        context.error = rejected(
            lambda: context.service.transfer(
                ["src/a.txt", "src/b.txt"], "dst", mode=mode, conflict="overwrite"
            ), TransferError,
        )


@then("the transfer reports failure")
def transfer_failed(context):
    assert isinstance(context.error, TransferError)


@then("all source and destination contents are restored")
def restored_batch(context):
    for name in ("a.txt", "b.txt"):
        assert (context.root / "src" / name).read_text() == "new " + name
        assert (context.root / "dst" / name).read_text() == "old " + name


@then("no transfer backups remain")
def no_transfer_backups(context):
    assert not list(context.root.rglob(".fb-transfer-*"))


@when("a batch move and restoration of the first source fail")
def failed_batch_restore(context):
    replace_file = os.replace

    def fail_restore(source, target):
        if Path(source).parent.name.startswith(".fb-transfer-source-") and Path(target).name == "a.txt":
            raise OSError("restore failed")
        return replace_file(source, target)

    with TestCase().assertLogs("filemanager.service", level="ERROR") as logs, \
         patch("filemanager.service.os.link", side_effect=fail_second_link), \
         patch("filemanager.service.os.replace", side_effect=fail_restore):
        context.error = rejected(
            lambda: context.service.transfer(["src/a.txt", "src/b.txt"], "dst", mode="move"),
            TransferError,
        )
    context.logs = logs.output


@then("the transfer reports incomplete restoration")
def incomplete_restore(context):
    assert "could not be fully restored" in str(context.error)


@then("the original source is retained in a logged backup")
def source_backup(context):
    backups = list((context.root / "src").glob(".fb-transfer-source-*/original"))
    assert len(backups) == 1
    assert backups[0].read_text() == "a.txt"
    assert str(backups[0].parent) in "\n".join(context.logs)


@then("the second source remains and the first destination is absent")
def second_source_remains(context):
    assert (context.root / "src" / "b.txt").read_text() == "b.txt"
    assert not (context.root / "dst" / "a.txt").exists()


@given("source and destination folders with different files and a second source file")
def batch_folders(context):
    (context.root / "src" / "folder").mkdir(parents=True)
    (context.root / "dst" / "folder").mkdir(parents=True)
    (context.root / "src" / "folder" / "new.txt").write_text("new")
    (context.root / "dst" / "folder" / "old.txt").write_text("old")
    (context.root / "src" / "file.txt").write_text("file")


@when("the batch folder move fails during installation")
def failed_batch_folder(context):
    with TestCase().assertLogs("filemanager.service", level="ERROR"), \
         patch("filemanager.service.os.link", side_effect=OSError("commit failed")):
        rejected(
            lambda: context.service.transfer(
                ["src/folder", "src/file.txt"], "dst", mode="move", conflict="overwrite"
            ), TransferError,
        )


@then("both folders and the second source file retain their original contents")
def restored_batch_folders(context):
    assert (context.root / "src" / "folder" / "new.txt").read_text() == "new"
    assert (context.root / "dst" / "folder" / "old.txt").read_text() == "old"
    assert (context.root / "src" / "file.txt").read_text() == "file"


@given("two source files in an in-memory storage")
def memory_batch(context):
    context.storage = InMemoryStorage()
    context.storage.save("source/a.txt", ContentFile(b"a"))
    context.storage.save("source/b.txt", ContentFile(b"b"))
    context.service = FileManagerService(storage=context.storage)


@when("both in-memory files are moved")
def reject_memory_batch(context):
    context.error = rejected(
        lambda: context.service.transfer(["source/a.txt", "source/b.txt"], "", mode="move"),
        UnsupportedOperationError,
    )


@then("both in-memory source files remain without destination copies")
def memory_sources_remain(context):
    assert context.storage.exists("source/a.txt")
    assert context.storage.exists("source/b.txt")
    assert not context.storage.exists("a.txt")


@when('batch staging fails with "{failure}"')
def failed_batch_staging(context, failure):
    error = OSError("disk full") if failure == "disk full" else RuntimeError("unexpected failure")
    expected = TransferError if failure == "disk full" else RuntimeError
    with patch("filemanager.service.logger") as logger, \
         patch.object(context.service, "_copy_single", side_effect=error):
        context.error = rejected(
            lambda: context.service.transfer(["src/a.txt", "src/b.txt"], "dst", mode="move"),
            expected,
        )
        if failure == "disk full":
            logger.exception.assert_called_once()


@then("the staging failure is reported")
def staging_error(context):
    assert isinstance(context.error, (TransferError, RuntimeError))


@then("both source files remain without destination copies")
def sources_remain(context):
    for name in ("a.txt", "b.txt"):
        assert (context.root / "src" / name).read_text() == name
        assert not (context.root / "dst" / name).exists()


@when("both files are moved successfully")
def successful_batch(context):
    context.service.transfer(["src/a.txt", "src/b.txt"], "dst", mode="move")


@then("both destination files contain their original content")
def batch_destination(context):
    for name in ("a.txt", "b.txt"):
        assert (context.root / "dst" / name).read_text() == name


@then("both source files are gone")
def batch_sources_gone(context):
    for name in ("a.txt", "b.txt"):
        assert not (context.root / "src" / name).exists()


@given("a source symlink to another folder inside the root")
def batch_symlink(context):
    (context.root / "src" / "nested").mkdir(parents=True)
    (context.root / "dst").mkdir()
    (context.root / "reference").mkdir()
    (context.root / "reference" / "data.txt").write_text("data")
    (context.root / "src" / "nested" / "file.txt").write_text("file")
    symlink(context, context.root / "src" / "nested" / "link", context.root / "reference", True)


@when("the symlink and a file are moved together")
def move_symlink(context):
    context.service.transfer(["src/nested/link", "src/nested/file.txt"], "dst", mode="move")


@then("the moved symlink still points to the original target")
def moved_symlink(context):
    assert (context.root / "dst" / "link").is_symlink()
    assert (context.root / "dst" / "link" / "data.txt").read_text() == "data"


@when("a relative symlink would escape after the move")
def escaping_symlink(context):
    link = context.root / "src" / "nested" / "link"
    symlink(context, link, "../../reference", True)
    (context.root / "src" / "nested" / "file.txt").write_text("file")
    (context.root / "other").mkdir()
    context.error = rejected(
        lambda: context.service.transfer(["src/nested/link", "src/nested/file.txt"], "other", mode="move"),
        InvalidPathError,
    )


@then("the batch move is rejected and the sources remain")
def escaping_symlink_blocked(context):
    assert isinstance(context.error, InvalidPathError)
    assert (context.root / "src" / "nested" / "link").is_symlink()
    assert (context.root / "src" / "nested" / "file.txt").read_text() == "file"
    assert not list((context.root / "other").iterdir())


@when("batch cleanup fails after a move")
def failed_cleanup(context):
    with TestCase().assertLogs("filemanager.service", level="ERROR"), \
         patch("filemanager.service.shutil.rmtree", side_effect=OSError("cleanup failed")):
        context.error = rejected(
            lambda: context.service.transfer(["src/a.txt", "src/b.txt"], "dst", mode="move"),
            TransferError,
        )


@then("the transfer reports completion despite cleanup failure")
def cleanup_reported(context):
    assert "Transfer completed" in str(context.error)


@then("source recovery backups remain")
def source_backups_remain(context):
    assert len(list((context.root / "src").glob(".fb-transfer-source-*"))) == 2


@given("overlapping source and destination folders")
def overlapping_sources(context):
    (context.root / "src" / "folder").mkdir(parents=True)
    (context.root / "dst" / "folder").mkdir(parents=True)
    (context.root / "src" / "folder" / "item.txt").write_text("source")
    (context.root / "dst" / "folder" / "item.txt").write_text("destination")


@when("overlapping entries are moved with overwrite")
def reject_overlaps(context):
    for paths in (
        ["src/folder", "src/folder/item.txt"],
        ["src/folder", "src/folder"],
        ["src/folder", "dst/folder/item.txt"],
    ):
        rejected(
            lambda: context.service.transfer(paths, "dst", mode="move", conflict="overwrite"),
            InvalidPathError,
        )


@then("all overlapping transfers are rejected")
def overlaps_rejected(context):
    assert (context.root / "src" / "folder").is_dir()


@then("the source and destination contents are unchanged")
def overlap_contents(context):
    assert (context.root / "src" / "folder" / "item.txt").read_text() == "source"
    assert (context.root / "dst" / "folder" / "item.txt").read_text() == "destination"


@given("a source and destination file with different contents")
def overwrite_files(context):
    (context.root / "src").mkdir()
    (context.root / "dst").mkdir()
    (context.root / "src" / "a.txt").write_text("new")
    (context.root / "dst" / "a.txt").write_text("original")


@when("an overwrite copy fails")
def failed_overwrite_copy(context):
    with patch.object(context.service, "_copy_single", side_effect=OSError("copy failed")):
        rejected(
            lambda: context.service.transfer(["src/a.txt"], "dst", mode="copy", conflict="overwrite"),
            OSError,
        )


@then('the destination file still contains "{content}"')
def destination_contents(context, content):
    assert (context.root / "dst" / "a.txt").read_text() == content


@when("the source file is moved with overwrite")
def overwrite_move(context):
    context.service.transfer(["src/a.txt"], "dst", mode="move", conflict="overwrite")


@then("the destination contains the new file and the source is gone")
def overwrite_moved(context):
    assert (context.root / "dst" / "a.txt").read_text() == "new"
    assert not (context.root / "src" / "a.txt").exists()


@when("an existing folder is overwritten by another folder")
def overwrite_folder(context):
    (context.root / "src" / "folder").mkdir()
    (context.root / "dst" / "folder").mkdir()
    (context.root / "src" / "folder" / "new.txt").write_text("new")
    (context.root / "dst" / "folder" / "old.txt").write_text("old")
    context.service.transfer(["src/folder"], "dst", mode="copy", conflict="overwrite")


@then("only the new folder contents remain")
def overwritten_folder(context):
    assert (context.root / "dst" / "folder" / "new.txt").exists()
    assert not (context.root / "dst" / "folder" / "old.txt").exists()


@when("a folder is copied over its own ancestor")
def reject_ancestor_overwrite(context):
    (context.root / "outer" / "inner" / "outer").mkdir(parents=True)
    context.error = rejected(
        lambda: context.service.transfer(["outer/inner/outer"], "", mode="copy", conflict="overwrite"),
        InvalidPathError,
    )


@then("the transfer is rejected as unsafe")
def unsafe_transfer(context):
    assert isinstance(context.error, InvalidPathError)


@when("installation of an overwrite copy fails")
def fail_overwrite_commit(context):
    replace_file = os.replace
    calls = 0

    def fail_once(source, target):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("commit failed")
        return replace_file(source, target)

    with patch("filemanager.service.os.replace", side_effect=fail_once):
        context.error = rejected(
            lambda: context.service.transfer(["src/a.txt"], "dst", mode="copy", conflict="overwrite"),
            OSError,
        )


@when("installation and rollback of an overwrite copy fail")
def fail_overwrite_restore(context):
    replace_file = os.replace
    calls = 0

    def fail_replace(source, target):
        nonlocal calls
        calls += 1
        if calls >= 2:
            raise OSError("replacement failed")
        return replace_file(source, target)

    with patch("filemanager.service.os.replace", side_effect=fail_replace):
        context.error = rejected(
            lambda: context.service.transfer(["src/a.txt"], "dst", mode="copy", conflict="overwrite"),
            OSError,
        )


@when("removal of the source fails during an overwrite move")
def fail_source_removal(context):
    with patch.object(context.service, "_delete_single", side_effect=OSError("delete failed")):
        context.error = rejected(
            lambda: context.service.transfer(["src/a.txt"], "dst", mode="move", conflict="overwrite"),
            OSError,
        )


@then("the overwrite error identifies the remaining backup")
def overwrite_backup_error(context):
    assert "backup remains at" in str(context.error)


@then('the overwrite backup contains "{content}"')
def overwrite_backup_contents(context, content):
    backups = list((context.root / "dst").glob(".fb-transfer-*/backup"))
    assert len(backups) == 1
    assert backups[0].read_text() == content


@then('the source file still contains "{content}"')
def overwrite_source_contents(context, content):
    assert (context.root / "src" / "a.txt").read_text() == content


@given('"report.txt" has POSIX permissions 0644')
def file_permissions(context):
    if os.name == "nt":
        context.scenario.skip("POSIX permission bits are not available on Windows")
        return
    context.permission_file = context.root / "report.txt"
    context.permission_file.write_text("original")
    context.permission_file.chmod(0o644)


@when("the file is edited and overwritten by an upload")
def overwrite_permissions(context):
    context.service.write_text("report.txt", "edited")
    assert context.permission_file.stat().st_mode & 0o777 == 0o644
    context.service.upload_files("", [SimpleUploadedFile("report.txt", b"upload")], "overwrite")


@then("its POSIX permissions are still 0644")
def check_permissions(context):
    assert context.permission_file.stat().st_mode & 0o777 == 0o644
