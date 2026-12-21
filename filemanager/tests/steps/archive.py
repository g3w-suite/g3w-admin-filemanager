import gzip
import io
import os
import tarfile
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

import py7zr
from behave import given, then, when

from filemanager.exceptions import EntryConflictError, InvalidPathError
from filemanager.service import FileManagerService


@given("an isolated file manager")
def isolated_filemanager(context):
    directory = tempfile.TemporaryDirectory()
    context.add_cleanup(directory.cleanup)
    context.root = Path(directory.name)
    context.service = FileManagerService(root_dir=context.root)


@given('a file "{name}" with content "{content}"')
def existing_file(context, name, content):
    (context.root / name).write_text(content, encoding="utf-8")


@given('a {format} archive containing "{name}" with content "{content}"')
def archive_with_file(context, format, name, content):
    context.archive = {
        "ZIP": "bundle.zip", "TAR": "bundle.tar", "TAR.GZ": "bundle.tar.gz",
        "GZ": f"{name}.gz", "7Z": "bundle.7z",
    }[format]
    target = context.root / context.archive
    data = content.encode()
    if format == "ZIP":
        with zipfile.ZipFile(target, "w") as archive:
            archive.writestr(name, data)
    elif format in {"TAR", "TAR.GZ"}:
        with tarfile.open(target, "w:gz" if format == "TAR.GZ" else "w") as archive:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    elif format == "GZ":
        with gzip.open(target, "wb") as archive:
            archive.write(data)
    else:
        with py7zr.SevenZipFile(target, "w") as archive:
            # Create an unsafe fixture even when the 7z writer rejects it on Windows.
            with patch("py7zr.py7zr.check_archive_path", return_value=True):
                archive.writestr(data, name)


@given("a ZIP archive containing a file and a child of that file")
def conflicting_archive(context):
    context.archive = "bundle.zip"
    with zipfile.ZipFile(context.root / context.archive, "w") as archive:
        archive.writestr("entry", "file")
        archive.writestr("entry/child.txt", "child")


@given("the archive is stored in a subfolder")
def archive_in_subfolder(context):
    folder = context.root / "folder"
    folder.mkdir()
    (context.root / context.archive).rename(folder / context.archive)
    context.archive = "folder/" + context.archive


@given('a {format} archive containing the empty directory "{name}"')
def archive_with_empty_directory(context, format, name):
    context.archive = {"ZIP": "empty.zip", "TAR": "empty.tar", "7Z": "empty.7z"}[format]
    target = context.root / context.archive
    if format == "ZIP":
        with zipfile.ZipFile(target, "w") as archive:
            archive.writestr(name + "/", "")
    elif format == "TAR":
        with tarfile.open(target, "w") as archive:
            info = tarfile.TarInfo(name)
            info.type = tarfile.DIRTYPE
            archive.addfile(info)
    else:
        source = context.root / "source-empty"
        source.mkdir()
        with py7zr.SevenZipFile(target, "w") as archive:
            archive.write(source, name)


@given("existing files \"a.txt\" and \"b.txt\" and a ZIP with replacements")
def archive_with_replacements(context):
    context.archive = "bundle.zip"
    with zipfile.ZipFile(context.root / context.archive, "w") as archive:
        for name in ("a.txt", "b.txt"):
            (context.root / name).write_text("old " + name)
            archive.writestr(name, "new " + name)


@when("the archive is extracted")
@when("the archive is extracted again without overwriting")
def extract_archive(context):
    try:
        if context.archive.endswith(".zip"):
            context.entries = context.service.extract_zip(context.archive)
        else:
            context.entries = context.service.extract_archive(context.archive)
        context.error = None
    except (InvalidPathError, EntryConflictError) as error:
        context.error = error


@when("the archive is extracted with overwriting")
def extract_with_overwrite(context):
    context.entries = context.service.extract_zip(context.archive, overwrite=True)


@when('"{name}" is changed to "{content}"')
def change_file(context, name, content):
    (context.root / name).write_text(content, encoding="utf-8")


@when('the archive entry name "{name}" is validated')
def validate_archive_entry(context, name):
    try:
        context.validated_name = context.service._validate_archive_member_name(name, False)
        context.error = None
    except InvalidPathError as error:
        context.error = error


@given("a staging directory with a symlink outside it")
def staging_symlink(context):
    context.staging = context.root / "staging"
    context.staging.mkdir()
    outside = context.root / "outside"
    outside.mkdir()
    try:
        (context.staging / "link").symlink_to(outside, target_is_directory=True)
    except OSError as error:
        if getattr(error, "winerror", None) == 1314:
            context.scenario.skip("Creating symlinks requires Windows developer mode")
            return
        raise


@when("a staging path through the symlink is validated")
def validate_staging_path(context):
    try:
        context.service._archive_staging_path(context.staging, "link/escape.txt")
        context.error = None
    except InvalidPathError as error:
        context.error = error


@when('extraction fails while installing "{name}"')
def fail_extraction_commit(context, name):
    link = os.link

    def fail_link(source, target):
        if Path(target).name == name:
            raise OSError("disk failure")
        return link(source, target)

    try:
        with patch("filemanager.service.os.link", side_effect=fail_link):
            context.service.extract_archive(context.archive, overwrite=True)
    except OSError as error:
        context.error = error
    else:
        raise AssertionError("Extraction unexpectedly succeeded")


@when("extraction and restoration both fail")
def fail_extraction_restore(context):
    replace = os.replace

    def fail_restore(source, target):
        if Path(source).parent.name.startswith(".fb-extract-backup-"):
            raise OSError("restore failed")
        return replace(source, target)

    try:
        with patch("filemanager.service.os.link", side_effect=OSError("write failed")), \
             patch("filemanager.service.os.replace", side_effect=fail_restore):
            context.service.extract_archive(context.archive, overwrite=True)
    except OSError as error:
        context.error = error
    else:
        raise AssertionError("Extraction unexpectedly succeeded")


@when('another process creates "{name}" during extraction')
def create_during_extraction(context, name):
    link = os.link

    def concurrent_create(source, target):
        Path(target).write_text("concurrent")
        return link(source, target)

    try:
        with patch("filemanager.service.os.link", side_effect=concurrent_create):
            context.service.extract_archive(context.archive)
    except EntryConflictError as error:
        context.error = error
    else:
        raise AssertionError("Extraction unexpectedly succeeded")


@then('"{name}" contains "{content}"')
def check_file(context, name, content):
    assert (context.root / name).read_text(encoding="utf-8") == content


@then('the extracted entry is reported as "{name}"')
def check_extracted_entry(context, name):
    assert context.entries[0]["path"] == name


@then("extraction is rejected because the file exists")
def check_conflict(context):
    assert isinstance(context.error, EntryConflictError), context.error


@then("extraction is rejected as an unsafe path")
@then("the entry name is rejected as an unsafe path")
@then("the staging path is rejected as unsafe")
def check_unsafe_path(context):
    assert isinstance(context.error, InvalidPathError), context.error


@then("no file is created outside the destination")
def no_escape(context):
    assert not (context.root / "escape.txt").exists()


@then('"{name}" does not exist')
def missing_path(context, name):
    assert not (context.root / name).exists()


@then('"{name}" is a directory')
def directory_exists(context, name):
    assert (context.root / name).is_dir()


@then('the validated entry name is "{name}"')
def validated_name(context, name):
    assert context.error is None
    assert context.validated_name == name


@then("no extraction backups remain")
def no_extraction_backup(context):
    assert not list(context.root.glob(".fb-extract-backup-*"))


@then("the extraction reports a disk failure")
def extraction_disk_failure(context):
    assert isinstance(context.error, OSError)
    assert str(context.error) == "disk failure"


@then("the extraction error identifies the remaining backup")
def backup_error(context):
    assert "backup remains at" in str(context.error)


@then('the extraction backup contains "{content}"')
def backup_content(context, content):
    backups = list(context.root.glob(".fb-extract-backup-*/0"))
    assert len(backups) == 1
    assert backups[0].read_text() == content
