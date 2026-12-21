"""Access control helpers and mixins for filemanager."""

from django.apps import apps
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, JsonResponse
from django.utils.translation import gettext as _

from .conf import get_permission_callable


def is_g3w_editor(user) -> bool:
    from usersmanage.configs import G3W_EDITOR1, G3W_EDITOR2

    return user.groups.filter(name__in=[G3W_EDITOR1, G3W_EDITOR2]).exists()


def is_g3w_mode() -> bool:
    configured = getattr(settings, "FILEMANAGER_G3W_MODE", None)
    if configured is not None:
        return bool(configured)
    return apps.is_installed("core") and apps.is_installed("usersmanage")


def is_staff_user(request: HttpRequest) -> bool:
    """Default permission policy: authenticated staff user."""
    user = getattr(request, "user", None)
    return bool(user and user.is_authenticated and user.is_staff)


def is_authenticated_user(request: HttpRequest) -> bool:
    """Alternative helper allowing any authenticated user."""
    user = getattr(request, "user", None)
    return bool(user and user.is_authenticated)


class FileManagerPermissionMixin:
    """Mixin enforcing authentication and FILEMANAGER_PERMISSION_CHECK."""

    is_api_view = False

    def check_filemanager_permission(self, request: HttpRequest) -> bool:
        """Evaluate the configured permission callback for the current request."""
        if is_g3w_mode():
            if not (request.user.is_superuser or is_g3w_editor(request.user)):
                return False
            if not hasattr(settings, "FILEMANAGER_PERMISSION_CHECK"):
                return True
        checker = get_permission_callable()
        return bool(checker(request))

    def dispatch(self, request: HttpRequest, *args, **kwargs):
        user = getattr(request, "user", None)
        if not (user and user.is_authenticated):
            if self.is_api_view:
                return JsonResponse(
                    {"ok": False, "error": _("Authentication required.")},
                    status=401,
                )
            return redirect_to_login(request.get_full_path())

        if not self.check_filemanager_permission(request):
            if self.is_api_view:
                return JsonResponse(
                    {"ok": False, "error": _("Permission denied.")},
                    status=403,
                )
            raise PermissionDenied(_("You do not have permission to access the file manager."))

        return super().dispatch(request, *args, **kwargs)
