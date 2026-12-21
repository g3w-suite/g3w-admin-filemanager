"""Dynamic configuration helpers for filemanager."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from django.conf import settings
from django.core.files.storage import FileSystemStorage, Storage
from django.utils.module_loading import import_string


DEFAULT_EDITABLE_EXTENSIONS = (
    ".txt",
    ".md",
    ".markdown",
    ".py",
    ".js",
    ".mjs",
    ".ts",
    ".css",
    ".scss",
    ".html",
    ".htm",
    ".json",
    ".geojson",
    ".yml",
    ".yaml",
    ".xml",
    ".csv",
    ".tsv",
    ".ini",
    ".cfg",
    ".conf",
    ".toml",
    ".sql",
    ".sh",
    ".bash",
    ".env",
    ".log",
    ".qgs",
    ".qml",
)

DEFAULT_HIDDEN_PATTERNS = (".*", "__pycache__")

DEFAULTS = {
    "ROOT": None,
    "STORAGE": None,
    "PERMISSION_CHECK": "filemanager.permissions.is_staff_user",
    "READ_ONLY": False,
    "MAX_UPLOAD_SIZE": 50 * 1024 * 1024,  # 50 MB
    "MAX_EDIT_SIZE": 2 * 1024 * 1024,  # 2 MB
    "ALLOWED_EXTENSIONS": None,
    "BLOCKED_EXTENSIONS": (),
    "EDITABLE_EXTENSIONS": DEFAULT_EDITABLE_EXTENSIONS,
    "HIDDEN_PATTERNS": DEFAULT_HIDDEN_PATTERNS,
    "ZIP_MAX_FILES": 500,
    "ZIP_MAX_SIZE": 200 * 1024 * 1024,  # 200 MB
    "BASE_TEMPLATE": None,
    "ROOT_LABEL": "Root",
}


def get_setting(name: str) -> Any:
    """Return a FILEMANAGER_<name> setting with fallback to DEFAULTS."""
    attr = "FILEMANAGER_ROOT_PATH" if name == "ROOT" else f"FILEMANAGER_{name}"
    if hasattr(settings, attr):
        return getattr(settings, attr)
    return DEFAULTS[name]


def get_permission_callable() -> Callable:
    """Resolve FILEMANAGER_PERMISSION_CHECK to a callable."""
    check = get_setting("PERMISSION_CHECK")
    if callable(check):
        return check
    if isinstance(check, str):
        return import_string(check)
    raise ValueError("FILEMANAGER_PERMISSION_CHECK must be a callable or dotted import path.")


def get_base_template() -> str:
    """Return the template to extend, auto-detecting G3W-ADMIN when present."""
    configured = get_setting("BASE_TEMPLATE")
    if configured:
        return configured
    if "core" in getattr(settings, "INSTALLED_APPS", ()):
        return "base.html"
    return "filemanager/base.html"


def resolve_storage(root_dir: str | Path | None = None, storage: Storage | None = None) -> Storage:
    """Return the configured Storage backend or a FileSystemStorage rooted at ROOT."""
    if storage is not None:
        return storage

    configured_storage = get_setting("STORAGE")
    if configured_storage is not None:
        if isinstance(configured_storage, str):
            return import_string(configured_storage)()
        return configured_storage

    target_root = root_dir or get_setting("ROOT") or getattr(settings, "MEDIA_ROOT", None)
    if not target_root:
        raise ValueError(
            "Configure FILEMANAGER_ROOT_PATH or MEDIA_ROOT before using filemanager."
        )
    root_path = Path(target_root).resolve()
    root_path.mkdir(parents=True, exist_ok=True)
    return FileSystemStorage(location=str(root_path))


@dataclass(frozen=True)
class FileManagerConfigData:
    """Immutable snapshot of effective file manager settings."""

    read_only: bool
    max_upload_size: int
    max_edit_size: int
    allowed_extensions: tuple[str, ...] | None
    blocked_extensions: tuple[str, ...]
    editable_extensions: tuple[str, ...]
    hidden_patterns: tuple[str, ...]
    zip_max_files: int
    zip_max_size: int
    root_label: str

    @classmethod
    def from_settings(cls) -> "FileManagerConfigData":
        """Build configuration snapshot from current Django settings."""
        allowed = get_setting("ALLOWED_EXTENSIONS")
        return cls(
            read_only=bool(get_setting("READ_ONLY")),
            max_upload_size=int(get_setting("MAX_UPLOAD_SIZE")),
            max_edit_size=int(get_setting("MAX_EDIT_SIZE")),
            allowed_extensions=(
                tuple(ext.lower() for ext in allowed) if allowed is not None else None
            ),
            blocked_extensions=tuple(
                ext.lower() for ext in (get_setting("BLOCKED_EXTENSIONS") or ())
            ),
            editable_extensions=tuple(
                ext.lower() for ext in (get_setting("EDITABLE_EXTENSIONS") or ())
            ),
            hidden_patterns=tuple(get_setting("HIDDEN_PATTERNS") or ()),
            zip_max_files=int(get_setting("ZIP_MAX_FILES")),
            zip_max_size=int(get_setting("ZIP_MAX_SIZE")),
            root_label=str(get_setting("ROOT_LABEL") or "Root"),
        )
