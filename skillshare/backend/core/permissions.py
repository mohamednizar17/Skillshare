from rest_framework.permissions import BasePermission


class ActiveAccount(BasePermission):
    """Require authentication and block suspended non-staff accounts."""

    message = "This account is suspended. Contact platform staff for assistance."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_staff:
            return True
        profile = getattr(user, "profile", None)
        return not profile or not profile.is_suspended
