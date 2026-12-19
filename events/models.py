from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Prefetch, Q
from django.utils import timezone


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class EventQuerySet(models.QuerySet):
    """
    Reusable, chainable query helpers for Event (Task 3).

    Because they live on the QuerySet, they can be chained:
        Event.objects.catalog().affordable_or_webdev().upcoming()
    """

    # --- basic building blocks ---------------------------------------------
    def active(self):
        return self.filter(is_active=True)

    def upcoming(self):
        return self.filter(start_date__gte=timezone.now())

    # --- N+1 fixes ----------------------------------------------------------
    def with_related(self):
        """
        select_related follows the FOREIGN KEYS (category, organizer) with a
        SQL JOIN, so category/organizer data arrives in the SAME query.
        Without it, every `event.category` / `event.organizer` access in a loop
        fires one extra query each  ->  1 + 2N queries (the N+1 problem).
        """
        return self.select_related("category", "organizer")

    def with_attendees(self):
        """
        prefetch_related handles the REVERSE relation (registrations -> users):
        one extra query for all registrations (+ their users via select_related)
        instead of one query per event.
        """
        return self.prefetch_related(
            Prefetch("registrations", queryset=Registration.objects.select_related("user"))
        )

    def catalog(self):
        """Active events + category + organizer in ONE query (the optimized catalog)."""
        return self.active().with_related()

    # --- Q object lookups ---------------------------------------------------
    def affordable_or_webdev(self, max_price=Decimal("50.00")):
        """price < $50.00  OR  category slug == 'webdev'   (Q object with |)"""
        return self.filter(Q(price__lt=max_price) | Q(category__slug="webdev"))

    # --- F expression lookups -----------------------------------------------
    def over_capacity(self):
        """registered_attendees > max_capacity  (compares two columns in the DB)"""
        return self.filter(registered_attendees__gt=F("max_capacity"))

    def available(self):
        """Events that still have free seats."""
        return self.filter(registered_attendees__lt=F("max_capacity"))


EventManager = models.Manager.from_queryset(EventQuerySet)


class Event(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    venue = models.CharField(max_length=200, blank=True)
    start_date = models.DateTimeField()
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    max_capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    # Denormalised counter, kept in sync with Registration rows using F()
    # expressions (race-condition safe). Lets us filter with F("max_capacity").
    registered_attendees = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="events")
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="organized_events"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = EventManager()

    class Meta:
        ordering = ["start_date"]
        indexes = [
            models.Index(fields=["is_active", "start_date"]),
            models.Index(fields=["price"]),
        ]

    def __str__(self):
        return self.title

    @property
    def spots_left(self):
        return max(self.max_capacity - self.registered_attendees, 0)

    @property
    def is_full(self):
        return self.registered_attendees >= self.max_capacity


class Registration(models.Model):
    """An attendee signing up for an event."""

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="registrations")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="registrations"
    )
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["registered_at"]
        constraints = [
            models.UniqueConstraint(fields=["event", "user"], name="unique_registration_per_event")
        ]

    def __str__(self):
        return f"{self.user} -> {self.event}"
