# -*- coding: utf-8 -*-
from __future__ import unicode_literals

from django.apps import AppConfig, apps


class FilemanagerConfig(AppConfig):
    name = 'filemanager'

    def ready(self):
        if apps.is_installed('usersmanage'):
            import filemanager.receivers

