"""Views and JSON API endpoints for filemanager."""

from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, PermissionDenied
from django.http import FileResponse, HttpRequest, JsonResponse
from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import TemplateView

from .conf import FileManagerConfigData, get_base_template, get_setting
from .exceptions import FileManagerError, TransferError, UnsupportedOperationError
from .permissions import FileManagerPermissionMixin, is_g3w_editor, is_g3w_mode
from .service import FileManagerService


def build_client_i18n() -> dict[str, str]:
    """Return translated UI strings consumed by the frontend JavaScript controller."""
    return {
        "requestError": _("Request failed."),
        "operationFailed": _("Operation failed."),
        "refreshed": _("View refreshed."),
        "colName": _("Name"),
        "colSize": _("Size"),
        "colModified": _("Modified"),
        "colActions": _("Actions"),
        "emptySearch": _("No items match your search."),
        "emptyFolder": _("Empty folder. Drag and drop files here or create a new folder."),
        "folderLabel": _("Folder"),
        "actionsTitle": _("Actions"),
        "statusFolders": _("{count} folders"),
        "statusFiles": _("{count} files"),
        "statusSelected": _("{count} selected"),
        "ctxOpenEdit": _("Open / Edit"),
        "ctxOpenPreview": _("Open / Preview"),
        "ctxDownload": _("Download"),
        "ctxDownloadZip": _("Download as ZIP"),
        "ctxRename": _("Rename"),
        "ctxMoveTo": _("Move to..."),
        "ctxCopyTo": _("Copy to..."),
        "ctxDelete": _("Delete"),
        "ctxRefresh": _("Refresh view"),
        "ctxNewFolder": _("New folder"),
        "ctxNewFile": _("New text file"),
        "ctxUpload": _("Upload files..."),
        "uploadingFiles": _("Uploading {count} file(s)..."),
        "uploadedSummary": _("Uploaded {uploaded} file(s)."),
        "uploadedSkippedSummary": _("Uploaded {uploaded} file(s) ({skipped} skipped)."),
        "uploadError": _("Upload failed."),
        "invalidServerResponse": _("Invalid server response."),
        "networkUploadError": _("Network error during upload."),
        "zipError": _("Failed to build ZIP archive."),
        "download": _("Download"),
        "downloadPdf": _("Download PDF"),
        "unsavedConfirm": _("You have unsaved changes. Close anyway?"),
        "unsavedBadge": _("● Unsaved"),
        "fileSaved": _("File saved."),
        "saveShortcut": _("Save (Ctrl+S)"),
        "newFolderTitle": _("New folder"),
        "newFolderLabel": _("Folder name"),
        "create": _("Create"),
        "folderCreated": _("Folder created."),
        "newFileTitle": _("New text file"),
        "newFileLabel": _("File name (e.g. notes.txt, config.json)"),
        "createAndOpen": _("Create & open"),
        "fileCreated": _("File created."),
        "renameTitle": _("Rename"),
        "newNameLabel": _("New name"),
        "itemRenamed": _("Item renamed."),
        "cancel": _("Cancel"),
        "moveTitle": _("Move items"),
        "copyTitle": _("Copy items"),
        "selectDestination": _("Select destination folder for {count} item(s):"),
        "ifExistsDestination": _("If already exists in destination:"),
        "conflictFail": _("Stop"),
        "conflictRename": _("Auto-rename"),
        "conflictOverwrite": _("Overwrite"),
        "moveHere": _("Move here"),
        "copyHere": _("Copy here"),
        "itemsMoved": _("Items moved."),
        "itemsCopied": _("Items copied."),
        "confirmDeleteTitle": _("Confirm deletion"),
        "confirmDeletePrompt": _("Permanently delete {count} item(s)?"),
        "folderAndContents": _("folder and contents"),
        "andMoreItems": _("... and {count} more"),
        "deletePermanently": _("Delete permanently"),
        "deleteCompleted": _("Deletion completed."),
        "uploadModalTitle": _("Upload files"),
        "uploadTargetLabel": _("Destination:"),
        "uploadDropzoneTitle": _("Drag & drop files here or click to select"),
        "uploadDropzoneHint": _("Max file size: {size}"),
        "uploadIfExists": _("If a file already exists:"),
        "uploadOptRename": _("Rename"),
        "uploadOptOverwrite": _("Overwrite / Reload"),
        "uploadOptSkip": _("Skip"),
        "uploadStart": _("Start upload ({count})"),
        "uploadClear": _("Clear"),
        "uploadClose": _("Close"),
        "uploadStatusPending": _("Ready"),
        "uploadStatusUploading": _("Uploading..."),
        "uploadStatusUploaded": _("Uploaded"),
        "uploadStatusRenamed": _("Renamed"),
        "uploadStatusOverwritten": _("Overwritten"),
        "uploadStatusSkipped": _("Skipped"),
        "uploadStatusError": _("Error"),
        "uploadTooLarge": _("Exceeds max size"),
        "uploadInProgressConfirm": _("An upload is still in progress. Close anyway?"),
        "removeFromQueue": _("Remove"),
        "ctxExtractHere": _("Extract here"),
        "extractTitle": _("Extract archive"),
        "confirmExtract": _("Extract '{name}' in its current folder?"),
        "overwriteExisting": _("Overwrite existing files"),
        "extractCompleted": _("Archive extracted."),
    }


def build_client_config(request: HttpRequest, config: FileManagerConfigData | None = None) -> dict:
    """Build JSON-serializable configuration passed to the frontend UI."""
    cfg = config or FileManagerConfigData.from_settings()
    get_token(request)
    return {
        "endpoints": {
            "list": reverse("filemanager-api-list"),
            "tree": reverse("filemanager-api-tree"),
            "mkdir": reverse("filemanager-api-mkdir"),
            "upload": reverse("filemanager-api-upload"),
            "rename": reverse("filemanager-api-rename"),
            "transfer": reverse("filemanager-api-transfer"),
            "delete": reverse("filemanager-api-delete"),
            "content": reverse("filemanager-api-content"),
            "download": reverse("filemanager-api-download"),
            "zip": reverse("filemanager-api-zip"),
            "extract": reverse("filemanager-api-extract"),
        },
        "readOnly": cfg.read_only,
        "maxUploadSize": cfg.max_upload_size,
        "maxEditSize": cfg.max_edit_size,
        "editableExtensions": list(cfg.editable_extensions),
        "rootLabel": cfg.root_label,
        "csrfHeaderName": "X-CSRFToken",
        "csrfCookieName": getattr(settings, "CSRF_COOKIE_NAME", "csrftoken"),
        "i18n": build_client_i18n(),
    }


class BaseFileManagerMixin(FileManagerPermissionMixin):
    """Shared service factory and JSON helpers for filemanager views."""

    root_dir = None
    storage = None

    def get_service(self, request: HttpRequest) -> FileManagerService:
        """Instantiate FileManagerService; override in subclasses for per-user roots."""
        root_dir = self.root_dir
        if is_g3w_mode():
            root_dir = (
                root_dir
                or get_setting("ROOT")
                or getattr(settings, "DATASOURCE_PATH", None)
            )
            if is_g3w_editor(request.user):
                if self.storage is not None or get_setting("STORAGE") is not None:
                    raise ImproperlyConfigured(
                        "G3W editor isolation requires a filesystem root, not FILEMANAGER_STORAGE."
                    )
                if not root_dir:
                    raise ImproperlyConfigured("Configure FILEMANAGER_ROOT_PATH or DATASOURCE_PATH.")
                root = Path(root_dir).resolve()
                username = request.user.get_username()
                editor_root = root / username
                if not username or editor_root.parent != root or editor_root.resolve() != editor_root:
                    raise PermissionDenied("Invalid editor directory.")
                root_dir = editor_root
        return FileManagerService(root_dir=root_dir, storage=self.storage)

    def parse_json_body(self, request: HttpRequest) -> dict:
        """Parse request body as a JSON object."""
        if not request.body:
            return {}
        try:
            data = json.loads(request.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise UnsupportedOperationError(_("Invalid JSON request body.")) from exc
        if not isinstance(data, dict):
            raise UnsupportedOperationError(_("JSON body must be an object."))
        return data


class BaseFileManagerApiView(BaseFileManagerMixin, View):
    """Base view for JSON/stream API endpoints with uniform error mapping."""

    is_api_view = True

    def dispatch(self, request: HttpRequest, *args, **kwargs):
        try:
            response = super().dispatch(request, *args, **kwargs)
            response["Cache-Control"] = "no-store"
            return response
        except FileManagerError as exc:
            data = {"ok": False, "error": str(exc)}
            if isinstance(exc, TransferError) and exc.completed:
                data["completed"] = True
            response = JsonResponse(data, status=exc.status_code)
            response["Cache-Control"] = "no-store"
            return response


class FileManagerView(BaseFileManagerMixin, TemplateView):
    """Main graphical file manager page (standalone or embedded in G3W-ADMIN)."""

    template_name = "filemanager/browser.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        service = self.get_service(self.request)
        base_template = get_base_template()
        context.update(
            {
                "base_template": base_template,
                "is_g3w_admin": base_template == "base.html",
                "fb_config": build_client_config(self.request, config=service.config),
            }
        )
        return context


class ApiListView(BaseFileManagerApiView):
    """List files and folders within a relative path."""

    def get(self, request: HttpRequest) -> JsonResponse:
        service = self.get_service(request)
        data = service.list_dir(
            rel_path=request.GET.get("path", ""),
            sort_by=request.GET.get("sort", "name"),
            order=request.GET.get("order", "asc"),
            query=request.GET.get("q", ""),
        )
        return JsonResponse({"ok": True, **data})


class LegacyReadFolderView(BaseFileManagerApiView):
    """Provide the legacy readfolder IDs needed by G3W-ADMIN."""

    def get(self, request: HttpRequest) -> JsonResponse:
        if request.GET.get("mode") != "readfolder":
            raise UnsupportedOperationError(_("Unsupported operation."))
        data = self.get_service(request).list_dir(
            rel_path=request.GET.get("path", "").lstrip("/")
        )
        return JsonResponse({
            "data": [
                {"id": "/" + entry["path"] + ("/" if entry["is_dir"] else "")}
                for entry in data["entries"]
            ]
        })


class ApiTreeView(BaseFileManagerApiView):
    """Return nested folder tree for the sidebar."""

    def get(self, request: HttpRequest) -> JsonResponse:
        service = self.get_service(request)
        try:
            depth = int(request.GET.get("depth", "2"))
        except ValueError as exc:
            raise UnsupportedOperationError(_("Invalid depth parameter.")) from exc
        nodes = service.tree(rel_path=request.GET.get("path", ""), max_depth=depth)
        return JsonResponse({"ok": True, "nodes": nodes})


class ApiMkdirView(BaseFileManagerApiView):
    """Create a new folder."""

    def post(self, request: HttpRequest) -> JsonResponse:
        payload = self.parse_json_body(request)
        service = self.get_service(request)
        entry = service.create_folder(
            parent_path=payload.get("path", ""),
            name=payload.get("name", ""),
        )
        return JsonResponse({"ok": True, "entry": entry}, status=201)


class ApiUploadView(BaseFileManagerApiView):
    """Handle single or multiple file uploads with conflict strategy."""

    def post(self, request: HttpRequest) -> JsonResponse:
        uploaded_files = request.FILES.getlist("files")
        if not uploaded_files:
            raise UnsupportedOperationError(_("No files provided in 'files' field."))
        service = self.get_service(request)
        results = service.upload_files(
            parent_path=request.POST.get("path", ""),
            files=uploaded_files,
            conflict=request.POST.get("conflict", "rename"),
        )
        has_saved = any(r.get("status") != "skipped" for r in results)
        return JsonResponse(
            {"ok": True, "results": results},
            status=201 if has_saved else 200,
        )


class ApiRenameView(BaseFileManagerApiView):
    """Rename a file or folder."""

    def post(self, request: HttpRequest) -> JsonResponse:
        payload = self.parse_json_body(request)
        service = self.get_service(request)
        entry = service.rename(
            rel_path=payload.get("path", ""),
            new_name=payload.get("new_name", ""),
        )
        return JsonResponse({"ok": True, "entry": entry})


class ApiTransferView(BaseFileManagerApiView):
    """Move or copy selected entries into a destination directory."""

    def post(self, request: HttpRequest) -> JsonResponse:
        payload = self.parse_json_body(request)
        service = self.get_service(request)
        entries = service.transfer(
            sources=payload.get("sources", []),
            destination=payload.get("destination", ""),
            mode=payload.get("mode", "move"),
            conflict=payload.get("conflict", "fail"),
        )
        return JsonResponse({"ok": True, "entries": entries})


class ApiDeleteView(BaseFileManagerApiView):
    """Delete one or more files/folders recursively."""

    def post(self, request: HttpRequest) -> JsonResponse:
        payload = self.parse_json_body(request)
        service = self.get_service(request)
        deleted = service.delete(paths=payload.get("paths", []))
        return JsonResponse({"ok": True, "deleted": deleted})


class ApiContentView(BaseFileManagerApiView):
    """Read, edit, or create UTF-8 text files."""

    def get(self, request: HttpRequest) -> JsonResponse:
        service = self.get_service(request)
        entry = service.read_text(rel_path=request.GET.get("path", ""))
        return JsonResponse({"ok": True, "entry": entry})

    def post(self, request: HttpRequest) -> JsonResponse:
        payload = self.parse_json_body(request)
        service = self.get_service(request)
        action = payload.get("action", "save")
        if action == "create":
            entry = service.create_file(
                parent_path=payload.get("path", ""),
                name=payload.get("name", ""),
                content=payload.get("content", ""),
            )
            return JsonResponse({"ok": True, "entry": entry}, status=201)
        if action == "save":
            entry = service.write_text(
                rel_path=payload.get("path", ""),
                content=payload.get("content", ""),
            )
            return JsonResponse({"ok": True, "entry": entry})
        raise UnsupportedOperationError(_("Action must be 'save' or 'create'."))


class ApiDownloadView(BaseFileManagerApiView):
    """Download a file or render safe inline preview (images/PDF)."""

    def get(self, request: HttpRequest):
        service = self.get_service(request)
        handle = service.open_for_download(rel_path=request.GET.get("path", ""))
        inline_requested = request.GET.get("inline") == "1"
        use_inline = inline_requested and handle.allow_inline
        response = FileResponse(
            handle.stream,
            as_attachment=not use_inline,
            filename=handle.filename,
            content_type=handle.mime_type,
        )
        response["X-Content-Type-Options"] = "nosniff"
        if handle.size is not None:
            response["Content-Length"] = str(handle.size)
        return response


class ApiZipView(BaseFileManagerApiView):
    """Package selected files/folders into a ZIP archive download."""

    def post(self, request: HttpRequest):
        if request.content_type and "application/json" in request.content_type:
            payload = self.parse_json_body(request)
            paths = payload.get("paths", [])
        else:
            raw_paths = request.POST.get("paths")
            if raw_paths:
                try:
                    paths = json.loads(raw_paths)
                except json.JSONDecodeError:
                    paths = request.POST.getlist("paths")
            else:
                paths = []

        service = self.get_service(request)
        stream, zip_name = service.build_zip_stream(paths=paths)
        response = FileResponse(
            stream,
            as_attachment=True,
            filename=zip_name,
            content_type="application/zip",
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response


class ApiExtractView(BaseFileManagerApiView):
    """Extract an archive into its current directory."""

    def post(self, request: HttpRequest) -> JsonResponse:
        payload = self.parse_json_body(request)
        entries = self.get_service(request).extract_archive(
            payload.get("path", ""),
            overwrite=payload.get("overwrite") is True,
        )
        return JsonResponse({"ok": True, "entries": entries})
