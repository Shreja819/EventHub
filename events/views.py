from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F
from rest_framework import filters, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .models import Category, Event, Registration
from .permissions import IsOrganizerOrReadOnly
from .serializers import CategorySerializer, EventSerializer, RegistrationSerializer


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/categories/ and /api/categories/<id>/  (managed in the admin site)."""

    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    pagination_class = None  # small lookup table -> plain list


class EventViewSet(viewsets.ModelViewSet):
    """
    Full CRUD for events.

        GET    /api/events/                 200  list (paginated, filterable)
        POST   /api/events/                 201  create          (organizer only)
        GET    /api/events/{id}/            200 / 404
        PUT    /api/events/{id}/            200 / 400 / 404      (owner only)
        PATCH  /api/events/{id}/            200 / 400 / 404      (owner only)
        DELETE /api/events/{id}/            204 / 404            (owner only)

    Extra endpoints:
        GET    /api/events/affordable/      price < $50 OR category 'webdev'  (Q object)
        GET    /api/events/over-capacity/   registered_attendees > max_capacity (F expression)
        POST   /api/events/{id}/register/   201 / 400
        DELETE /api/events/{id}/unregister/ 204 / 404
        GET    /api/events/{id}/attendees/  200 (organizer only)

    List filters (query string):
        ?category=<slug>  ?min_price=  ?max_price=  ?organizer=<id>
        ?upcoming=true    ?available=true  ?search=<text>  ?ordering=price|-start_date
    """

    serializer_class = EventSerializer
    permission_classes = [IsOrganizerOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["title", "description", "venue", "category__name"]
    ordering_fields = ["start_date", "price", "title", "created_at"]
    ordering = ["start_date"]

    # ------------------------------------------------------------------ queryset
    def get_queryset(self):
        if self.action in ("update", "partial_update", "destroy"):
            # Organizers must be able to reach inactive events to re-activate/delete them.
            qs = Event.objects.with_related()
        else:
            # Task 3: ONE optimized query (select_related) for the public catalog.
            qs = Event.objects.catalog()
        if self.action == "list":
            qs = self._apply_filters(qs)
        return qs

    def _decimal_param(self, name):
        raw = self.request.query_params.get(name)
        if raw in (None, ""):
            return None
        try:
            value = Decimal(raw)
        except InvalidOperation:
            raise ValidationError({name: "Must be a valid number."})
        if not value.is_finite():
            raise ValidationError({name: "Must be a valid number."})
        return value

    def _apply_filters(self, qs):
        params = self.request.query_params

        category = params.get("category")
        if category:
            qs = qs.filter(category__slug=category)

        min_price = self._decimal_param("min_price")
        if min_price is not None:
            qs = qs.filter(price__gte=min_price)

        max_price = self._decimal_param("max_price")
        if max_price is not None:
            qs = qs.filter(price__lte=max_price)

        organizer = params.get("organizer")
        if organizer:
            if not organizer.isdigit():
                raise ValidationError({"organizer": "Must be a numeric user id."})
            qs = qs.filter(organizer_id=int(organizer))

        if params.get("upcoming", "").lower() == "true":
            qs = qs.upcoming()
        if params.get("available", "").lower() == "true":
            qs = qs.available()  # F expression: registered < max_capacity
        return qs

    def perform_create(self, serializer):
        # The organizer is ALWAYS the logged-in user - never trusted from the request body.
        serializer.save(organizer=self.request.user)

    def _paginated_response(self, queryset):
        queryset = self.filter_queryset(queryset)
        page = self.paginate_queryset(queryset)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(queryset, many=True).data)

    # ------------------------------------------------------- Task 3 endpoints
    @action(detail=False, methods=["get"], url_path="affordable")
    def affordable(self, request):
        """Events where price < $50.00 OR category slug is 'webdev' (Q objects)."""
        max_price = self._decimal_param("max_price")
        qs = Event.objects.catalog()
        qs = qs.affordable_or_webdev(max_price) if max_price is not None else qs.affordable_or_webdev()
        return self._paginated_response(qs)

    @action(detail=False, methods=["get"], url_path="over-capacity")
    def over_capacity(self, request):
        """Events where registered_attendees > max_capacity (F expressions)."""
        return self._paginated_response(Event.objects.with_related().over_capacity())

    # ----------------------------------------------------- registration endpoints
    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def register(self, request, pk=None):
        self.get_object()  # 404 if missing/inactive
        with transaction.atomic():
            # Lock the row so two simultaneous requests cannot take the last seat.
            event = Event.objects.select_for_update().get(pk=pk)
            if event.is_full:
                return Response({"detail": "This event is fully booked."}, status=status.HTTP_400_BAD_REQUEST)
            registration, created = Registration.objects.get_or_create(event=event, user=request.user)
            if not created:
                return Response(
                    {"detail": "You are already registered for this event."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            Event.objects.filter(pk=event.pk).update(registered_attendees=F("registered_attendees") + 1)
        return Response(RegistrationSerializer(registration).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], permission_classes=[permissions.IsAuthenticated])
    def unregister(self, request, pk=None):
        self.get_object()
        with transaction.atomic():
            deleted, _ = Registration.objects.filter(event_id=pk, user=request.user).delete()
            if not deleted:
                return Response(
                    {"detail": "You are not registered for this event."}, status=status.HTTP_404_NOT_FOUND
                )
            Event.objects.filter(pk=pk).update(registered_attendees=F("registered_attendees") - 1)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def attendees(self, request, pk=None):
        """Attendee list - organizer/staff only. One query with select_related('user')."""
        event = self.get_object()
        if event.organizer_id != request.user.id and not request.user.is_staff:
            return Response(
                {"detail": "Only the organizer can view the attendee list."}, status=status.HTTP_403_FORBIDDEN
            )
        regs = Registration.objects.filter(event=event).select_related("user")
        return Response(RegistrationSerializer(regs, many=True).data)
