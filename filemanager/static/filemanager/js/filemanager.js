/* Vanilla JS controller for g3w-admin-filemanager */
(function () {
  "use strict";

  const INTERNAL_DRAG_TYPE = "application/x-g3w-filemanager";

  const DEFAULT_I18N = {
    requestError: "Request failed.",
    operationFailed: "Operation failed.",
    refreshed: "View refreshed.",
    colName: "Name",
    colSize: "Size",
    colModified: "Modified",
    colActions: "Actions",
    emptySearch: "No items match your search.",
    emptyFolder: "Empty folder. Drag and drop files here or create a new folder.",
    folderLabel: "Folder",
    actionsTitle: "Actions",
    statusFolders: "{count} folders",
    statusFiles: "{count} files",
    statusSelected: "{count} selected",
    ctxOpenEdit: "Open / Edit",
    ctxOpenPreview: "Open / Preview",
    ctxDownload: "Download",
    ctxDownloadZip: "Download as ZIP",
    ctxRename: "Rename",
    ctxMoveTo: "Move to...",
    ctxCopyTo: "Copy to...",
    ctxDelete: "Delete",
    ctxRefresh: "Refresh view",
    ctxNewFolder: "New folder",
    ctxNewFile: "New text file",
    ctxUpload: "Upload files...",
    uploadingFiles: "Uploading {count} file(s)...",
    uploadedSummary: "Uploaded {uploaded} file(s).",
    uploadedSkippedSummary: "Uploaded {uploaded} file(s) ({skipped} skipped).",
    uploadError: "Upload failed.",
    invalidServerResponse: "Invalid server response.",
    networkUploadError: "Network error during upload.",
    zipError: "Failed to build ZIP archive.",
    download: "Download",
    downloadPdf: "Download PDF",
    unsavedConfirm: "You have unsaved changes. Close anyway?",
    unsavedBadge: "● Unsaved",
    fileSaved: "File saved.",
    saveShortcut: "Save (Ctrl+S)",
    newFolderTitle: "New folder",
    newFolderLabel: "Folder name",
    create: "Create",
    folderCreated: "Folder created.",
    newFileTitle: "New text file",
    newFileLabel: "File name (e.g. notes.txt, config.json)",
    createAndOpen: "Create & open",
    fileCreated: "File created.",
    renameTitle: "Rename",
    newNameLabel: "New name",
    itemRenamed: "Item renamed.",
    cancel: "Cancel",
    moveTitle: "Move items",
    copyTitle: "Copy items",
    selectDestination: "Select destination folder for {count} item(s):",
    ifExistsDestination: "If already exists in destination:",
    conflictFail: "Stop",
    conflictRename: "Auto-rename",
    conflictOverwrite: "Overwrite",
    moveHere: "Move here",
    copyHere: "Copy here",
    itemsMoved: "Items moved.",
    itemsCopied: "Items copied.",
    confirmDeleteTitle: "Confirm deletion",
    confirmDeletePrompt: "Permanently delete {count} item(s)?",
    folderAndContents: "folder and contents",
    andMoreItems: "... and {count} more",
    deletePermanently: "Delete permanently",
    deleteCompleted: "Deletion completed.",
    uploadModalTitle: "Upload files",
    uploadTargetLabel: "Destination:",
    uploadDropzoneTitle: "Drag & drop files here or click to select",
    uploadDropzoneHint: "Max file size: {size}",
    uploadIfExists: "If a file already exists:",
    uploadOptRename: "Rename",
    uploadOptOverwrite: "Overwrite / Reload",
    uploadOptSkip: "Skip",
    uploadStart: "Start upload ({count})",
    uploadClear: "Clear",
    uploadClose: "Close",
    uploadStatusPending: "Ready",
    uploadStatusUploading: "Uploading...",
    uploadStatusUploaded: "Uploaded",
    uploadStatusRenamed: "Renamed",
    uploadStatusOverwritten: "Overwritten",
    uploadStatusSkipped: "Skipped",
    uploadStatusError: "Error",
    uploadTooLarge: "Exceeds max size",
    uploadInProgressConfirm: "An upload is still in progress. Close anyway?",
    removeFromQueue: "Remove",
    ctxExtractHere: "Extract here",
    extractTitle: "Extract archive",
    confirmExtract: "Extract '{name}' in its current folder?",
    overwriteExisting: "Overwrite existing files",
    extractCompleted: "Archive extracted.",
  };

  const ICONS = {
    "arrow-left": '<svg viewBox="0 0 24 24"><path d="M19 12H5"/><path d="m12 19-7-7 7-7"/></svg>',
    "arrow-up": '<svg viewBox="0 0 24 24"><path d="M12 19V5"/><path d="m5 12 7-7 7 7"/></svg>',
    "refresh": '<svg viewBox="0 0 24 24"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/></svg>',
    "folder-plus": '<svg viewBox="0 0 24 24"><path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2Z"/><path d="M12 10v6"/><path d="M9 13h6"/></svg>',
    "file-plus": '<svg viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M12 18v-6"/><path d="M9 15h6"/></svg>',
    "upload": '<svg viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>',
    "eye": '<svg viewBox="0 0 24 24"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>',
    "edit": '<svg viewBox="0 0 24 24"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>',
    "move": '<svg viewBox="0 0 24 24"><polyline points="5 9 2 12 5 15"/><polyline points="9 5 12 2 15 5"/><polyline points="15 19 12 22 9 19"/><polyline points="19 9 22 12 19 15"/><line x1="2" y1="12" x2="22" y2="12"/><line x1="12" y1="2" x2="12" y2="22"/></svg>',
    "copy": '<svg viewBox="0 0 24 24"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>',
    "download": '<svg viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>',
    "trash": '<svg viewBox="0 0 24 24"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>',
    "search": '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>',
    "sort": '<svg viewBox="0 0 24 24"><path d="m3 16 4 4 4-4"/><path d="M7 20V4"/><path d="m21 8-4-4-4 4"/><path d="M17 4v16"/></svg>',
    "grid": '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/></svg>',
    "list": '<svg viewBox="0 0 24 24"><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/></svg>',
    "moon": '<svg viewBox="0 0 24 24"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>',
    "folder": '<svg viewBox="0 0 24 24"><path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2Z"/></svg>',
    "image": '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>',
    "pdf": '<svg viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="9" y1="15" x2="15" y2="15"/></svg>',
    "text": '<svg viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="14" y2="17"/></svg>',
    "archive": '<svg viewBox="0 0 24 24"><polyline points="21 8 21 21 3 21 3 8"/><rect x="1" y="3" width="22" height="5"/><line x1="10" y1="12" x2="14" y2="12"/></svg>',
    "other": '<svg viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>',
    "chevron-right": '<svg viewBox="0 0 24 24"><polyline points="9 18 15 12 9 6"/></svg>',
    "chevron-down": '<svg viewBox="0 0 24 24"><polyline points="6 9 12 15 18 9"/></svg>',
    "more": '<svg viewBox="0 0 24 24"><circle cx="12" cy="5" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="12" cy="19" r="1"/></svg>',
  };

  function svgSpan(iconName, extraClass) {
    const span = document.createElement("span");
    span.className = "fb-icon" + (extraClass ? " " + extraClass : "");
    span.innerHTML = ICONS[iconName] || ICONS.other;
    return span;
  }

  function getCookie(name) {
    const prefix = name + "=";
    const parts = document.cookie ? document.cookie.split(";") : [];
    for (const part of parts) {
      const trimmed = part.trim();
      if (trimmed.startsWith(prefix)) {
        return decodeURIComponent(trimmed.slice(prefix.length));
      }
    }
    return "";
  }

  function formatBytes(bytes) {
    if (bytes === null || bytes === undefined) return "—";
    if (bytes < 1024) return bytes + " B";
    const units = ["KB", "MB", "GB", "TB"];
    let val = bytes / 1024;
    let idx = 0;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx += 1;
    }
    return val.toFixed(val >= 10 ? 0 : 1) + " " + units[idx];
  }

  function formatDate(iso) {
    if (!iso) return "—";
    try {
      const d = new Date(iso);
      return d.toLocaleString(undefined, {
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch (_) {
      return iso;
    }
  }

  function editorMode(filename) {
    const extension = filename.toLowerCase().split(".").pop();
    const modes = {
      py: "python",
      js: "javascript",
      mjs: "javascript",
      ts: "text/typescript",
      json: "application/json",
      geojson: "application/json",
      css: "css",
      scss: "css",
      html: "htmlmixed",
      htm: "htmlmixed",
      md: "markdown",
      markdown: "markdown",
      xml: "xml",
      qgs: "xml",
      qml: "xml",
      yml: "yaml",
      yaml: "yaml",
      sql: "sql",
      sh: "shell",
      bash: "shell",
      toml: "toml",
      ini: "properties",
      cfg: "properties",
      conf: "properties",
      env: "shell",
    };
    return modes[extension] || "text/plain";
  }

  class G3WFileManager {
    constructor(rootEl, config) {
      this.root = rootEl;
      this.config = config;
      this.i18n = Object.assign({}, DEFAULT_I18N, config.i18n || {});
      this.state = {
        currentPath: "",
        parentPath: null,
        breadcrumbs: [],
        entries: [],
        counts: { folders: 0, files: 0 },
        selected: new Set(),
        lastSelectedIndex: -1,
        history: [],
        viewMode: "list",
        sortBy: "name",
        sortOrder: "asc",
        query: "",
        expandedTree: new Set([""]),
        treeCache: {},
        editorDirty: false,
        modalGuard: null,
        draggedItems: [],
      };

      this._cacheElements();
      this._hydrateStaticIcons();
      this._applyReadOnlyState();
      this._bindEvents();
      this.loadDirectory("", { pushHistory: false });
      this.refreshTree();
    }

    t(key, params = {}) {
      let text = this.i18n[key] || DEFAULT_I18N[key] || key;
      Object.entries(params).forEach(([k, v]) => {
        text = text.replace(new RegExp("\\{" + k + "\\}", "g"), String(v));
      });
      return text;
    }

    _cacheElements() {
      const q = (sel) => this.root.querySelector(sel);
      this.el = {
        breadcrumbs: q("[data-fb-breadcrumbs]"),
        status: q("[data-fb-status]"),
        tree: q("[data-fb-tree]"),
        entries: q("[data-fb-entries]"),
        dropzone: q("[data-fb-dropzone]"),
        dropOverlay: q("[data-fb-drop-overlay]"),
        dropTarget: q("[data-fb-drop-target]"),
        searchInput: q("[data-fb-search]"),
        sortSelect: q("[data-fb-sort-by]"),
        uploadProgress: q("[data-fb-upload-progress]"),
        uploadLabel: q("[data-fb-upload-label]"),
        uploadBar: q("[data-fb-upload-bar]"),
        uploadPct: q("[data-fb-upload-pct]"),
        contextMenu: q("[data-fb-context-menu]"),
        modal: q("[data-fb-modal]"),
        modalDialog: q("[data-fb-modal-dialog]"),
        modalTitle: q("[data-fb-modal-title]"),
        modalHeaderActions: q("[data-fb-modal-header-actions]"),
        modalBody: q("[data-fb-modal-body]"),
        modalFooter: q("[data-fb-modal-footer]"),
        modalClose: q("[data-fb-modal-close]"),
        toasts: q("[data-fb-toasts]"),
        btnBack: q('[data-fb-action="back"]'),
        btnUp: q('[data-fb-action="up"]'),
      };
    }

    _hydrateStaticIcons() {
      this.root.querySelectorAll("[data-fb-icon]").forEach((node) => {
        const key = node.getAttribute("data-fb-icon");
        node.innerHTML = ICONS[key] || ICONS.other;
      });
    }

    _applyReadOnlyState() {
      if (!this.config.readOnly) return;
      this.root.querySelectorAll("[data-fb-writable]").forEach((node) => {
        node.hidden = true;
      });
    }

    _bindEvents() {
      this.root.addEventListener("click", (e) => {
        const actionBtn = e.target.closest("[data-fb-action]");
        if (actionBtn && this.root.contains(actionBtn)) {
          this._handleAction(actionBtn.getAttribute("data-fb-action"));
          return;
        }
        if (!e.target.closest("[data-fb-context-menu]")) {
          this._hideContextMenu();
        }
      });

      this.el.searchInput.addEventListener("input", () => {
        clearTimeout(this.searchTimer);
        this.searchTimer = setTimeout(() => {
          this.state.query = this.el.searchInput.value.trim();
          this.loadDirectory(this.state.currentPath, { pushHistory: false });
        }, 220);
      });

      this.el.sortSelect.addEventListener("change", () => {
        this.state.sortBy = this.el.sortSelect.value;
        this.loadDirectory(this.state.currentPath, { pushHistory: false });
      });

      // Drag and drop upload over workspace
      let dragCounter = 0;
      const updateDropTargetLabel = () => {
        if (!this.el.dropTarget) return;
        const rootName = this.config.rootLabel || "Root";
        this.el.dropTarget.textContent = this.state.currentPath
          ? rootName + " / " + this.state.currentPath
          : rootName;
      };
      this.el.dropzone.addEventListener("dragenter", (e) => {
        if (this.config.readOnly || Array.from(e.dataTransfer?.types || []).includes(INTERNAL_DRAG_TYPE)) return;
        e.preventDefault();
        dragCounter += 1;
        updateDropTargetLabel();
        this.el.dropOverlay.hidden = false;
      });
      this.el.dropzone.addEventListener("dragover", (e) => {
        if (this.config.readOnly || Array.from(e.dataTransfer?.types || []).includes(INTERNAL_DRAG_TYPE)) return;
        e.preventDefault();
      });
      this.el.dropzone.addEventListener("dragleave", () => {
        dragCounter = Math.max(0, dragCounter - 1);
        if (dragCounter === 0) this.el.dropOverlay.hidden = true;
      });
      this.el.dropzone.addEventListener("drop", (e) => {
        if (this.config.readOnly || Array.from(e.dataTransfer?.types || []).includes(INTERNAL_DRAG_TYPE)) return;
        e.preventDefault();
        dragCounter = 0;
        this.el.dropOverlay.hidden = true;
        const files = Array.from(e.dataTransfer?.files || []);
        if (files.length) this.openUploadModal(files);
      });

      // Empty space click clears selection; right-click opens context menu
      this.el.entries.addEventListener("click", (e) => {
        if (!e.target.closest(".fb-entry")) {
          this.state.selected.clear();
          this._syncSelectionUI();
        }
      });

      this.el.dropzone.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        const entryEl = e.target.closest(".fb-entry");
        if (entryEl) {
          const path = entryEl.getAttribute("data-path");
          if (!this.state.selected.has(path)) {
            this.state.selected.clear();
            this.state.selected.add(path);
            this._syncSelectionUI();
          }
          this._showContextMenu(e.clientX, e.clientY, true);
        } else {
          this._showContextMenu(e.clientX, e.clientY, false);
        }
      });

      // Modal close
      this.el.modalClose.addEventListener("click", () => this.closeModal());
      this.el.modal.addEventListener("click", (e) => {
        if (e.target === this.el.modal) this.closeModal();
      });

      // Keyboard shortcuts
      document.addEventListener("keydown", (e) => {
        if (!document.body.contains(this.root)) return;
        const modalOpen = !this.el.modal.hidden;
        if (e.key === "Escape") {
          this._hideContextMenu();
          if (modalOpen) this.closeModal();
          return;
        }
        if (modalOpen) return;

        const tag = (e.target.tagName || "").toLowerCase();
        if (tag === "input" || tag === "textarea" || tag === "select") return;

        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a") {
          e.preventDefault();
          this.state.entries.forEach((entry) => this.state.selected.add(entry.path));
          this._syncSelectionUI();
        } else if (e.key === "F2" && this.state.selected.size === 1 && !this.config.readOnly) {
          e.preventDefault();
          this.promptRename(this._getSelectedEntries()[0]);
        } else if (e.key === "Delete" && this.state.selected.size > 0 && !this.config.readOnly) {
          e.preventDefault();
          this.promptDelete(this._getSelectedEntries());
        }
      });
    }

    // ------------------------------------------------------------------
    // HTTP helpers
    // ------------------------------------------------------------------
    _csrfToken() {
      return getCookie(this.config.csrfCookieName || "csrftoken");
    }

    async _apiGet(url, params = {}) {
      const u = new URL(url, window.location.origin);
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== "") {
          u.searchParams.set(k, String(v));
        }
      });
      const resp = await fetch(u.toString(), {
        credentials: "same-origin",
        cache: "no-store",
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        throw new Error(data.error || this.t("requestError"));
      }
      return data;
    }

    async _apiPostJson(url, payload) {
      const resp = await fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          [this.config.csrfHeaderName || "X-CSRFToken"]: this._csrfToken(),
        },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        throw new Error(data.error || this.t("operationFailed"));
      }
      return data;
    }

    // ------------------------------------------------------------------
    // Directory & tree loading
    // ------------------------------------------------------------------
    async loadDirectory(path, { pushHistory = true } = {}) {
      try {
        if (path !== this.state.currentPath) {
          clearTimeout(this.searchTimer);
          this.state.query = "";
          this.el.searchInput.value = "";
        }
        if (pushHistory && path !== this.state.currentPath) {
          this.state.history.push(this.state.currentPath);
        }
        const data = await this._apiGet(this.config.endpoints.list, {
          path,
          sort: this.state.sortBy,
          order: this.state.sortOrder,
          q: this.state.query,
        });
        this.state.currentPath = data.path;
        this.state.parentPath = data.parent;
        this.state.breadcrumbs = data.breadcrumbs;
        this.state.entries = data.entries;
        this.state.counts = data.counts;
        this.state.selected.clear();
        this.state.lastSelectedIndex = -1;

        this._renderBreadcrumbs();
        this._renderEntries();
        this._syncNavButtons();
        this._syncSelectionUI();
        this._highlightActiveTreeNode();
      } catch (err) {
        this.toast(err.message, "error");
      }
    }

    async refreshAll() {
      await Promise.all([
        this.loadDirectory(this.state.currentPath, { pushHistory: false }),
        this.refreshTree(),
      ]);
      this.toast(this.t("refreshed"), "success");
    }

    async refreshTree() {
      try {
        const data = await this._apiGet(this.config.endpoints.tree, { path: "", depth: 3 });
        this.state.treeCache[""] = data.nodes;
        this._renderTree();
      } catch (err) {
        this.toast(err.message, "error");
      }
    }

    async _loadTreeChildren(path) {
      const data = await this._apiGet(this.config.endpoints.tree, { path, depth: 2 });
      this.state.treeCache[path] = data.nodes;
      this._renderTree();
    }

    // ------------------------------------------------------------------
    // Rendering
    // ------------------------------------------------------------------
    _renderBreadcrumbs() {
      const container = this.el.breadcrumbs;
      container.innerHTML = "";
      this.state.breadcrumbs.forEach((crumb, idx) => {
        if (idx > 0) {
          const sep = document.createElement("span");
          sep.className = "fb-crumb-sep";
          sep.textContent = "/";
          container.appendChild(sep);
        }
        const btn = document.createElement("button");
        btn.type = "button";
        const isLast = idx === this.state.breadcrumbs.length - 1;
        btn.className = "fb-crumb" + (isLast ? " fb-crumb-current" : "");
        btn.textContent = crumb.name;
        if (!isLast) {
          btn.addEventListener("click", () => this.loadDirectory(crumb.path));
        }
        container.appendChild(btn);
      });
    }

    _renderTree() {
      const container = this.el.tree;
      container.innerHTML = "";

      const rootWrapper = document.createElement("div");
      const rootNode = this._buildTreeNodeEl(
        { name: this.config.rootLabel || "Root", path: "", has_children: true },
        this.state.treeCache[""] || []
      );
      rootWrapper.appendChild(rootNode);
      container.appendChild(rootWrapper);
      this._highlightActiveTreeNode();
    }

    _buildTreeNodeEl(node, childrenOverride = null) {
      const wrapper = document.createElement("div");
      const row = document.createElement("div");
      row.className = "fb-tree-node";
      row.setAttribute("data-tree-path", node.path);

      const children = childrenOverride || this.state.treeCache[node.path] || node.children || [];
      const hasChildren = node.has_children || children.length > 0;
      const isExpanded = this.state.expandedTree.has(node.path);

      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "fb-tree-toggle";
      if (hasChildren) {
        toggle.appendChild(svgSpan(isExpanded ? "chevron-down" : "chevron-right"));
        toggle.addEventListener("click", async (e) => {
          e.stopPropagation();
          if (this.state.expandedTree.has(node.path)) {
            this.state.expandedTree.delete(node.path);
            this._renderTree();
          } else {
            this.state.expandedTree.add(node.path);
            if (!children.length && node.path !== "") {
              await this._loadTreeChildren(node.path);
            } else {
              this._renderTree();
            }
          }
        });
      }
      row.appendChild(toggle);
      row.appendChild(svgSpan("folder"));

      const label = document.createElement("span");
      label.className = "fb-tree-name";
      label.textContent = node.name;
      row.appendChild(label);

      row.addEventListener("click", () => {
        this.state.expandedTree.add(node.path);
        this.loadDirectory(node.path);
      });
      this._bindInternalDropTarget(row, node.path);

      wrapper.appendChild(row);

      if (isExpanded && children.length) {
        const childBox = document.createElement("div");
        childBox.className = "fb-tree-children";
        children.forEach((child) => {
          childBox.appendChild(this._buildTreeNodeEl(child));
        });
        wrapper.appendChild(childBox);
      }
      return wrapper;
    }

    _highlightActiveTreeNode() {
      this.el.tree.querySelectorAll(".fb-tree-node").forEach((node) => {
        node.classList.toggle(
          "is-active",
          node.getAttribute("data-tree-path") === this.state.currentPath
        );
      });
    }

    _renderEntries() {
      const container = this.el.entries;
      container.className = "fb-entries fb-view-" + this.state.viewMode;
      container.innerHTML = "";

      if (this.state.viewMode === "list") {
        const header = document.createElement("div");
        header.className = "fb-list-header";
        [
          ["name", this.t("colName")],
          ["size", this.t("colSize")],
          ["modified", this.t("colModified")],
          ["actions", this.t("colActions")],
        ].forEach(([key, label]) => {
          const isActive = this.state.sortBy === key;
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "fb-sort-col" + (isActive ? " is-active" : "");
          btn.setAttribute("data-sort-key", key);
          btn.setAttribute(
            "aria-sort",
            isActive ? (this.state.sortOrder === "asc" ? "ascending" : "descending") : "none"
          );

          const textSpan = document.createElement("span");
          textSpan.textContent = label;
          btn.appendChild(textSpan);

          const ind = document.createElement("span");
          ind.className = "fb-sort-indicator";
          ind.textContent = isActive ? (this.state.sortOrder === "asc" ? "▲" : "▼") : "⇅";
          btn.appendChild(ind);

          btn.addEventListener("click", () => {
            if (this.state.sortBy === key) {
              this.state.sortOrder = this.state.sortOrder === "asc" ? "desc" : "asc";
            } else {
              this.state.sortBy = key;
              this.state.sortOrder = "asc";
            }
            if (this.el.sortSelect) {
              this.el.sortSelect.value = this.state.sortBy;
            }
            this.loadDirectory(this.state.currentPath, { pushHistory: false });
          });

          header.appendChild(btn);
        });
        container.appendChild(header);
      }

      if (!this.state.entries.length) {
        const empty = document.createElement("div");
        empty.className = "fb-empty";
        empty.textContent = this.state.query ? this.t("emptySearch") : this.t("emptyFolder");
        container.appendChild(empty);
        return;
      }

      this.state.entries.forEach((entry, index) => {
        const row = document.createElement("div");
        row.className = "fb-entry";
        row.setAttribute("data-path", entry.path);
        row.setAttribute("data-category", entry.category);
        if (!this.config.readOnly) {
          row.draggable = true;
          row.addEventListener("dragstart", (e) => {
            if (!this.state.selected.has(entry.path)) {
              this.state.selected.clear();
              this.state.selected.add(entry.path);
              this._syncSelectionUI();
            }
            const items = this.state.entries
              .filter((candidate) => this.state.selected.has(candidate.path))
              .map(({ path, is_dir }) => ({ path, is_dir }));
            e.dataTransfer.effectAllowed = "move";
            e.dataTransfer.setData(INTERNAL_DRAG_TYPE, JSON.stringify(items));
            e.dataTransfer.setData("text/plain", items.map((item) => item.path).join("\n"));
            this.state.draggedItems = items;
            row.classList.add("is-dragging");
          });
          row.addEventListener("dragend", () => {
            this.state.draggedItems = [];
            this.root.querySelectorAll(".is-dragging, .is-drop-target").forEach((el) => {
              el.classList.remove("is-dragging", "is-drop-target");
            });
          });
          if (entry.is_dir) this._bindInternalDropTarget(row, entry.path);
        }

        const main = document.createElement("div");
        main.className = "fb-entry-main";
        const iconKey = entry.is_dir ? "folder" : entry.category;
        main.appendChild(svgSpan(iconKey, "fb-entry-icon"));

        const nameEl = document.createElement("span");
        nameEl.className = "fb-entry-name";
        nameEl.textContent = entry.name;
        nameEl.title = entry.name;
        main.appendChild(nameEl);
        row.appendChild(main);

        const sizeEl = document.createElement("span");
        sizeEl.className = "fb-entry-size";
        sizeEl.textContent = entry.is_dir ? this.t("folderLabel") : formatBytes(entry.size);
        row.appendChild(sizeEl);

        if (this.state.viewMode === "list") {
          const dateEl = document.createElement("span");
          dateEl.className = "fb-entry-date";
          dateEl.textContent = formatDate(entry.modified_at);
          row.appendChild(dateEl);
        }

        const actionsEl = document.createElement("div");
        actionsEl.className = "fb-entry-actions";
        const menuBtn = document.createElement("button");
        menuBtn.type = "button";
        menuBtn.className = "fb-icon-btn";
        menuBtn.title = this.t("actionsTitle");
        menuBtn.appendChild(svgSpan("more"));
        menuBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          this.state.selected.clear();
          this.state.selected.add(entry.path);
          this.state.lastSelectedIndex = index;
          this._syncSelectionUI();
          const rect = menuBtn.getBoundingClientRect();
          this._showContextMenu(rect.right - 180, rect.bottom + 4, true);
        });
        actionsEl.appendChild(menuBtn);
        row.appendChild(actionsEl);

        row.addEventListener("click", (e) => this._handleEntryClick(e, entry, index));
        row.addEventListener("dblclick", () => this.openEntry(entry));
        container.appendChild(row);
      });
    }

    _bindInternalDropTarget(element, destination) {
      if (this.config.readOnly) return;
      let dragDepth = 0;
      const canDrop = (items) =>
        items.length > 0 &&
        items.every(
          (item) =>
            (item.path.includes("/") ? item.path.slice(0, item.path.lastIndexOf("/")) : "") !==
              destination &&
            (!item.is_dir || (destination !== item.path && !destination.startsWith(item.path + "/")))
        );

      element.addEventListener("dragenter", (e) => {
        if (!Array.from(e.dataTransfer?.types || []).includes(INTERNAL_DRAG_TYPE)) return;
        e.preventDefault();
        dragDepth += 1;
        element.classList.add("is-drop-target");
      });
      element.addEventListener("dragover", (e) => {
        if (!Array.from(e.dataTransfer?.types || []).includes(INTERNAL_DRAG_TYPE)) return;
        e.preventDefault();
        e.stopPropagation();
        const allowed = canDrop(this._readInternalDrag(e));
        e.dataTransfer.dropEffect = allowed ? "move" : "none";
        element.classList.toggle("is-drop-target", allowed);
      });
      element.addEventListener("dragleave", () => {
        dragDepth = Math.max(0, dragDepth - 1);
        if (dragDepth === 0) element.classList.remove("is-drop-target");
      });
      element.addEventListener("drop", async (e) => {
        const items = this._readInternalDrag(e);
        if (!items.length) return;
        e.preventDefault();
        e.stopPropagation();
        dragDepth = 0;
        element.classList.remove("is-drop-target");
        if (!canDrop(items)) return;
        this.state.draggedItems = [];
        try {
          await this._apiPostJson(this.config.endpoints.transfer, {
            sources: items.map((item) => item.path),
            destination,
            mode: "move",
            conflict: "fail",
          });
          this.toast(this.t("itemsMoved"), "success");
          await this.refreshAll();
        } catch (err) {
          this.toast(err.message, "error");
        }
      });
    }

    _readInternalDrag(e) {
      try {
        const value = e.dataTransfer?.getData(INTERNAL_DRAG_TYPE);
        const items = value ? JSON.parse(value) : [];
        return Array.isArray(items) && items.length
          ? items.filter((item) => item && typeof item.path === "string")
          : this.state.draggedItems;
      } catch (_) {
        return this.state.draggedItems;
      }
    }

    _handleEntryClick(e, entry, index) {
      if (e.shiftKey && this.state.lastSelectedIndex >= 0) {
        const start = Math.min(this.state.lastSelectedIndex, index);
        const end = Math.max(this.state.lastSelectedIndex, index);
        if (!e.ctrlKey && !e.metaKey) this.state.selected.clear();
        for (let i = start; i <= end; i += 1) {
          this.state.selected.add(this.state.entries[i].path);
        }
      } else if (e.ctrlKey || e.metaKey) {
        if (this.state.selected.has(entry.path)) {
          this.state.selected.delete(entry.path);
        } else {
          this.state.selected.add(entry.path);
        }
        this.state.lastSelectedIndex = index;
      } else {
        this.state.selected.clear();
        this.state.selected.add(entry.path);
        this.state.lastSelectedIndex = index;
      }
      this._syncSelectionUI();
    }

    _syncNavButtons() {
      this.el.btnBack.disabled = this.state.history.length === 0;
      this.el.btnUp.disabled = this.state.parentPath === null;
    }

    _syncSelectionUI() {
      const count = this.state.selected.size;
      this.el.entries.querySelectorAll(".fb-entry").forEach((node) => {
        node.classList.toggle("is-selected", this.state.selected.has(node.getAttribute("data-path")));
      });

      this.root.querySelectorAll("[data-fb-req]").forEach((btn) => {
        const req = btn.getAttribute("data-fb-req");
        if (req === "single") {
          btn.disabled = count !== 1;
        } else if (req === "single-write") {
          btn.disabled = count !== 1 || this.config.readOnly;
        } else if (req === "any") {
          btn.disabled = count === 0;
        } else if (req === "any-write") {
          btn.disabled = count === 0 || this.config.readOnly;
        }
      });

      const { folders, files } = this.state.counts;
      const parts = [
        this.t("statusFolders", { count: folders }),
        this.t("statusFiles", { count: files }),
      ];
      if (count > 0) parts.push(this.t("statusSelected", { count }));
      this.el.status.textContent = parts.join(" · ");
    }

    _getSelectedEntries() {
      return this.state.entries.filter((e) => this.state.selected.has(e.path));
    }

    // ------------------------------------------------------------------
    // Toolbar & Context Menu Actions
    // ------------------------------------------------------------------
    _handleAction(action) {
      const selected = this._getSelectedEntries();
      switch (action) {
        case "back":
          if (this.state.history.length) {
            const prev = this.state.history.pop();
            this.loadDirectory(prev, { pushHistory: false });
          }
          break;
        case "up":
          if (this.state.parentPath !== null) {
            this.loadDirectory(this.state.parentPath);
          }
          break;
        case "refresh":
          this.refreshAll();
          break;
        case "mkdir":
          this.promptMkdir();
          break;
        case "newfile":
          this.promptNewFile();
          break;
        case "upload":
          this.openUploadModal();
          break;
        case "open":
          if (selected.length === 1) this.openEntry(selected[0]);
          break;
        case "rename":
          if (selected.length === 1) this.promptRename(selected[0]);
          break;
        case "move":
          if (selected.length) this.promptTransfer(selected, "move");
          break;
        case "copy":
          if (selected.length) this.promptTransfer(selected, "copy");
          break;
        case "download":
          if (selected.length) this.downloadSelected(selected);
          break;
        case "delete":
          if (selected.length) this.promptDelete(selected);
          break;
        case "toggle-order":
          this.state.sortOrder = this.state.sortOrder === "asc" ? "desc" : "asc";
          this.loadDirectory(this.state.currentPath, { pushHistory: false });
          break;
        case "toggle-view":
          this.state.viewMode = this.state.viewMode === "list" ? "grid" : "list";
          this._renderEntries();
          this._syncSelectionUI();
          break;
        case "toggle-theme":
          this.root.classList.toggle("fb-theme-dark");
          break;
      }
    }

    _showContextMenu(x, y, onItem) {
      const menu = this.el.contextMenu;
      menu.innerHTML = "";
      const selected = this._getSelectedEntries();

      const addItem = (label, icon, handler, { danger = false } = {}) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "fb-ctx-item" + (danger ? " is-danger" : "");
        btn.appendChild(svgSpan(icon));
        const txt = document.createElement("span");
        txt.textContent = label;
        btn.appendChild(txt);
        btn.addEventListener("click", () => {
          this._hideContextMenu();
          handler();
        });
        menu.appendChild(btn);
      };

      const addSep = () => {
        const sep = document.createElement("div");
        sep.className = "fb-ctx-sep";
        menu.appendChild(sep);
      };

      if (onItem && selected.length) {
        if (selected.length === 1) {
          addItem(
            selected[0].editable ? this.t("ctxOpenEdit") : this.t("ctxOpenPreview"),
            "eye",
            () => this.openEntry(selected[0])
          );
        }
        addItem(
          selected.length === 1 && !selected[0].is_dir
            ? this.t("ctxDownload")
            : this.t("ctxDownloadZip"),
          "download",
          () => this.downloadSelected(selected)
        );
        if (!this.config.readOnly) {
          addSep();
          if (selected.length === 1) {
            addItem(this.t("ctxRename"), "edit", () => this.promptRename(selected[0]));
            if (
              !selected[0].is_dir &&
              /\.(zip|7z|tar|tar\.gz|tgz|tar\.bz2|tbz2|tar\.xz|txz|gz)$/i.test(selected[0].name)
            ) {
              addItem(this.t("ctxExtractHere"), "archive", () =>
                this.extractArchive(selected[0])
              );
            }
          }
          addItem(this.t("ctxMoveTo"), "move", () => this.promptTransfer(selected, "move"));
          addItem(this.t("ctxCopyTo"), "copy", () => this.promptTransfer(selected, "copy"));
          addSep();
          addItem(this.t("ctxDelete"), "trash", () => this.promptDelete(selected), {
            danger: true,
          });
        }
      } else {
        addItem(this.t("ctxRefresh"), "refresh", () => this.refreshAll());
        if (!this.config.readOnly) {
          addSep();
          addItem(this.t("ctxNewFolder"), "folder-plus", () => this.promptMkdir());
          addItem(this.t("ctxNewFile"), "file-plus", () => this.promptNewFile());
          addItem(this.t("ctxUpload"), "upload", () => this.openUploadModal());
        }
      }

      menu.hidden = false;
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const rect = menu.getBoundingClientRect();
      menu.style.left = Math.min(x, vw - rect.width - 8) + "px";
      menu.style.top = Math.min(y, vh - rect.height - 8) + "px";
    }

    extractArchive(entry) {
      let overwriteInput;
      this._openModal({
        title: this.t("extractTitle"),
        buildBody: (body) => {
          const prompt = document.createElement("p");
          prompt.textContent = this.t("confirmExtract", { name: entry.name });
          body.appendChild(prompt);

          const label = document.createElement("label");
          label.className = "fb-check-option";
          overwriteInput = document.createElement("input");
          overwriteInput.type = "checkbox";
          label.appendChild(overwriteInput);
          const text = document.createElement("span");
          text.textContent = this.t("overwriteExisting");
          label.appendChild(text);
          body.appendChild(label);
        },
        buildFooter: (footer) => {
          const cancelBtn = document.createElement("button");
          cancelBtn.type = "button";
          cancelBtn.className = "fb-btn";
          cancelBtn.textContent = this.t("cancel");
          cancelBtn.addEventListener("click", () => this.closeModal(true));

          const extractBtn = document.createElement("button");
          extractBtn.type = "button";
          extractBtn.className = "fb-btn fb-btn-primary";
          extractBtn.textContent = this.t("ctxExtractHere");
          extractBtn.addEventListener("click", async () => {
            try {
              await this._apiPostJson(this.config.endpoints.extract, {
                path: entry.path,
                overwrite: overwriteInput.checked,
              });
              this.closeModal(true);
              this.toast(this.t("extractCompleted"), "success");
              await this.refreshAll();
            } catch (err) {
              this.toast(err.message, "error");
            }
          });

          footer.appendChild(cancelBtn);
          footer.appendChild(extractBtn);
        },
      });
    }

    _hideContextMenu() {
      this.el.contextMenu.hidden = true;
    }

    // ------------------------------------------------------------------
    // File Operations & Graphical Upload Overlay Modal
    // ------------------------------------------------------------------
    _guessIconCategory(filename) {
      const ext = (filename.split(".").pop() || "").toLowerCase();
      if (["png", "jpg", "jpeg", "gif", "webp", "bmp", "avif", "svg"].includes(ext)) return "image";
      if (ext === "pdf") return "pdf";
      if (["zip", "tar", "gz", "bz2", "xz", "7z", "rar"].includes(ext)) return "archive";
      return "text";
    }

    _uploadSingleFileXhr(file, conflictMode, onProgress) {
      return new Promise((resolve, reject) => {
        const formData = new FormData();
        formData.append("path", this.state.currentPath);
        formData.append("conflict", conflictMode);
        formData.append("files", file);

        const xhr = new XMLHttpRequest();
        xhr.open("POST", this.config.endpoints.upload, true);
        xhr.withCredentials = true;
        xhr.setRequestHeader(this.config.csrfHeaderName || "X-CSRFToken", this._csrfToken());

        xhr.upload.addEventListener("progress", (e) => {
          if (e.lengthComputable && onProgress) {
            onProgress(Math.round((e.loaded / e.total) * 100));
          }
        });

        xhr.addEventListener("load", () => {
          try {
            const data = JSON.parse(xhr.responseText);
            if (xhr.status >= 200 && xhr.status < 300 && data.ok) {
              resolve(data.results?.[0] || { status: "uploaded" });
            } else {
              reject(new Error(data.error || this.t("uploadError")));
            }
          } catch (_) {
            reject(new Error(this.t("invalidServerResponse")));
          }
        });

        xhr.addEventListener("error", () => {
          reject(new Error(this.t("networkUploadError")));
        });

        xhr.send(formData);
      });
    }

    openUploadModal(initialFiles = []) {
      if (this.config.readOnly) return;

      const queue = [];
      let conflictMode = "rename";
      let isUploading = false;
      let queueEl;
      let startBtn;
      let clearBtn;
      let filePicker;

      const addFiles = (fileList) => {
        Array.from(fileList || []).forEach((file) => {
          const tooLarge =
            this.config.maxUploadSize && file.size > this.config.maxUploadSize;
          queue.push({
            file,
            status: tooLarge ? "error" : "pending",
            progress: 0,
            error: tooLarge ? this.t("uploadTooLarge") : null,
          });
        });
        renderQueue();
      };

      const statusLabel = (item) => {
        if (item.status === "error") return item.error || this.t("uploadStatusError");
        const map = {
          pending: "uploadStatusPending",
          uploading: "uploadStatusUploading",
          uploaded: "uploadStatusUploaded",
          renamed: "uploadStatusRenamed",
          overwritten: "uploadStatusOverwritten",
          skipped: "uploadStatusSkipped",
        };
        return this.t(map[item.status] || "uploadStatusPending");
      };

      const renderQueue = () => {
        if (!queueEl) return;
        queueEl.innerHTML = "";

        queue.forEach((item, idx) => {
          const card = document.createElement("div");
          card.className = "fb-upload-item";

          const top = document.createElement("div");
          top.className = "fb-upload-item-top";
          top.appendChild(svgSpan(this._guessIconCategory(item.file.name), "fb-entry-icon"));

          const nameSpan = document.createElement("span");
          nameSpan.className = "fb-upload-item-name";
          nameSpan.textContent = item.file.name;
          nameSpan.title = item.file.name;
          top.appendChild(nameSpan);

          const sizeSpan = document.createElement("span");
          sizeSpan.className = "fb-upload-item-size";
          sizeSpan.textContent = formatBytes(item.file.size);
          top.appendChild(sizeSpan);

          const badge = document.createElement("span");
          badge.className =
            "fb-upload-badge" +
            (item.status === "error"
              ? " is-error"
              : item.status === "uploading"
              ? " is-active"
              : item.status !== "pending"
              ? " is-done"
              : "");
          badge.textContent = statusLabel(item);
          top.appendChild(badge);

          if (!isUploading && item.status !== "uploading") {
            const rmBtn = document.createElement("button");
            rmBtn.type = "button";
            rmBtn.className = "fb-icon-btn";
            rmBtn.title = this.t("removeFromQueue");
            rmBtn.textContent = "×";
            rmBtn.addEventListener("click", () => {
              queue.splice(idx, 1);
              renderQueue();
            });
            top.appendChild(rmBtn);
          }

          card.appendChild(top);

          const track = document.createElement("div");
          track.className = "fb-upload-item-track";
          const bar = document.createElement("div");
          bar.className = "fb-upload-item-bar";
          bar.style.width = item.progress + "%";
          track.appendChild(bar);
          card.appendChild(track);

          queueEl.appendChild(card);
        });

        const pendingCount = queue.filter((q) => q.status === "pending").length;
        if (startBtn) {
          startBtn.disabled = isUploading || pendingCount === 0;
          startBtn.textContent = this.t("uploadStart", { count: pendingCount });
        }
        if (clearBtn) {
          clearBtn.disabled = isUploading || queue.length === 0;
        }
      };

      const runQueue = async () => {
        if (isUploading) return;
        const pending = queue.filter((q) => q.status === "pending");
        if (!pending.length) return;

        isUploading = true;
        renderQueue();

        let uploadedCount = 0;
        let skippedCount = 0;
        let errorCount = 0;

        for (const item of pending) {
          item.status = "uploading";
          item.progress = 0;
          renderQueue();
          try {
            const res = await this._uploadSingleFileXhr(item.file, conflictMode, (pct) => {
              item.progress = pct;
              renderQueue();
            });
            item.progress = 100;
            item.status = res.status || "uploaded";
            if (item.status === "skipped") skippedCount += 1;
            else uploadedCount += 1;
          } catch (err) {
            item.status = "error";
            item.error = err.message;
            errorCount += 1;
          }
          renderQueue();
        }

        isUploading = false;
        renderQueue();

        if (uploadedCount > 0) {
          this.toast(
            skippedCount
              ? this.t("uploadedSkippedSummary", { uploaded: uploadedCount, skipped: skippedCount })
              : this.t("uploadedSummary", { uploaded: uploadedCount }),
            "success"
          );
          await this.loadDirectory(this.state.currentPath, { pushHistory: false });
        } else if (errorCount > 0) {
          this.toast(this.t("uploadError"), "error");
        }
      };

      this._openModal({
        title: this.t("uploadModalTitle"),
        large: true,
        guard: () => {
          if (!isUploading) return true;
          return window.confirm(this.t("uploadInProgressConfirm"));
        },
        buildHeaderActions: (hdr) => {
          const pill = document.createElement("span");
          pill.className = "fb-drop-target";
          const rootName = this.config.rootLabel || "Root";
          pill.textContent =
            this.t("uploadTargetLabel") +
            " " +
            (this.state.currentPath ? rootName + " / " + this.state.currentPath : rootName);
          hdr.appendChild(pill);
        },
        buildBody: (body) => {
          filePicker = document.createElement("input");
          filePicker.type = "file";
          filePicker.multiple = true;
          filePicker.hidden = true;
          filePicker.addEventListener("change", (e) => {
            addFiles(e.target.files);
            e.target.value = "";
          });
          body.appendChild(filePicker);

          const zone = document.createElement("div");
          zone.className = "fb-upload-zone";
          zone.appendChild(svgSpan("upload", "fb-icon-lg"));

          const titleEl = document.createElement("div");
          titleEl.className = "fb-upload-zone-title";
          titleEl.textContent = this.t("uploadDropzoneTitle");
          zone.appendChild(titleEl);

          const hintEl = document.createElement("div");
          hintEl.className = "fb-upload-zone-hint";
          hintEl.textContent = this.t("uploadDropzoneHint", {
            size: formatBytes(this.config.maxUploadSize),
          });
          zone.appendChild(hintEl);

          zone.addEventListener("click", () => {
            if (!isUploading) filePicker.click();
          });
          zone.addEventListener("dragover", (e) => {
            e.preventDefault();
            e.stopPropagation();
            if (!isUploading) zone.classList.add("is-dragover");
          });
          zone.addEventListener("dragleave", (e) => {
            e.preventDefault();
            e.stopPropagation();
            zone.classList.remove("is-dragover");
          });
          zone.addEventListener("drop", (e) => {
            e.preventDefault();
            e.stopPropagation();
            zone.classList.remove("is-dragover");
            if (!isUploading && e.dataTransfer?.files?.length) {
              addFiles(e.dataTransfer.files);
            }
          });
          body.appendChild(zone);

          const optLabel = document.createElement("div");
          optLabel.style.marginTop = "12px";
          optLabel.style.fontWeight = "600";
          optLabel.textContent = this.t("uploadIfExists");
          body.appendChild(optLabel);

          const options = document.createElement("div");
          options.className = "fb-upload-options";
          [
            ["rename", this.t("uploadOptRename")],
            ["overwrite", this.t("uploadOptOverwrite")],
            ["skip", this.t("uploadOptSkip")],
          ].forEach(([val, text]) => {
            const lbl = document.createElement("label");
            lbl.className = "fb-conflict-card";
            const radio = document.createElement("input");
            radio.type = "radio";
            radio.name = "fb-upload-conflict";
            radio.value = val;
            radio.checked = val === conflictMode;
            radio.addEventListener("change", () => {
              if (radio.checked) conflictMode = val;
            });
            lbl.appendChild(radio);
            const span = document.createElement("span");
            span.textContent = text;
            lbl.appendChild(span);
            options.appendChild(lbl);
          });
          body.appendChild(options);

          queueEl = document.createElement("div");
          queueEl.className = "fb-upload-queue";
          body.appendChild(queueEl);
        },
        buildFooter: (footer) => {
          clearBtn = document.createElement("button");
          clearBtn.type = "button";
          clearBtn.className = "fb-btn";
          clearBtn.textContent = this.t("uploadClear");
          clearBtn.addEventListener("click", () => {
            queue.length = 0;
            renderQueue();
          });

          const closeBtn = document.createElement("button");
          closeBtn.type = "button";
          closeBtn.className = "fb-btn";
          closeBtn.textContent = this.t("uploadClose");
          closeBtn.addEventListener("click", () => this.closeModal());

          startBtn = document.createElement("button");
          startBtn.type = "button";
          startBtn.className = "fb-btn fb-btn-primary";
          startBtn.addEventListener("click", runQueue);

          footer.appendChild(clearBtn);
          footer.appendChild(closeBtn);
          footer.appendChild(startBtn);
        },
      });

      addFiles(initialFiles);
      if (initialFiles.length && startBtn && !startBtn.disabled) {
        setTimeout(() => startBtn.focus(), 20);
      }
    }

    async openEntry(entry) {
      if (entry.is_dir) {
        this.loadDirectory(entry.path);
        return;
      }

      if (entry.editable || entry.category === "text") {
        await this._openTextModal(entry);
        return;
      }

      if (entry.category === "image" && entry.previewable) {
        this._openImageModal(entry);
        return;
      }

      if (entry.category === "pdf") {
        this._openPdfModal(entry);
        return;
      }

      this.downloadSingle(entry);
    }

    downloadSingle(entry) {
      const u = new URL(this.config.endpoints.download, window.location.origin);
      u.searchParams.set("path", entry.path);
      const a = document.createElement("a");
      a.href = u.toString();
      a.download = entry.name;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }

    async downloadSelected(entries) {
      if (entries.length === 1 && !entries[0].is_dir) {
        this.downloadSingle(entries[0]);
        return;
      }
      try {
        const resp = await fetch(this.config.endpoints.zip, {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            [this.config.csrfHeaderName || "X-CSRFToken"]: this._csrfToken(),
          },
          body: JSON.stringify({ paths: entries.map((e) => e.path) }),
        });
        if (!resp.ok) {
          const errData = await resp.json().catch(() => ({}));
          throw new Error(errData.error || this.t("zipError"));
        }
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = entries.length === 1 ? entries[0].name + ".zip" : "files.zip";
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
      } catch (err) {
        this.toast(err.message, "error");
      }
    }

    // ------------------------------------------------------------------
    // Modals: Preview, Editor, Mkdir, New File, Rename, Transfer, Delete
    // ------------------------------------------------------------------
    _openModal({ title, large = false, guard = null, buildBody, buildFooter, buildHeaderActions }) {
      this.state.modalGuard = guard;
      this.el.modalDialog.className = "fb-modal-dialog" + (large ? " fb-modal-lg" : "");
      this.el.modalTitle.textContent = title;
      this.el.modalHeaderActions.innerHTML = "";
      this.el.modalBody.innerHTML = "";
      this.el.modalFooter.innerHTML = "";

      if (buildHeaderActions) buildHeaderActions(this.el.modalHeaderActions);
      if (buildBody) buildBody(this.el.modalBody);
      if (buildFooter) buildFooter(this.el.modalFooter);

      this.el.modal.hidden = false;
    }

    closeModal(force = false) {
      if (!force && this.state.modalGuard && !this.state.modalGuard()) {
        return;
      }
      this.state.modalGuard = null;
      this.state.editorDirty = false;
      this.el.modal.hidden = true;
      this.el.modalBody.innerHTML = "";
      this.el.modalFooter.innerHTML = "";
      this.el.modalHeaderActions.innerHTML = "";
    }

    _openImageModal(entry) {
      const url = new URL(this.config.endpoints.download, window.location.origin);
      url.searchParams.set("path", entry.path);
      url.searchParams.set("inline", "1");

      this._openModal({
        title: entry.name,
        large: true,
        buildBody: (body) => {
          const img = document.createElement("img");
          img.className = "fb-preview-img";
          img.src = url.toString();
          img.alt = entry.name;
          body.appendChild(img);
        },
        buildFooter: (footer) => {
          const info = document.createElement("span");
          info.className = "fb-status";
          info.textContent = formatBytes(entry.size);
          footer.appendChild(info);

          const dl = document.createElement("button");
          dl.type = "button";
          dl.className = "fb-btn fb-btn-primary";
          dl.textContent = this.t("download");
          dl.addEventListener("click", () => this.downloadSingle(entry));
          footer.appendChild(dl);
        },
      });
    }

    _openPdfModal(entry) {
      const url = new URL(this.config.endpoints.download, window.location.origin);
      url.searchParams.set("path", entry.path);
      url.searchParams.set("inline", "1");

      this._openModal({
        title: entry.name,
        large: true,
        buildBody: (body) => {
          const iframe = document.createElement("iframe");
          iframe.className = "fb-pdf-frame";
          iframe.src = url.toString();
          iframe.title = entry.name;
          body.appendChild(iframe);
        },
        buildFooter: (footer) => {
          const dl = document.createElement("button");
          dl.type = "button";
          dl.className = "fb-btn fb-btn-primary";
          dl.textContent = this.t("downloadPdf");
          dl.addEventListener("click", () => this.downloadSingle(entry));
          footer.appendChild(dl);
        },
      });
    }

    async _openTextModal(entry) {
      try {
        const data = await this._apiGet(this.config.endpoints.content, { path: entry.path });
        const fileData = data.entry;
        const canSave = !this.config.readOnly && fileData.editable;
        this.state.editorDirty = false;

        let textareaEl;
        let codeEditor;
        let dirtyBadge;

        const saveChanges = async () => {
          if (!canSave) return;
          try {
            await this._apiPostJson(this.config.endpoints.content, {
              action: "save",
              path: fileData.path,
              content: codeEditor ? codeEditor.getValue() : textareaEl.value,
            });
            this.state.editorDirty = false;
            if (dirtyBadge) dirtyBadge.hidden = true;
            this.toast(this.t("fileSaved"), "success");
            this.loadDirectory(this.state.currentPath, { pushHistory: false });
          } catch (err) {
            this.toast(err.message, "error");
          }
        };

        this._openModal({
          title: fileData.name,
          large: true,
          guard: () => {
            if (!this.state.editorDirty) return true;
            return window.confirm(this.t("unsavedConfirm"));
          },
          buildHeaderActions: (hdr) => {
            dirtyBadge = document.createElement("span");
            dirtyBadge.className = "fb-dirty-badge";
            dirtyBadge.textContent = this.t("unsavedBadge");
            dirtyBadge.hidden = true;
            hdr.appendChild(dirtyBadge);
          },
          buildBody: (body) => {
            textareaEl = document.createElement("textarea");
            textareaEl.className = "fb-code-editor";
            textareaEl.setAttribute("aria-label", fileData.name);
            textareaEl.spellcheck = false;
            textareaEl.readOnly = !canSave;
            textareaEl.value = fileData.content || "";
            textareaEl.addEventListener("input", () => {
              this.state.editorDirty = true;
              if (dirtyBadge) dirtyBadge.hidden = false;
            });
            textareaEl.addEventListener("keydown", (e) => {
              if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
                e.preventDefault();
                saveChanges();
              }
            });
            body.appendChild(textareaEl);
            if (window.CodeMirror) {
              codeEditor = window.CodeMirror.fromTextArea(textareaEl, {
                lineNumbers: true,
                lineWrapping: false,
                mode: editorMode(fileData.name),
                readOnly: !canSave ? "nocursor" : false,
                tabSize: 4,
                indentUnit: 4,
                extraKeys: {
                  "Ctrl-S": saveChanges,
                  "Cmd-S": saveChanges,
                },
              });
              codeEditor.on("change", () => {
                this.state.editorDirty = true;
                if (dirtyBadge) dirtyBadge.hidden = false;
              });
              window.setTimeout(() => codeEditor.refresh(), 0);
            }
          },
          buildFooter: (footer) => {
            const dl = document.createElement("button");
            dl.type = "button";
            dl.className = "fb-btn";
            dl.textContent = this.t("download");
            dl.addEventListener("click", () => this.downloadSingle(entry));
            footer.appendChild(dl);

            if (canSave) {
              const saveBtn = document.createElement("button");
              saveBtn.type = "button";
              saveBtn.className = "fb-btn fb-btn-primary";
              saveBtn.textContent = this.t("saveShortcut");
              saveBtn.addEventListener("click", saveChanges);
              footer.appendChild(saveBtn);
            }
          },
        });
      } catch (err) {
        this.toast(err.message, "error");
      }
    }

    promptMkdir() {
      this._openNameModal({
        title: this.t("newFolderTitle"),
        label: this.t("newFolderLabel"),
        initialValue: "",
        submitLabel: this.t("create"),
        onSubmit: async (name) => {
          await this._apiPostJson(this.config.endpoints.mkdir, {
            path: this.state.currentPath,
            name,
          });
          this.toast(this.t("folderCreated"), "success");
          await this.refreshAll();
        },
      });
    }

    promptNewFile() {
      this._openNameModal({
        title: this.t("newFileTitle"),
        label: this.t("newFileLabel"),
        initialValue: "",
        submitLabel: this.t("createAndOpen"),
        onSubmit: async (name) => {
          const data = await this._apiPostJson(this.config.endpoints.content, {
            action: "create",
            path: this.state.currentPath,
            name,
            content: "",
          });
          this.toast(this.t("fileCreated"), "success");
          await this.loadDirectory(this.state.currentPath, { pushHistory: false });
          if (data.entry.editable) {
            await this._openTextModal(data.entry);
          }
        },
      });
    }

    promptRename(entry) {
      this._openNameModal({
        title: this.t("renameTitle"),
        label: this.t("newNameLabel"),
        initialValue: entry.name,
        submitLabel: this.t("renameTitle"),
        onSubmit: async (newName) => {
          await this._apiPostJson(this.config.endpoints.rename, {
            path: entry.path,
            new_name: newName,
          });
          this.toast(this.t("itemRenamed"), "success");
          await this.refreshAll();
        },
      });
    }

    _openNameModal({ title, label, initialValue, submitLabel, onSubmit }) {
      let inputEl;
      const submit = async () => {
        const val = inputEl.value.trim();
        if (!val) return;
        try {
          this.closeModal(true);
          await onSubmit(val);
        } catch (err) {
          this.toast(err.message, "error");
        }
      };

      this._openModal({
        title,
        buildBody: (body) => {
          const field = document.createElement("div");
          field.className = "fb-field";
          const lbl = document.createElement("label");
          lbl.textContent = label;
          inputEl = document.createElement("input");
          inputEl.type = "text";
          inputEl.className = "fb-input";
          inputEl.value = initialValue;
          inputEl.addEventListener("keydown", (e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              submit();
            }
          });
          field.appendChild(lbl);
          field.appendChild(inputEl);
          body.appendChild(field);
          setTimeout(() => {
            inputEl.focus();
            inputEl.select();
          }, 20);
        },
        buildFooter: (footer) => {
          const cancelBtn = document.createElement("button");
          cancelBtn.type = "button";
          cancelBtn.className = "fb-btn";
          cancelBtn.textContent = this.t("cancel");
          cancelBtn.addEventListener("click", () => this.closeModal(true));

          const okBtn = document.createElement("button");
          okBtn.type = "button";
          okBtn.className = "fb-btn fb-btn-primary";
          okBtn.textContent = submitLabel;
          okBtn.addEventListener("click", submit);

          footer.appendChild(cancelBtn);
          footer.appendChild(okBtn);
        },
      });
    }

    async promptTransfer(entries, mode) {
      try {
        const treeData = await this._apiGet(this.config.endpoints.tree, { path: "", depth: 4 });
        let destination = this.state.currentPath;
        let conflictSelect;

        this._openModal({
          title: mode === "move" ? this.t("moveTitle") : this.t("copyTitle"),
          buildBody: (body) => {
            const info = document.createElement("p");
            info.textContent = this.t("selectDestination", { count: entries.length });
            body.appendChild(info);

            const picker = document.createElement("div");
            picker.className = "fb-folder-picker";

            const renderNodes = (nodes, depth) => {
              nodes.forEach((n) => {
                const row = document.createElement("div");
                row.className = "fb-tree-node" + (destination === n.path ? " is-active" : "");
                row.style.paddingLeft = 8 + depth * 16 + "px";
                row.appendChild(svgSpan("folder"));
                const lbl = document.createElement("span");
                lbl.className = "fb-tree-name";
                lbl.textContent = n.name;
                row.appendChild(lbl);
                row.addEventListener("click", () => {
                  destination = n.path;
                  picker.querySelectorAll(".fb-tree-node").forEach((el) => {
                    el.classList.remove("is-active");
                  });
                  row.classList.add("is-active");
                });
                picker.appendChild(row);
                if (n.children && n.children.length) {
                  renderNodes(n.children, depth + 1);
                }
              });
            };

            renderNodes(
              [{ name: this.config.rootLabel || "Root", path: "", children: treeData.nodes }],
              0
            );
            body.appendChild(picker);

            const field = document.createElement("div");
            field.className = "fb-field";
            field.style.marginTop = "12px";
            const lbl = document.createElement("label");
            lbl.textContent = this.t("ifExistsDestination");
            conflictSelect = document.createElement("select");
            conflictSelect.className = "fb-select";
            [
              ["fail", this.t("conflictFail")],
              ["rename", this.t("conflictRename")],
              ["overwrite", this.t("conflictOverwrite")],
            ].forEach(([val, text]) => {
              const opt = document.createElement("option");
              opt.value = val;
              opt.textContent = text;
              conflictSelect.appendChild(opt);
            });
            field.appendChild(lbl);
            field.appendChild(conflictSelect);
            body.appendChild(field);
          },
          buildFooter: (footer) => {
            const cancelBtn = document.createElement("button");
            cancelBtn.type = "button";
            cancelBtn.className = "fb-btn";
            cancelBtn.textContent = this.t("cancel");
            cancelBtn.addEventListener("click", () => this.closeModal(true));

            const okBtn = document.createElement("button");
            okBtn.type = "button";
            okBtn.className = "fb-btn fb-btn-primary";
            okBtn.textContent = mode === "move" ? this.t("moveHere") : this.t("copyHere");
            okBtn.addEventListener("click", async () => {
              try {
                await this._apiPostJson(this.config.endpoints.transfer, {
                  sources: entries.map((e) => e.path),
                  destination,
                  mode,
                  conflict: conflictSelect.value,
                });
                this.closeModal(true);
                this.toast(
                  mode === "move" ? this.t("itemsMoved") : this.t("itemsCopied"),
                  "success"
                );
                await this.refreshAll();
              } catch (err) {
                this.toast(err.message, "error");
              }
            });

            footer.appendChild(cancelBtn);
            footer.appendChild(okBtn);
          },
        });
      } catch (err) {
        this.toast(err.message, "error");
      }
    }

    promptDelete(entries) {
      this._openModal({
        title: this.t("confirmDeleteTitle"),
        buildBody: (body) => {
          const p = document.createElement("p");
          p.textContent = this.t("confirmDeletePrompt", { count: entries.length });
          body.appendChild(p);

          const ul = document.createElement("ul");
          entries.slice(0, 10).forEach((e) => {
            const li = document.createElement("li");
            li.textContent = e.name + (e.is_dir ? " (" + this.t("folderAndContents") + ")" : "");
            ul.appendChild(li);
          });
          if (entries.length > 10) {
            const more = document.createElement("li");
            more.textContent = this.t("andMoreItems", { count: entries.length - 10 });
            ul.appendChild(more);
          }
          body.appendChild(ul);
        },
        buildFooter: (footer) => {
          const cancelBtn = document.createElement("button");
          cancelBtn.type = "button";
          cancelBtn.className = "fb-btn";
          cancelBtn.textContent = this.t("cancel");
          cancelBtn.addEventListener("click", () => this.closeModal(true));

          const delBtn = document.createElement("button");
          delBtn.type = "button";
          delBtn.className = "fb-btn fb-btn-danger";
          delBtn.textContent = this.t("deletePermanently");
          delBtn.addEventListener("click", async () => {
            try {
              await this._apiPostJson(this.config.endpoints.delete, {
                paths: entries.map((e) => e.path),
              });
              this.closeModal(true);
              this.toast(this.t("deleteCompleted"), "success");
              await this.refreshAll();
            } catch (err) {
              this.toast(err.message, "error");
            }
          });

          footer.appendChild(cancelBtn);
          footer.appendChild(delBtn);
        },
      });
    }

    // ------------------------------------------------------------------
    // Toast notifications
    // ------------------------------------------------------------------
    toast(message, kind = "info") {
      const el = document.createElement("div");
      el.className = "fb-toast" + (kind === "error" ? " is-error" : kind === "success" ? " is-success" : "");
      el.textContent = message;
      this.el.toasts.appendChild(el);
      setTimeout(() => el.remove(), 3500);
    }
  }

  function initAll() {
    const configNode = document.getElementById("fb-config-data");
    if (!configNode) return;
    let config;
    try {
      config = JSON.parse(configNode.textContent);
    } catch (_) {
      return;
    }
    document.querySelectorAll("[data-fb-app]").forEach((rootEl) => {
      if (!rootEl._g3wFileManager) {
        rootEl._g3wFileManager = new G3WFileManager(rootEl, config);
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initAll);
  } else {
    initAll();
  }
})();
