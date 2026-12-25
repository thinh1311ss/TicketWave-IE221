from rest_framework.permissions import BasePermission, SAFE_METHODS
from apps.users.models import User


Role = User.Role


def is_admin_user(user):
    return bool(user and user.is_authenticated and (user.role == Role.ADMIN or user.is_superuser))


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return is_admin_user(request.user)


class IsOrganizer(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(is_admin_user(u) or (u and u.is_authenticated and u.role == Role.ORGANIZER))


class IsCustomer(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.role == Role.CUSTOMER)


class IsAdminOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return is_admin_user(request.user)


class IsOrganizerOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        u = request.user
        return bool(is_admin_user(u) or (u and u.is_authenticated and u.role == Role.ORGANIZER))


class IsOwnerOrAdmin(BasePermission):
    def has_object_permission(self, request, view, obj):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        if is_admin_user(u):
            return True
        owner = getattr(obj, 'user_id', None)
        return owner is not None and owner == u.id


class IsOwnerOrAdminOrReadOnly(BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        u = request.user
        if not (u and u.is_authenticated):
            return False
        if is_admin_user(u):
            return True
        event = obj if hasattr(obj, 'organizer_id') else getattr(obj, 'event', None)
        return (event is not None) and (event.organizer_id == u.id)
