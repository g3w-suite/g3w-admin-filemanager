"""Storage-agnostic backend service for filemanager."""

from __future__ import annotations

import fnmatch
import gzip
import logging
import mimetypes
import ntpath
import os
import posixpath
import shutil
import stat
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import py7zr
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, Storage
from django.utils.translation import gettext as _

from .conf import FileManagerConfigData, resolve_storage
from .exceptions import (
    EntryConflictError,
    EntryNotFoundError,
    FileManagerError,
    FileTooLargeError,
    InvalidPathError,
    PermissionDeniedError,
    TransferError,
    UnsupportedOperationError,
)

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".avif", ".svg"}
PDF_EXTENSIONS = {".pdf"}
ARCHIVE_EXTENSIONS = {".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar"}
EXTENSIONLESS_EDITABLE_NAMES = {"README", "LICENSE", "Makefile", "Dockerfile"}

# Only passive media formats may be rendered inline; HTML/SVG remain attachment-only to prevent XSS.
SAFE_INLINE_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "image/bmp",
    "image/avif",
    "application/pdf",
}

SORT_FIELDS = {"name", "size", "modified", "actions"}


@dataclass(frozen=True)
class DownloadHandle:
    """Descriptor returned when opening a file for download or inline preview."""

    stream: object
    filename: str
    mime_type: str
    size: int | None
    allow_inline: bool


class FileManagerService:
    """Encapsulates all validated filesystem/storage operations within a root."""

    def __init__(
        self,
        root_dir: str | Path | None = None,
        storage: Storage | None = None,
        config: FileManagerConfigData | None = None,
    ) -> None:
        self.config = config or FileManagerConfigData.from_settings()
        self.storage = resolve_storage(root_dir=root_dir, storage=storage)
        self.is_local_fs = isinstance(self.storage, FileSystemStorage)
        self._root_real = (
            Path(self.storage.location).resolve() if self.is_local_fs else None
        )

    # ------------------------------------------------------------------
    # Path normalization & security guards
    # ------------------------------------------------------------------
    def _is_hidden_name(self, name: str) -> bool:
        return any(fnmatch.fnmatch(name, pat) for pat in self.config.hidden_patterns)

    def normalize_rel_path(self, rel_path: str | None) -> str:
        """Validate and normalize a relative POSIX path inside the root."""
        if rel_path is None:
            return ""
        if not isinstance(rel_path, str):
            raise InvalidPathError(_("Path must be a string."))
        raw = rel_path.strip()
        if not raw:
            return ""
        if "\x00" in raw or "\\" in raw or raw.startswith("/"):
            raise InvalidPathError(_("Invalid path characters or absolute path."))

        trimmed = raw.rstrip("/")
        if not trimmed:
            return ""

        parts = trimmed.split("/")
        for part in parts:
            if part in {"", ".", ".."}:
                raise InvalidPathError(_("Path traversal segments are not allowed."))
            if self._is_hidden_name(part):
                raise InvalidPathError(_("Access to hidden entries is not allowed."))

        normalized = posixpath.join(*parts)
        if self.is_local_fs:
            self._ensure_local_containment(normalized)
        return normalized

    def validate_entry_name(self, name: str) -> str:
        """Validate a single file or directory name (no path separators)."""
        if not isinstance(name, str):
            raise InvalidPathError(_("Entry name must be a string."))
        cleaned = name.strip()
        if (
            not cleaned
            or cleaned in {".", ".."}
            or "/" in cleaned
            or "\\" in cleaned
            or "\x00" in cleaned
        ):
            raise InvalidPathError(_("Invalid file or folder name."))
        if self._is_hidden_name(cleaned):
            raise InvalidPathError(_("Hidden entry names are not allowed."))
        return cleaned

    def _local_path(self, rel_path: str) -> Path:
        if not self.is_local_fs or self._root_real is None:
            raise UnsupportedOperationError(
                _("Local filesystem path unavailable for this storage.")
            )
        candidate = (
            Path(self.storage.location, rel_path)
            if rel_path
            else Path(self.storage.location)
        )
        return candidate

    def _ensure_local_containment(self, rel_path: str) -> Path:
        """Verify that neither candidate nor any symlink target escapes root."""
        assert self._root_real is not None
        candidate = self._local_path(rel_path)
        resolved = Path(os.path.realpath(candidate))
        if resolved != self._root_real and not resolved.is_relative_to(self._root_real):
            raise InvalidPathError(_("Path escapes configured root directory."))
        return candidate

    def _is_safe_local_entry(self, rel_path: str) -> bool:
        if not self.is_local_fs or self._root_real is None:
            return True
        try:
            self._ensure_local_containment(rel_path)
            return True
        except InvalidPathError:
            return False

    def _require_writable(self) -> None:
        if self.config.read_only:
            raise PermissionDeniedError(_("File manager is configured in read-only mode."))

    # ------------------------------------------------------------------
    # Entry metadata helpers
    # ------------------------------------------------------------------
    def _entry_exists(self, rel_path: str) -> bool:
        if not rel_path:
            return True
        if self.is_local_fs:
            candidate = self._ensure_local_containment(rel_path)
            return candidate.exists()
        if self.storage.exists(rel_path):
            return True
        return self._is_dir(rel_path)

    def _is_dir(self, rel_path: str) -> bool:
        if not rel_path:
            return True
        if self.is_local_fs:
            return self._ensure_local_containment(rel_path).is_dir()
        parent = posixpath.dirname(rel_path)
        name = posixpath.basename(rel_path)
        try:
            dirs, _ = self.storage.listdir(parent)
            return name in dirs
        except Exception:
            return False

    def _is_file(self, rel_path: str) -> bool:
        if not rel_path:
            return False
        if self.is_local_fs:
            return self._ensure_local_containment(rel_path).is_file()
        return self.storage.exists(rel_path) and not self._is_dir(rel_path)

    def _is_editable_name(self, name: str) -> bool:
        ext = posixpath.splitext(name)[1].lower()
        return ext in self.config.editable_extensions or name in EXTENSIONLESS_EDITABLE_NAMES

    def _categorize_entry(self, name: str, is_dir: bool) -> tuple[str, str, bool, bool]:
        if is_dir:
            return "folder", "inode/directory", False, False
        ext = posixpath.splitext(name)[1].lower()
        mime_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        editable = self._is_editable_name(name)
        if ext in IMAGE_EXTENSIONS:
            return "image", mime_type, editable, mime_type in SAFE_INLINE_MIME_TYPES
        if ext in PDF_EXTENSIONS:
            return "pdf", mime_type, False, True
        if ext in ARCHIVE_EXTENSIONS:
            return "archive", mime_type, False, False
        if editable or mime_type.startswith("text/"):
            return "text", mime_type, editable, True
        return "other", mime_type, False, False

    def _build_entry_dict(self, rel_path: str, is_dir: bool) -> dict:
        name = posixpath.basename(rel_path)
        category, mime_type, editable, previewable = self._categorize_entry(name, is_dir)
        size = None
        modified_iso = None
        modified_ts = 0.0

        if self.is_local_fs:
            stat = self._local_path(rel_path).stat()
            if not is_dir:
                size = stat.st_size
            dt = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
            modified_iso = dt.isoformat()
            modified_ts = stat.st_mtime
        else:
            if not is_dir:
                try:
                    size = self.storage.size(rel_path)
                except Exception:
                    size = None
                try:
                    dt = self.storage.get_modified_time(rel_path)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    modified_iso = dt.isoformat()
                    modified_ts = dt.timestamp()
                except Exception:
                    modified_iso = None

        return {
            "name": name,
            "path": rel_path,
            "is_dir": is_dir,
            "size": size,
            "modified_at": modified_iso,
            "_modified_ts": modified_ts,
            "mime_type": mime_type,
            "category": category,
            "editable": editable and not self.config.read_only,
            "previewable": previewable,
        }

    def _build_breadcrumbs(self, rel_path: str) -> list[dict]:
        crumbs = [{"name": self.config.root_label, "path": ""}]
        if not rel_path:
            return crumbs
        acc = []
        for part in rel_path.split("/"):
            acc.append(part)
            crumbs.append({"name": part, "path": "/".join(acc)})
        return crumbs

    def _list_raw_children(self, rel_path: str) -> tuple[list[str], list[str]]:
        if self.is_local_fs:
            dir_path = self._ensure_local_containment(rel_path)
            if not dir_path.exists():
                raise EntryNotFoundError(
                    _("Directory '%(path)s' does not exist.") % {"path": rel_path}
                )
            if not dir_path.is_dir():
                raise UnsupportedOperationError(
                    _("'%(path)s' is not a directory.") % {"path": rel_path}
                )
            dirs: list[str] = []
            files: list[str] = []
            with os.scandir(dir_path) as entries:
                for entry in entries:
                    if self._is_hidden_name(entry.name):
                        continue
                    child_rel = posixpath.join(rel_path, entry.name) if rel_path else entry.name
                    if not self._is_safe_local_entry(child_rel):
                        continue
                    if entry.is_dir():
                        dirs.append(entry.name)
                    elif entry.is_file():
                        files.append(entry.name)
            return dirs, files

        if rel_path and not self._is_dir(rel_path):
            raise EntryNotFoundError(
                _("Directory '%(path)s' does not exist.") % {"path": rel_path}
            )
        dirs, files = self.storage.listdir(rel_path)
        return (
            [d for d in dirs if not self._is_hidden_name(d)],
            [f for f in files if not self._is_hidden_name(f)],
        )

    # ------------------------------------------------------------------
    # Public read operations
    # ------------------------------------------------------------------
    def list_dir(
        self,
        rel_path: str = "",
        sort_by: str = "name",
        order: str = "asc",
        query: str = "",
    ) -> dict:
        """List directory contents with breadcrumbs, filtering, and sorting."""
        norm_path = self.normalize_rel_path(rel_path)
        sort_field = sort_by if sort_by in SORT_FIELDS else "name"
        reverse = order.lower() == "desc"
        needle = (query or "").strip().lower()

        dir_names, file_names = self._list_raw_children(norm_path)
        entries: list[dict] = []

        for is_dir, names in ((True, dir_names), (False, file_names)):
            for name in names:
                if needle and needle not in name.lower():
                    continue
                child_rel = posixpath.join(norm_path, name) if norm_path else name
                entries.append(self._build_entry_dict(child_rel, is_dir=is_dir))

        def sort_key(item: dict):
            if sort_field == "size":
                return (item["size"] if item["size"] is not None else -1, item["name"].lower())
            if sort_field == "modified":
                return (item["_modified_ts"], item["name"].lower())
            if sort_field == "actions":
                return (
                    2 if item["editable"] else (1 if item["previewable"] else 0),
                    item["category"],
                    item["name"].lower(),
                )
            return item["name"].lower()

        folders = [e for e in entries if e["is_dir"]]
        files = [e for e in entries if not e["is_dir"]]
        folders.sort(key=sort_key, reverse=reverse)
        files.sort(key=sort_key, reverse=reverse)

        ordered = folders + files
        for item in ordered:
            item.pop("_modified_ts", None)

        return {
            "path": norm_path,
            "parent": posixpath.dirname(norm_path) if norm_path else None,
            "breadcrumbs": self._build_breadcrumbs(norm_path),
            "entries": ordered,
            "counts": {"folders": len(folders), "files": len(files)},
        }

    def tree(self, rel_path: str = "", max_depth: int = 2) -> list[dict]:
        """Return directory hierarchy starting at rel_path up to max_depth."""
        norm_path = self.normalize_rel_path(rel_path)
        depth_limit = max(1, min(int(max_depth), 5))

        def walk(current_path: str, depth: int) -> list[dict]:
            dirs, _ = self._list_raw_children(current_path)
            nodes = []
            for name in sorted(dirs, key=str.lower):
                child_rel = posixpath.join(current_path, name) if current_path else name
                sub_dirs, _ = self._list_raw_children(child_rel)
                children = walk(child_rel, depth + 1) if depth < depth_limit else []
                nodes.append(
                    {
                        "name": name,
                        "path": child_rel,
                        "has_children": bool(sub_dirs),
                        "children": children,
                    }
                )
            return nodes

        return walk(norm_path, 1)

    # ------------------------------------------------------------------
    # Write / mutation operations
    # ------------------------------------------------------------------
    def create_folder(self, parent_path: str, name: str) -> dict:
        """Create a new subdirectory inside parent_path."""
        self._require_writable()
        parent_norm = self.normalize_rel_path(parent_path)
        folder_name = self.validate_entry_name(name)
        target_rel = posixpath.join(parent_norm, folder_name) if parent_norm else folder_name

        if not self._is_dir(parent_norm):
            raise EntryNotFoundError(
                _("Parent directory '%(path)s' does not exist.") % {"path": parent_norm}
            )
        if self._entry_exists(target_rel):
            raise EntryConflictError(
                _("'%(name)s' already exists.") % {"name": folder_name}
            )

        if self.is_local_fs:
            target_abs = self._ensure_local_containment(target_rel)
            target_abs.mkdir(parents=False, exist_ok=False)
        else:
            raise UnsupportedOperationError(
                _("Creating empty directories requires a filesystem-backed storage.")
            )
        return self._build_entry_summary(target_rel, is_dir=True)

    def create_file(self, parent_path: str, name: str, content: str = "") -> dict:
        """Create a new text file inside parent_path."""
        self._require_writable()
        parent_norm = self.normalize_rel_path(parent_path)
        file_name = self.validate_entry_name(name)
        target_rel = posixpath.join(parent_norm, file_name) if parent_norm else file_name

        if not self._is_dir(parent_norm):
            raise EntryNotFoundError(
                _("Parent directory '%(path)s' does not exist.") % {"path": parent_norm}
            )
        if self._entry_exists(target_rel):
            raise EntryConflictError(
                _("'%(name)s' already exists.") % {"name": file_name}
            )

        self._validate_upload_extension(file_name)
        encoded = (content or "").encode("utf-8")
        if len(encoded) > self.config.max_edit_size:
            raise FileTooLargeError(_("File content exceeds maximum editable size."))

        try:
            self._save_exact_bytes(target_rel, encoded, overwrite=False)
        except FileExistsError as exc:
            raise EntryConflictError(
                _("'%(name)s' already exists.") % {"name": file_name}
            ) from exc
        return self._build_entry_summary(target_rel, is_dir=False)

    def upload_files(
        self,
        parent_path: str,
        files: Iterable,
        conflict: str = "rename",
    ) -> list[dict]:
        """Save uploaded files into parent_path using conflict strategy (rename|overwrite|skip)."""
        self._require_writable()
        if conflict not in {"rename", "overwrite", "skip"}:
            raise UnsupportedOperationError(
                _("Conflict strategy must be rename, overwrite, or skip.")
            )

        parent_norm = self.normalize_rel_path(parent_path)
        if not self._is_dir(parent_norm):
            raise EntryNotFoundError(
                _("Parent directory '%(path)s' does not exist.") % {"path": parent_norm}
            )

        results: list[dict] = []
        for uploaded in files:
            safe_name = self.validate_entry_name(uploaded.name)
            self._validate_upload_extension(safe_name)
            size = getattr(uploaded, "size", None)
            if size is not None and size > self.config.max_upload_size:
                raise FileTooLargeError(
                    _("'%(name)s' exceeds maximum upload size (%(limit)s bytes).")
                    % {"name": safe_name, "limit": self.config.max_upload_size}
                )

            target_rel = posixpath.join(parent_norm, safe_name) if parent_norm else safe_name
            status = "uploaded"

            if self._entry_exists(target_rel):
                if self._is_dir(target_rel):
                    raise EntryConflictError(
                        _("A folder named '%(name)s' already exists.") % {"name": safe_name}
                    )
                if conflict == "skip":
                    results.append({"name": safe_name, "path": target_rel, "status": "skipped"})
                    continue
                if conflict == "rename":
                    target_rel = self._unique_rel_path(parent_norm, safe_name)
                    status = "renamed"
                elif conflict == "overwrite":
                    status = "overwritten"

            skipped = False
            while True:
                try:
                    self._save_uploaded_file(
                        target_rel, uploaded, overwrite=(conflict == "overwrite")
                    )
                    break
                except FileExistsError as exc:
                    if conflict == "skip":
                        results.append({"name": safe_name, "path": target_rel, "status": "skipped"})
                        skipped = True
                        break
                    if conflict != "rename":
                        raise EntryConflictError(
                            _("'%(name)s' already exists.") % {"name": safe_name}
                        ) from exc
                    target_rel = self._unique_rel_path(parent_norm, safe_name)
                    status = "renamed"
            if skipped:
                continue
            entry = self._build_entry_summary(target_rel, is_dir=False)
            entry["status"] = status
            results.append(entry)

        return results

    def extract_archive(self, rel_path: str, overwrite: bool = False) -> list[dict]:
        """Extract a supported archive into its current directory."""
        self._require_writable()
        archive_rel = self.normalize_rel_path(rel_path)
        if not archive_rel or not self._entry_exists(archive_rel):
            raise EntryNotFoundError(_("'%(path)s' does not exist.") % {"path": archive_rel})
        if self._is_dir(archive_rel):
            raise UnsupportedOperationError(_("Folders cannot be extracted."))
        if not self.is_local_fs:
            raise UnsupportedOperationError(
                _("Archive extraction requires a filesystem-backed storage.")
            )

        destination_rel = posixpath.dirname(archive_rel)
        destination_abs = self._ensure_local_containment(destination_rel)
        name = archive_rel.lower()
        with tempfile.TemporaryDirectory(
            prefix=".fb-extract-", dir=destination_abs
        ) as staging_name:
            staging = Path(staging_name)
            if name.endswith(".zip"):
                members = self._extract_zip(archive_rel, staging)
            elif name.endswith(
                (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
            ):
                members = self._extract_tar(archive_rel, staging)
            elif name.endswith(".7z"):
                members = self._extract_7z(archive_rel, staging)
            elif name.endswith(".gz"):
                members = self._extract_gzip(archive_rel, staging)
            else:
                raise UnsupportedOperationError(
                    _("Supported archive formats: ZIP, 7Z, TAR, TAR.GZ, and GZ.")
                )
            return self._commit_extracted_files(archive_rel, staging, members, overwrite)

    def extract_zip(self, rel_path: str, overwrite: bool = False) -> list[dict]:
        """Backward-compatible ZIP extraction entry point."""
        return self.extract_archive(rel_path, overwrite)

    def _extract_zip(self, archive_rel: str, staging: Path) -> list[tuple[str, int]]:
        members: list[tuple[str, int]] = []
        try:
            with self.storage.open(archive_rel, "rb") as source:
                with zipfile.ZipFile(source) as archive:
                    entries = []
                    directories = []
                    for info in archive.infolist():
                        member = self._validate_archive_member_name(
                            info.filename, bool(info.external_attr >> 16 & 0o170000 == 0o120000)
                        )
                        if info.is_dir():
                            directories.append(member)
                        else:
                            entries.append((member, info.file_size, info))
                    self._validate_archive_members(entries, directories, staging)
                    for directory in directories:
                        self._archive_staging_path(staging, directory).mkdir(
                            parents=True, exist_ok=True
                        )
                    for member, _, info in entries:
                        target = self._archive_staging_path(staging, member)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with archive.open(info) as src, target.open("wb") as dst:
                            self._copy_extracted_stream(src, dst)
                        members.append((member, target.stat().st_size))
            return members
        except (zipfile.BadZipFile, RuntimeError) as exc:
            raise UnsupportedOperationError(_("Invalid or password-protected ZIP archive.")) from exc

    def _extract_tar(self, archive_rel: str, staging: Path) -> list[tuple[str, int]]:
        members: list[tuple[str, int]] = []
        try:
            with self.storage.open(archive_rel, "rb") as source:
                with tarfile.open(fileobj=source, mode="r:*") as archive:
                    entries = []
                    directories = []
                    for info in archive:
                        member = self._validate_archive_member_name(
                            info.name, not (info.isfile() or info.isdir())
                        )
                        if info.isdir():
                            directories.append(member)
                        elif info.isfile():
                            entries.append((member, info.size, info))
                    self._validate_archive_members(entries, directories, staging)
                    for directory in directories:
                        self._archive_staging_path(staging, directory).mkdir(
                            parents=True, exist_ok=True
                        )
                    for member, _, info in entries:
                        target = self._archive_staging_path(staging, member)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        stream = archive.extractfile(info)
                        if stream is None:
                            raise UnsupportedOperationError(_("Invalid archive entry."))
                        with stream, target.open("wb") as dst:
                            self._copy_extracted_stream(stream, dst)
                        members.append((member, target.stat().st_size))
            return members
        except (tarfile.TarError, EOFError, OSError) as exc:
            raise UnsupportedOperationError(_("Invalid TAR archive.")) from exc

    def _extract_7z(self, archive_rel: str, staging: Path) -> list[tuple[str, int]]:
        try:
            with py7zr.SevenZipFile(self._local_path(archive_rel), mode="r") as archive:
                infos = archive.list()
                entries = [
                    (
                        self._validate_archive_member_name(info.filename, info.is_symlink),
                        info.uncompressed,
                        None,
                    )
                    for info in infos
                    if not info.is_directory
                ]
                directories = [
                    self._validate_archive_member_name(info.filename, info.is_symlink)
                    for info in infos if info.is_directory
                ]
                self._validate_archive_members(entries, directories, staging)
                archive.extract(path=staging)
            members = []
            for member, _, _ in entries:
                target = self._archive_staging_path(staging, member)
                if not target.is_file() or target.is_symlink():
                    raise InvalidPathError(_("Archive contains an invalid entry."))
                members.append((member, target.stat().st_size))
            return members
        except (
            py7zr.Bad7zFile,
            py7zr.PasswordRequired,
            py7zr.exceptions.ArchiveError,
            py7zr.exceptions.AbsolutePathError,
        ) as exc:
            raise UnsupportedOperationError(_("Invalid or password-protected 7Z archive.")) from exc

    def _extract_gzip(self, archive_rel: str, staging: Path) -> list[tuple[str, int]]:
        output_name = self.validate_entry_name(posixpath.basename(archive_rel)[:-3])
        target = self._archive_staging_path(staging, output_name)
        try:
            with gzip.open(self._local_path(archive_rel), "rb") as source, target.open("wb") as dst:
                self._copy_extracted_stream(source, dst)
            return [(output_name, target.stat().st_size)]
        except (gzip.BadGzipFile, EOFError, OSError) as exc:
            raise UnsupportedOperationError(_("Invalid GZ archive.")) from exc

    def _copy_extracted_stream(self, source, destination) -> int:
        written = 0
        while chunk := source.read(1024 * 1024):
            written += len(chunk)
            if written > self.config.zip_max_size:
                raise FileTooLargeError(
                    _("Archive exceeds maximum total size (%(limit)s bytes).")
                    % {"limit": self.config.zip_max_size}
                )
            destination.write(chunk)
        return written

    def _archive_staging_path(self, staging: Path, member: str) -> Path:
        target = staging.joinpath(*member.split("/"))
        if not target.resolve().is_relative_to(staging.resolve()):
            raise InvalidPathError(_("Archive contains an invalid path."))
        return target

    def _validate_archive_members(
        self, members: list[tuple[str, int, object]], directories: list[str], staging: Path
    ) -> None:
        if not members and not directories:
            raise UnsupportedOperationError(_("Archive contains no files."))
        paths = [member for member, _, _ in members]
        if len(paths) != len(set(paths)):
            raise InvalidPathError(_("Archive contains duplicate entries."))
        file_paths = set(paths)
        for member in file_paths | set(directories):
            self._archive_staging_path(staging, member)
            if member in file_paths and member in directories:
                raise InvalidPathError(_("Archive contains conflicting file paths."))
            parent = posixpath.dirname(member)
            while parent:
                if parent in file_paths:
                    raise InvalidPathError(_("Archive contains conflicting file paths."))
                parent = posixpath.dirname(parent)
        if len(paths) + len(directories) > self.config.zip_max_files:
            raise FileTooLargeError(
                _("Archive exceeds maximum file limit (%(limit)s).")
                % {"limit": self.config.zip_max_files}
            )
        if sum(size for _, size, _ in members) > self.config.zip_max_size:
            raise FileTooLargeError(
                _("Archive exceeds maximum total size (%(limit)s bytes).")
                % {"limit": self.config.zip_max_size}
            )

    def _commit_extracted_files(
        self,
        archive_rel: str,
        staging: Path,
        members: list[tuple[str, int]],
        overwrite: bool,
    ) -> list[dict]:
        destination_rel = posixpath.dirname(archive_rel)
        directories = [p.relative_to(staging).as_posix() for p in staging.rglob("*") if p.is_dir()]
        if sum(size for _, size in members) > self.config.zip_max_size:
            raise FileTooLargeError(
                _("Archive exceeds maximum total size (%(limit)s bytes).")
                % {"limit": self.config.zip_max_size}
            )
        for member, _size in members:
            target_rel = posixpath.join(destination_rel, member) if destination_rel else member
            if self._entry_exists(target_rel) and (
                not overwrite or self._is_dir(target_rel)
            ):
                raise EntryConflictError(_("'%(path)s' already exists.") % {"path": member})
            partial = destination_rel
            for part in member.split("/")[:-1]:
                partial = posixpath.join(partial, part) if partial else part
                if self._entry_exists(partial) and not self._is_dir(partial):
                    raise EntryConflictError(
                        _("'%(path)s' is not a directory.") % {"path": partial}
                    )

        for directory in directories:
            target_rel = posixpath.join(destination_rel, directory) if destination_rel else directory
            if self._entry_exists(target_rel) and not self._is_dir(target_rel):
                raise EntryConflictError(_("'%(path)s' is not a directory.") % {"path": directory})
        backup_dir = None
        created_dirs: list[Path] = []
        changes: list[tuple[Path, Path | None, bool]] = []
        try:
            for directory in sorted(directories, key=lambda p: p.count("/")):
                target_rel = posixpath.join(destination_rel, directory) if destination_rel else directory
                target = self._ensure_local_containment(target_rel)
                if not target.is_dir():
                    target.mkdir()
                    created_dirs.append(target)

            for member, _size in members:
                source = staging / Path(*member.split("/"))
                target_rel = posixpath.join(destination_rel, member) if destination_rel else member
                target = self._ensure_local_containment(target_rel)
                backup = None
                if overwrite and target.exists():
                    os.chmod(source, stat.S_IMODE(target.stat().st_mode))
                    if backup_dir is None:
                        backup_dir = Path(tempfile.mkdtemp(prefix=".fb-extract-backup-", dir=staging.parent))
                    backup = backup_dir / str(len(changes))
                    os.replace(target, backup)
                changes.append((target, backup, False))
                os.link(source, target)
                changes[-1] = (target, backup, True)
        except (OSError, FileManagerError) as exc:
            rollback_error = None
            for target, backup, installed in reversed(changes):
                try:
                    if installed:
                        target.unlink()
                    if backup:
                        if target.exists():
                            raise FileExistsError(target)
                        os.replace(backup, target)
                except OSError as error:
                    rollback_error = error
            for directory in reversed(created_dirs):
                try:
                    directory.rmdir()
                except OSError as error:
                    rollback_error = error
            if rollback_error:
                raise OSError(
                    f"Failed to restore extraction; backup remains at {backup_dir}"
                ) from rollback_error
            if backup_dir:
                shutil.rmtree(backup_dir)
            if isinstance(exc, FileExistsError):
                raise EntryConflictError(
                    _("'%(name)s' already exists.") % {"name": target.name}
                ) from exc
            raise
        if backup_dir:
            shutil.rmtree(backup_dir)

        return [
            self._build_entry_summary(
                posixpath.join(destination_rel, member) if destination_rel else member,
                is_dir=False,
            )
            for member, _size in members
        ]

    def _validate_archive_member_name(self, name: str, is_link: bool) -> str:
        if is_link:
            raise InvalidPathError(_("Archive contains a symbolic link."))
        if not name or name.startswith("/") or "\\" in name:
            raise InvalidPathError(_("Archive contains an invalid path."))
        raw_parts = name.rstrip("/").split("/")
        if not raw_parts or any(part in {"", ".", ".."} for part in raw_parts):
            raise InvalidPathError(_("Archive contains path traversal segments."))
        parts = [self.validate_entry_name(part) for part in raw_parts]
        if any(ntpath.splitdrive(part)[0] for part in parts):
            raise InvalidPathError(_("Archive contains an invalid path."))
        return posixpath.join(*parts)

    def rename(self, rel_path: str, new_name: str) -> dict:
        """Rename a file or directory within its parent directory."""
        self._require_writable()
        src_norm = self.normalize_rel_path(rel_path)
        if not src_norm:
            raise InvalidPathError(_("Cannot rename the root directory."))
        if not self._entry_exists(src_norm):
            raise EntryNotFoundError(
                _("'%(path)s' does not exist.") % {"path": src_norm}
            )

        clean_name = self.validate_entry_name(new_name)
        parent = posixpath.dirname(src_norm)
        dst_norm = posixpath.join(parent, clean_name) if parent else clean_name
        if dst_norm == src_norm:
            return self._build_entry_summary(src_norm, is_dir=self._is_dir(src_norm))
        if self._entry_exists(dst_norm):
            raise EntryConflictError(
                _("'%(name)s' already exists.") % {"name": clean_name}
            )

        is_dir = self._is_dir(src_norm)
        self._move_single(src_norm, dst_norm, is_dir=is_dir)
        return self._build_entry_summary(dst_norm, is_dir=is_dir)

    def transfer(
        self,
        sources: Iterable[str],
        destination: str,
        mode: str = "move",
        conflict: str = "fail",
    ) -> list[dict]:
        """Move or copy one or more entries into destination directory."""
        self._require_writable()
        if mode not in {"move", "copy"}:
            raise UnsupportedOperationError(_("Transfer mode must be 'move' or 'copy'."))
        if conflict not in {"fail", "overwrite", "rename"}:
            raise UnsupportedOperationError(
                _("Conflict strategy must be 'fail', 'overwrite', or 'rename'.")
            )

        dst_dir = self.normalize_rel_path(destination)
        if not self._is_dir(dst_dir):
            raise EntryNotFoundError(
                _("Destination directory '%(path)s' does not exist.") % {"path": dst_dir}
            )

        source_list = [self.normalize_rel_path(s) for s in sources]
        if not source_list:
            raise UnsupportedOperationError(_("No source paths provided."))
        sorted_sources = sorted(source_list, key=lambda path: path.split("/"))
        if any(
            current == previous or current.startswith(f"{previous}/")
            for previous, current in zip(sorted_sources, sorted_sources[1:])
        ):
            raise InvalidPathError(_("Source paths must not overlap."))

        plans: list[tuple[str, str, bool, bool]] = []
        reserved: set[str] = set()
        for src in source_list:
            if not src:
                raise InvalidPathError(_("Cannot move or copy the root directory."))
            if not self._entry_exists(src):
                raise EntryNotFoundError(_("'%(path)s' does not exist.") % {"path": src})

            is_dir = self._is_dir(src)
            if is_dir and (dst_dir == src or dst_dir.startswith(f"{src}/")):
                if mode == "move":
                    raise InvalidPathError(
                        _("Cannot move '%(path)s' inside itself.") % {"path": src}
                    )
                raise InvalidPathError(
                    _("Cannot copy '%(path)s' inside itself.") % {"path": src}
                )

            name = posixpath.basename(src)
            target = posixpath.join(dst_dir, name) if dst_dir else name
            if target == src:
                if mode == "move":
                    plans.append((src, src, is_dir, False))
                    continue
                target = self._unique_rel_path(dst_dir, name, reserved)

            exists = self._entry_exists(target)
            if target in reserved:
                if conflict == "rename":
                    target = self._unique_rel_path(dst_dir, name, reserved)
                    exists = False
                else:
                    raise EntryConflictError(
                        _("'%(name)s' already exists in destination.") % {"name": name}
                    )
            elif exists:
                if conflict == "fail":
                    raise EntryConflictError(
                        _("'%(name)s' already exists in destination.") % {"name": name}
                    )
                if conflict == "rename":
                    target = self._unique_rel_path(dst_dir, name, reserved)
                    exists = False
                elif conflict == "overwrite":
                    if self._is_dir(target) != is_dir:
                        raise EntryConflictError(
                            _("Type mismatch at destination for '%(name)s'.") % {"name": name}
                        )
                    if src.startswith(f"{target}/"):
                        raise InvalidPathError(_("Cannot overwrite a parent of the source."))
                    if not self.is_local_fs:
                        raise UnsupportedOperationError(
                            _("Overwriting existing entries requires filesystem storage.")
                        )
            reserved.add(target)
            plans.append((src, target, is_dir, exists))

        for src, target, _is_dir, _overwrite in plans:
            if target != src and any(
                other != src and (other == target or other.startswith(f"{target}/"))
                for other in source_list
            ):
                raise InvalidPathError(_("Transfer targets must not overlap other sources."))

        active_plans = [plan for plan in plans if plan[0] != plan[1]]
        if len(active_plans) > 1:
            if not self.is_local_fs:
                raise UnsupportedOperationError(
                    _("Multiple transfers require filesystem storage.")
                )
            self._transfer_local_batch(active_plans, dst_dir, mode)
            return [
                self._build_entry_summary(target, is_dir=is_dir)
                for _src, target, is_dir, _overwrite in plans
            ]

        results: list[dict] = []
        for src, target, is_dir, overwrite in plans:
            if src == target:
                results.append(self._build_entry_summary(src, is_dir=is_dir))
                continue
            if overwrite:
                self._overwrite_transfer(src, target, is_dir, mode)
            elif mode == "move":
                self._move_single(src, target, is_dir=is_dir)
            else:
                self._copy_single(src, target, is_dir=is_dir)
            results.append(self._build_entry_summary(target, is_dir=is_dir))

        return results

    def delete(self, paths: Iterable[str]) -> list[str]:
        """Delete one or more files or directories recursively."""
        self._require_writable()
        norm_paths = [self.normalize_rel_path(p) for p in paths]
        if not norm_paths:
            raise UnsupportedOperationError(_("No paths provided for deletion."))

        for p in norm_paths:
            if not p:
                raise InvalidPathError(_("Cannot delete the root directory."))
            if not self._entry_exists(p):
                raise EntryNotFoundError(_("'%(path)s' does not exist.") % {"path": p})

        deleted: list[str] = []
        for p in norm_paths:
            if self._entry_exists(p):
                self._delete_single(p)
            deleted.append(p)
        return deleted

    # ------------------------------------------------------------------
    # Text editor operations
    # ------------------------------------------------------------------
    def read_text(self, rel_path: str) -> dict:
        """Read UTF-8 text content of an editable file."""
        norm_path = self.normalize_rel_path(rel_path)
        if not norm_path or not self._is_file(norm_path):
            raise EntryNotFoundError(_("File '%(path)s' does not exist.") % {"path": rel_path})

        name = posixpath.basename(norm_path)
        if not self._is_editable_name(name) and not (
            mimetypes.guess_type(name)[0] or ""
        ).startswith("text/"):
            raise UnsupportedOperationError(
                _("'%(name)s' is not an editable text file.") % {"name": name}
            )

        size = self.storage.size(norm_path)
        if size > self.config.max_edit_size:
            raise FileTooLargeError(
                _("'%(name)s' exceeds maximum editable size (%(limit)s bytes).")
                % {"name": name, "limit": self.config.max_edit_size}
            )

        with self.storage.open(norm_path, "rb") as fh:
            raw = fh.read()
        if b"\x00" in raw:
            raise UnsupportedOperationError(
                _("'%(name)s' appears to be a binary file.") % {"name": name}
            )
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnsupportedOperationError(
                _("'%(name)s' is not valid UTF-8 text.") % {"name": name}
            ) from exc

        entry = self._build_entry_summary(norm_path, is_dir=False)
        entry["content"] = text
        return entry

    def write_text(self, rel_path: str, content: str) -> dict:
        """Overwrite an existing editable text file with UTF-8 content."""
        self._require_writable()
        norm_path = self.normalize_rel_path(rel_path)
        if not norm_path or not self._is_file(norm_path):
            raise EntryNotFoundError(_("File '%(path)s' does not exist.") % {"path": rel_path})

        name = posixpath.basename(norm_path)
        if not self._is_editable_name(name):
            raise UnsupportedOperationError(
                _("'%(name)s' is not an editable text file.") % {"name": name}
            )

        encoded = (content if content is not None else "").encode("utf-8")
        if len(encoded) > self.config.max_edit_size:
            raise FileTooLargeError(
                _("Content exceeds maximum editable size (%(limit)s bytes).")
                % {"limit": self.config.max_edit_size}
            )

        self._save_exact_bytes(norm_path, encoded, overwrite=True)
        return self._build_entry_summary(norm_path, is_dir=False)

    # ------------------------------------------------------------------
    # Download & ZIP streaming
    # ------------------------------------------------------------------
    def open_for_download(self, rel_path: str) -> DownloadHandle:
        """Open a single file stream for download or safe inline preview."""
        norm_path = self.normalize_rel_path(rel_path)
        if not norm_path or not self._is_file(norm_path):
            raise EntryNotFoundError(_("File '%(path)s' does not exist.") % {"path": rel_path})

        name = posixpath.basename(norm_path)
        mime_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        size = self.storage.size(norm_path)
        stream = self.storage.open(norm_path, "rb")
        allow_inline = mime_type in SAFE_INLINE_MIME_TYPES
        return DownloadHandle(
            stream=stream,
            filename=name,
            mime_type=mime_type,
            size=size,
            allow_inline=allow_inline,
        )

    def build_zip_stream(self, paths: Iterable[str]) -> tuple[tempfile.SpooledTemporaryFile, str]:
        """Package selected files and folders into a spooled ZIP stream."""
        norm_paths = [self.normalize_rel_path(p) for p in paths]
        if not norm_paths:
            raise UnsupportedOperationError(_("Select at least one file or folder to zip."))

        collected: list[tuple[str | None, str]] = []
        file_count = 0
        total_size = 0

        def add_file(file_rel: str, arcname: str) -> None:
            nonlocal total_size, file_count
            if file_count >= self.config.zip_max_files:
                raise FileTooLargeError(
                    _("Archive exceeds maximum file limit (%(limit)s).")
                    % {"limit": self.config.zip_max_files}
                )
            file_size = self.storage.size(file_rel)
            total_size += file_size
            if total_size > self.config.zip_max_size:
                raise FileTooLargeError(
                    _("Archive exceeds maximum total size (%(limit)s bytes).")
                    % {"limit": self.config.zip_max_size}
                )
            collected.append((file_rel, arcname))
            file_count += 1

        def walk_dir(dir_rel: str, arc_prefix: str) -> None:
            dirs, files = self._list_raw_children(dir_rel)
            if not dirs and not files:
                collected.append((None, arc_prefix.rstrip("/") + "/"))
            for fname in files:
                f_rel = posixpath.join(dir_rel, fname) if dir_rel else fname
                f_arc = posixpath.join(arc_prefix, fname) if arc_prefix else fname
                add_file(f_rel, f_arc)
            for dname in dirs:
                d_rel = posixpath.join(dir_rel, dname) if dir_rel else dname
                d_arc = posixpath.join(arc_prefix, dname) if arc_prefix else dname
                walk_dir(d_rel, d_arc)

        for p in norm_paths:
            if not p:
                walk_dir("", self.config.root_label)
                continue
            if not self._entry_exists(p):
                raise EntryNotFoundError(_("'%(path)s' does not exist.") % {"path": p})
            base_name = posixpath.basename(p)
            if self._is_dir(p):
                walk_dir(p, base_name)
            else:
                add_file(p, base_name)

        spooled = tempfile.SpooledTemporaryFile(max_size=10 * 1024 * 1024)
        with zipfile.ZipFile(spooled, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for file_rel, arcname in collected:
                if file_rel is None:
                    zf.writestr(arcname, b"")
                else:
                    with self.storage.open(file_rel, "rb") as fh, zf.open(arcname, "w") as dst:
                        shutil.copyfileobj(fh, dst)
        spooled.seek(0)

        if len(norm_paths) == 1 and norm_paths[0]:
            zip_name = f"{posixpath.basename(norm_paths[0])}.zip"
        else:
            zip_name = "files.zip"
        return spooled, zip_name

    # ------------------------------------------------------------------
    # Internal low-level storage primitives
    # ------------------------------------------------------------------
    def _build_entry_summary(self, rel_path: str, is_dir: bool) -> dict:
        entry = self._build_entry_dict(rel_path, is_dir=is_dir)
        entry.pop("_modified_ts", None)
        return entry

    def _validate_upload_extension(self, filename: str) -> None:
        ext = posixpath.splitext(filename)[1].lower()
        if self.config.allowed_extensions is not None and ext not in self.config.allowed_extensions:
            raise UnsupportedOperationError(
                _("File extension '%(ext)s' is not allowed.") % {"ext": ext or _("(none)")}
            )
        if ext and ext in self.config.blocked_extensions:
            raise UnsupportedOperationError(
                _("File extension '%(ext)s' is blocked.") % {"ext": ext}
            )

    def _unique_rel_path(self, parent_rel: str, name: str, reserved: set[str] | None = None) -> str:
        stem, ext = posixpath.splitext(name)
        counter = 1
        while True:
            candidate_name = f"{stem} ({counter}){ext}"
            candidate_rel = posixpath.join(parent_rel, candidate_name) if parent_rel else candidate_name
            if (not reserved or candidate_rel not in reserved) and not self._entry_exists(candidate_rel):
                return candidate_rel
            counter += 1

    def _save_exact_bytes(self, rel_path: str, data: bytes, overwrite: bool) -> None:
        if self.is_local_fs:
            target = self._ensure_local_containment(rel_path)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
                try:
                    tmp.write(data)
                    tmp.close()
                    self._replace_local_file(tmp.name, target, overwrite)
                finally:
                    tmp.close()
                    Path(tmp.name).unlink(missing_ok=True)
            return
        if overwrite and self.storage.exists(rel_path):
            raise UnsupportedOperationError(
                _("Overwriting existing entries requires filesystem storage.")
            )
        self.storage.save(rel_path, ContentFile(data))

    def _save_uploaded_file(self, rel_path: str, uploaded, overwrite: bool) -> None:
        if self.is_local_fs:
            target = self._ensure_local_containment(rel_path)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
                try:
                    for chunk in uploaded.chunks():
                        tmp.write(chunk)
                    tmp.close()
                    self._replace_local_file(tmp.name, target, overwrite)
                finally:
                    tmp.close()
                    Path(tmp.name).unlink(missing_ok=True)
            return
        if overwrite and self.storage.exists(rel_path):
            raise UnsupportedOperationError(
                _("Overwriting existing entries requires filesystem storage.")
            )
        self.storage.save(rel_path, uploaded)

    def _replace_local_file(self, source: str, target: Path, overwrite: bool) -> None:
        permissions = (
            stat.S_IMODE(target.stat().st_mode)
            if target.exists()
            else settings.FILE_UPLOAD_PERMISSIONS
        )
        if permissions is not None:
            os.chmod(source, permissions)
        if overwrite:
            os.replace(source, target)
        else:
            os.link(source, target)

    def _transfer_local_batch(
        self, plans: list[tuple[str, str, bool, bool]], destination: str, mode: str
    ) -> None:
        destination_path = self._ensure_local_containment(destination)
        staging = Path(tempfile.mkdtemp(prefix=".fb-transfer-", dir=destination_path))
        sources: list[tuple[Path, Path, bool]] = []
        changes: list[tuple[Path, Path | None, bool]] = []
        completed = False
        try:
            (staging / "new").mkdir()
            (staging / "old").mkdir()
            if mode == "move":
                for src, _target, _is_dir, _overwrite in plans:
                    source = self._ensure_local_containment(src)
                    backup_dir = Path(tempfile.mkdtemp(prefix=".fb-transfer-source-", dir=source.parent))
                    sources.append((source, backup_dir, False))
                    os.replace(source, backup_dir / "original")
                    sources[-1] = (source, backup_dir, True)

            for index, (src, _target, is_dir, _overwrite) in enumerate(plans):
                source = sources[index][1] / "original" if mode == "move" else self._ensure_local_containment(src)
                replacement = staging / "new" / str(index)
                if mode == "move" and source.is_symlink():
                    os.symlink(os.readlink(source), replacement, target_is_directory=is_dir)
                else:
                    source_rel = source.relative_to(Path(self.storage.location)).as_posix()
                    replacement_rel = replacement.relative_to(Path(self.storage.location)).as_posix()
                    self._copy_single(source_rel, replacement_rel, is_dir=is_dir)

            for index, (_src, target_rel, is_dir, overwrite) in enumerate(plans):
                target = self._ensure_local_containment(target_rel)
                replacement = staging / "new" / str(index)
                backup = staging / "old" / str(index) if overwrite else None
                if backup is not None:
                    os.replace(target, backup)
                changes.append((target, backup, False))
                if replacement.is_symlink():
                    os.symlink(os.readlink(replacement), target, target_is_directory=is_dir)
                    changes[-1] = (target, backup, True)
                    self._ensure_local_containment(target_rel)
                elif is_dir:
                    if os.path.lexists(target):
                        raise FileExistsError(target)
                    os.rename(replacement, target)
                    changes[-1] = (target, backup, True)
                else:
                    os.link(replacement, target)
                    changes[-1] = (target, backup, True)
            for _src, target, is_dir, _overwrite in plans:
                self._build_entry_summary(target, is_dir=is_dir)
            completed = True
        except FileExistsError as exc:
            raise EntryConflictError(_("An entry already exists in destination.")) from exc
        except OSError as exc:
            logger.exception("Multiple file transfer failed")
            raise TransferError(_("Transfer failed; changes were rolled back.")) from exc
        finally:
            if not completed:
                rollback_error = None
                for target, backup, installed in reversed(changes):
                    try:
                        if installed:
                            if target.is_dir() and not target.is_symlink():
                                shutil.rmtree(target)
                            else:
                                target.unlink()
                        if backup is not None:
                            if os.path.lexists(target):
                                raise FileExistsError(target)
                            os.replace(backup, target)
                    except OSError as error:
                        rollback_error = error
                for source, backup_dir, moved in reversed(sources):
                    try:
                        if moved:
                            if os.path.lexists(source):
                                raise FileExistsError(source)
                            os.replace(backup_dir / "original", source)
                    except OSError as error:
                        rollback_error = error
                if rollback_error:
                    backups = [str(staging)] + [str(directory) for _, directory, _ in sources]
                    logger.error(
                        "Failed to restore transfer; backups remain at %s",
                        ", ".join(backups),
                        exc_info=(type(rollback_error), rollback_error, rollback_error.__traceback__),
                    )
                    raise TransferError(
                        _("Transfer could not be fully restored. Contact an administrator.")
                    ) from rollback_error
                try:
                    for _source, backup_dir, _moved in sources:
                        shutil.rmtree(backup_dir)
                    shutil.rmtree(staging)
                except OSError as cleanup_error:
                    backups = [str(staging)] + [str(directory) for _, directory, _ in sources]
                    logger.exception(
                        "Transfer rolled back but temporary files may remain at %s", ", ".join(backups)
                    )
                    raise TransferError(
                        _("Transfer was rolled back, but temporary files could not be removed. Contact an administrator.")
                    ) from cleanup_error

        try:
            for _source, backup_dir, _moved in sources:
                shutil.rmtree(backup_dir)
            shutil.rmtree(staging)
        except OSError as exc:
            backups = [str(staging)] + [str(directory) for _, directory, _ in sources]
            logger.exception(
                "Transfer completed but backups may remain at %s", ", ".join(backups)
            )
            raise TransferError(
                _("Transfer completed, but temporary files could not be removed. Contact an administrator."),
                completed=True,
            ) from exc

    def _overwrite_transfer(self, src: str, target: str, is_dir: bool, mode: str) -> None:
        assert self._root_real is not None
        target_path = self._ensure_local_containment(target)
        staging = Path(tempfile.mkdtemp(prefix=".fb-transfer-", dir=target_path.parent))
        replacement = staging / "replacement"
        backup = staging / "backup"
        cleanup = True
        try:
            staging_rel = replacement.relative_to(self._root_real).as_posix()
            self._copy_single(src, staging_rel, is_dir=is_dir)
            os.replace(target_path, backup)
            try:
                os.replace(replacement, target_path)
            except OSError:
                try:
                    os.replace(backup, target_path)
                except OSError as exc:
                    cleanup = False
                    raise OSError(f"Failed to restore destination; backup remains at {backup}") from exc
                raise
            if mode == "move":
                try:
                    self._delete_single(src)
                except OSError as exc:
                    cleanup = False
                    raise OSError(
                        f"Failed to remove source; destination backup remains at {backup}"
                    ) from exc
        finally:
            if cleanup:
                shutil.rmtree(staging)

    def _delete_single(self, rel_path: str) -> None:
        if self.is_local_fs:
            target = self._ensure_local_containment(rel_path)
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            else:
                target.unlink()
            return

        if self._is_dir(rel_path):
            dirs, files = self._list_raw_children(rel_path)
            for f in files:
                self.storage.delete(posixpath.join(rel_path, f))
            for d in dirs:
                self._delete_single(posixpath.join(rel_path, d))
        elif self.storage.exists(rel_path):
            self.storage.delete(rel_path)

    def _move_single(self, src_rel: str, dst_rel: str, is_dir: bool) -> None:
        if self.is_local_fs:
            src_abs = self._ensure_local_containment(src_rel)
            dst_abs = self._ensure_local_containment(dst_rel)
            shutil.move(str(src_abs), str(dst_abs))
            return
        self._copy_single(src_rel, dst_rel, is_dir=is_dir)
        self._delete_single(src_rel)

    def _copy_single(self, src_rel: str, dst_rel: str, is_dir: bool) -> None:
        if self.is_local_fs:
            src_abs = self._ensure_local_containment(src_rel)
            dst_abs = self._ensure_local_containment(dst_rel)
            if is_dir:
                shutil.copytree(src_abs, dst_abs, symlinks=True)
            else:
                shutil.copy2(src_abs, dst_abs)
            return

        if is_dir:
            dirs, files = self._list_raw_children(src_rel)
            for f in files:
                self._copy_single(
                    posixpath.join(src_rel, f),
                    posixpath.join(dst_rel, f),
                    is_dir=False,
                )
            for d in dirs:
                self._copy_single(
                    posixpath.join(src_rel, d),
                    posixpath.join(dst_rel, d),
                    is_dir=True,
                )
            return

        with self.storage.open(src_rel, "rb") as fh:
            self.storage.save(dst_rel, ContentFile(fh.read()))
