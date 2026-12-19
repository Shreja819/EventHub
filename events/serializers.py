from django.utils import timezone
from rest_framework import serializers

from accounts.models import User

from .models import Category, Event, Registration


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "slug")


class OrganizerSerializer(serializers.ModelSerializer):
    """Small, safe summary of a user (no password, no staff flags)."""

    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "email", "full_name")

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.email


class EventSerializer(serializers.ModelSerializer):
    # Read: nested objects (already loaded by select_related -> no extra queries)
    category = CategorySerializer(read_only=True)
    organizer = OrganizerSerializer(read_only=True)
    # Write: client sends only the category id
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(), source="category", write_only=True
    )
    spots_left = serializers.IntegerField(read_only=True)
    is_full = serializers.BooleanField(read_only=True)

    class Meta:
        model = Event
        fields = (
            "id",
            "title",
            "description",
            "venue",
            "start_date",
            "price",
            "max_capacity",
            "registered_attendees",
            "spots_left",
            "is_full",
            "is_active",
            "category",
            "category_id",
            "organizer",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "registered_attendees", "created_at", "updated_at")

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Price cannot be negative.")
        return value

    def validate_max_capacity(self, value):
        if value < 1:
            raise serializers.ValidationError("Capacity must be at least 1.")
        return value

    def validate_start_date(self, value):
        # Only enforce "in the future" when creating, so old events can still be edited.
        if self.instance is None and value <= timezone.now():
            raise serializers.ValidationError("Start date must be in the future.")
        return value

    def validate(self, attrs):
        # Do not allow lowering capacity below the people already registered.
        if self.instance is not None and "max_capacity" in attrs:
            if attrs["max_capacity"] < self.instance.registered_attendees:
                raise serializers.ValidationError(
                    {"max_capacity": "Capacity cannot be lower than the number of registered attendees."}
                )
        return attrs


class RegistrationSerializer(serializers.ModelSerializer):
    user = OrganizerSerializer(read_only=True)

    class Meta:
        model = Registration
        fields = ("id", "event", "user", "registered_at")
        read_only_fields = fields
