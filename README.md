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

Optionally set `FILEMANAGER_ROOT_PATH` to the data directory; it defaults to `DATASOURCE_PATH`. `FILEMANAGER_MAX_UPLOAD_N_FILES` defaults to 10.

Run `manage.py collectstatic` and `manage.py sitetree_resync_apps filemanager`.

**Compatibile with:**
[![g3w-admin version](https://img.shields.io/badge/g3w--admin-4.0-1EB300.svg?style=flat)](https://github.com/g3w-suite/g3w-admin/tree/v.4.0.x)
[![g3w-suite-docker version](https://img.shields.io/badge/g3w--suite--docker-4.0-1EB300.svg?style=flat)](https://github.com/g3w-suite/g3w-suite-docker/tree/v4.0.x)

---

**License:** MPL-2
