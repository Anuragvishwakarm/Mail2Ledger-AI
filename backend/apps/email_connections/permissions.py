from rest_framework.permissions import BasePermission


class IsConnectionOwner(BasePermission):
    """Second guard after queryset filtering: the object must belong to the caller."""

    def has_object_permission(self, request, view, obj):
        return obj.user_id == request.user.id
