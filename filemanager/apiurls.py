"""Compatibility route for G3W-ADMIN."""

from django.urls import path

from .views import LegacyReadFolderView

urlpatterns = [
    path("api/files/", LegacyReadFolderView.as_view(), name="filemanager-logic"),
]
