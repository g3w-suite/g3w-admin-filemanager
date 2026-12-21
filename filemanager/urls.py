"""URL configuration for the file manager browser."""

from django.apps import apps
from django.urls import path

from .views import (
    ApiContentView,
    ApiDeleteView,
    ApiDownloadView,
    ApiExtractView,
    ApiListView,
    ApiMkdirView,
    ApiRenameView,
    ApiTransferView,
    ApiTreeView,
    ApiUploadView,
    ApiZipView,
    FileManagerView,
)

if apps.is_installed("core"):
    from base.urls import G3W_SITETREE_I18N_ALIAS

    if "filemanager_sidebar_right" not in G3W_SITETREE_I18N_ALIAS:
        G3W_SITETREE_I18N_ALIAS.append("filemanager_sidebar_right")

urlpatterns = [
    path("", FileManagerView.as_view(), name="filemanager-home"),
    path("api/list/", ApiListView.as_view(), name="filemanager-api-list"),
    path("api/tree/", ApiTreeView.as_view(), name="filemanager-api-tree"),
    path("api/mkdir/", ApiMkdirView.as_view(), name="filemanager-api-mkdir"),
    path("api/upload/", ApiUploadView.as_view(), name="filemanager-api-upload"),
    path("api/rename/", ApiRenameView.as_view(), name="filemanager-api-rename"),
    path("api/transfer/", ApiTransferView.as_view(), name="filemanager-api-transfer"),
    path("api/delete/", ApiDeleteView.as_view(), name="filemanager-api-delete"),
    path("api/content/", ApiContentView.as_view(), name="filemanager-api-content"),
    path("api/download/", ApiDownloadView.as_view(), name="filemanager-api-download"),
    path("api/zip/", ApiZipView.as_view(), name="filemanager-api-zip"),
    path("api/extract/", ApiExtractView.as_view(), name="filemanager-api-extract"),
]
