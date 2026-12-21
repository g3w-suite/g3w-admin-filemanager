# G3W-ADMIN-FILEMANAGER

[![PyPI version](https://img.shields.io/pypi/v/g3w-admin-filemanager)](https://pypi.org/project/g3w-admin-filemanager/)

File management for G3W-SUITE.

## Installation

Install it from PyPI:

```sh
pip install g3w-admin-filemanager
```

Add `filemanager` to `G3WADMIN_LOCAL_MORE_APPS` in `local_settings.py`:

```python
G3WADMIN_LOCAL_MORE_APPS = [
    ...
    'filemanager',
    ...
]
```

Optionally set `FILEMANAGER_ROOT_PATH` to the data directory; it defaults to `DATASOURCE_PATH`.

Run `manage.py collectstatic` and `manage.py sitetree_resync_apps filemanager`.

The file manager includes a graphical browser with a folder tree, grid and list
views, search, uploads, text editing, previews, downloads, archive extraction,
and file operations. Editors are restricted to their username directory;
superusers without an editor role can access the root. The previous RichFilemanager
interface and API have been replaced. For compatibility with G3W-ADMIN,
`filemanager-logic` supports `readfolder` and returns entry IDs; other legacy
operations and metadata are not supported. Other integrations must migrate to
the new `filemanager-api-*` endpoints.

The browser accepts these optional settings:

| Setting | Default | Description |
|---|---|---|
| `FILEMANAGER_ROOT_PATH` | `DATASOURCE_PATH` | Root directory |
| `FILEMANAGER_PERMISSION_CHECK` | superuser or editor | Callable or dotted path for additional access restrictions |
| `FILEMANAGER_READ_ONLY` | `False` | Disable write operations |
| `FILEMANAGER_MAX_UPLOAD_SIZE` | 50 MB | Maximum size per uploaded file, in bytes |
| `FILEMANAGER_MAX_EDIT_SIZE` | 2 MB | Maximum editable text file size, in bytes |
| `FILEMANAGER_ALLOWED_EXTENSIONS` | `None` | Allowed upload extensions |
| `FILEMANAGER_BLOCKED_EXTENSIONS` | empty | Blocked upload extensions |
| `FILEMANAGER_EDITABLE_EXTENSIONS` | text/code extensions | Editable file extensions |
| `FILEMANAGER_HIDDEN_PATTERNS` | `[".*", "__pycache__"]` | Glob patterns excluded from access |
| `FILEMANAGER_ZIP_MAX_FILES` | `500` | Maximum files in ZIP downloads or entries in archive extraction |
| `FILEMANAGER_ZIP_MAX_SIZE` | 200 MB | Maximum uncompressed archive size, in bytes |
| `FILEMANAGER_ROOT_LABEL` | `"Root"` | Root label |
| `FILEMANAGER_BASE_TEMPLATE` | automatically detected | Template to extend |
| `FILEMANAGER_STORAGE` | filesystem storage | Django storage instance or dotted path; not supported for editor isolation |
| `FILEMANAGER_G3W_MODE` | automatically detected | Override G3W role checks for standalone or test use |

`FILEMANAGER_MAX_UPLOAD_N_FILES` is no longer used.

To avoid data loss, overwriting existing files or folders is supported only with
filesystem-backed storage. Other storage backends reject overwrite operations.
Local non-overwriting uploads, archive extraction and multiple transfers require
a filesystem that supports hard links. If extraction rollback fails, backups remain in a hidden
`.fb-extract-backup-*` directory for an administrator to recover.
Archive entries with Windows drive prefixes or paths outside the extraction directory
are rejected on all platforms.
ZIP downloads preserve empty directories. Copies of folders preserve symbolic
links without following them; links outside the configured root remain inaccessible.
Multiple transfers are unavailable on non-filesystem storage. Filesystem
transfers stage copies, so they require additional disk space. On an I/O failure
the plugin attempts to restore all entries; if rollback fails, hidden
`.fb-transfer-*` and `.fb-transfer-source-*` directories retain recovery data
and their paths are logged. A cleanup error after a completed transfer is
reported separately so it is not mistaken for a failed transfer.
This does not guarantee atomicity after process interruption or concurrent
changes by other processes.

### Tests

The scenarios in `filemanager/tests/features` describe the expected behavior.
Install the test dependencies and run the backend scenarios with:

```sh
pip install -r requirements_test.txt
python -m django behave filemanager/tests --settings=filemanager.tests.settings --noinput --tags="not @browser"
```

Run the browser scenarios with Playwright:

```sh
python -m playwright install chromium
python -m behave filemanager/tests/features --tags=browser -D browser=chromium
```

**Compatibile with:**
[![g3w-admin version](https://img.shields.io/badge/g3w--admin-4.0-1EB300.svg?style=flat)](https://github.com/g3w-suite/g3w-admin/tree/v.4.0.x)
[![g3w-suite-docker version](https://img.shields.io/badge/g3w--suite--docker-4.0-1EB300.svg?style=flat)](https://github.com/g3w-suite/g3w-suite-docker/tree/v4.0.x)

---

**License:** MPL-2
