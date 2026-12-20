from rest_framework.permissions import BasePermission, SAFE_METHODS
from apps.users.models import User


Role = User.Role

class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.role == Role.ADMIN)

class IsOrganizer(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.role in (Role.ORGANIZER , Role.ADMIN))

class IsCustomer(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.role == Role.CUSTOMER)

class IsAdminOrReadOnly(BasePermission):
    def has_permission(self,request,view):
        if request.method in SAFE_METHODS:
            return True
        u = request.user
        return bool(u and u.is_authenticated and u.role == Role.ADMIN)

class IsOrganizerOrReadOnly(BasePermission):
    def has_permission(self,request,view):
        if request.method in SAFE_METHODS:
            return True
        u = request.user
        return bool(u and u.is_authenticated and u.role in (Role.ORGANIZER, Role.ADMIN))

class IsOwnerOrAdmin(BasePermission):
    def has_object_permission(self,request,view,obj):
        u = request.user
        if (u.role == Role.ADMIN):
            return True
        owner = getattr(obj,'user_id',None)
        return owner == u.id

class IsOwnerOrAdminOrReadOnly(BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        u = request.user
        if (u.role == Role.ADMIN):
            return True
        event = obj if hasattr(obj,'organizer_id') else getattr(obj,'event',None)
        return (event is not None) and (event.organizer_id == u.id)
