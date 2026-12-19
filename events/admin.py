from django.contrib import admin

from .models import Category, Event, Registration


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "organizer", "price", "registered_attendees", "max_capacity", "is_active")
    list_filter = ("is_active", "category")
    search_fields = ("title", "description")
    list_select_related = ("category", "organizer")  # avoids N+1 in the admin list too


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ("event", "user", "registered_at")
    list_select_related = ("event", "user")
