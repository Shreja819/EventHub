from rest_framework import permissions


class IsOrganizerOrReadOnly(permissions.BasePermission):
    """
    - Anyone can read (GET/HEAD/OPTIONS).
    - Only organizers (or staff) can create events.
    - Only the event's own organizer (or staff) can edit / delete it.
    """

    message = "Only organizers can create or modify events."

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        user = request.user
        return bool(user and user.is_authenticated and (user.is_organizer or user.is_staff))

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.organizer_id == request.user.id or request.user.is_staff
