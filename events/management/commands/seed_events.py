"""Fill the database with demo data:  python manage.py seed_events"""
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from events.models import Category, Event, Registration

PASSWORD = "Pass12345!"

CATEGORIES = [
    ("Web Development", "webdev"),
    ("Data Science", "data-science"),
    ("Artificial Intelligence", "ai"),
    ("Mobile Development", "mobile"),
]

# title, category slug, price, max_capacity, number of registrations, is_active
EVENTS = [
    ("React Crash Course", "webdev", "120.00", 50, 10, True),       # webdev -> matches Q (slug)
    ("Django REST Masterclass", "webdev", "89.00", 40, 6, True),    # webdev -> matches Q (slug)
    ("Intro to Pandas", "data-science", "29.99", 30, 4, True),      # < $50   -> matches Q (price)
    ("Machine Learning Bootcamp", "ai", "199.00", 25, 3, True),     # neither
    ("Free AI Webinar", "ai", "0.00", 100, 8, True),                # < $50
    ("Flutter vs Swift", "mobile", "75.00", 20, 2, True),           # neither
    ("Sold-out Hackathon", "mobile", "45.00", 10, 12, True),        # registered > capacity (F demo)
    ("Cancelled Cloud Summit", "webdev", "10.00", 60, 0, False),    # inactive -> hidden from catalog
]


class Command(BaseCommand):
    help = "Create demo categories, users, events and registrations."

    @transaction.atomic
    def handle(self, *args, **options):
        categories = {}
        for name, slug in CATEGORIES:
            categories[slug], _ = Category.objects.get_or_create(slug=slug, defaults={"name": name})

        if not User.objects.filter(email="admin@eventhub.test").exists():
            User.objects.create_superuser(
                "admin@eventhub.test", "Admin12345!", first_name="Admin", last_name="User"
            )

        organizer, created = User.objects.get_or_create(
            email="organizer@eventhub.test",
            defaults={"first_name": "Olivia", "last_name": "Organizer", "is_organizer": True},
        )
        if created:
            organizer.set_password(PASSWORD)
            organizer.save()

        attendees = []
        for i in range(1, 13):
            user, created = User.objects.get_or_create(
                email=f"attendee{i}@eventhub.test",
                defaults={"first_name": f"Attendee{i}", "last_name": "Demo"},
            )
            if created:
                user.set_password(PASSWORD)
                user.save()
            attendees.append(user)

        now = timezone.now()
        new_events = 0
        for index, (title, slug, price, cap, regs, active) in enumerate(EVENTS, start=1):
            event, created = Event.objects.get_or_create(
                title=title,
                defaults={
                    "description": f"{title} - demo event for the EventHub API.",
                    "venue": "Main Hall" if index % 2 else "Online",
                    "start_date": now + timedelta(days=7 * index),
                    "price": Decimal(price),
                    "max_capacity": cap,
                    "is_active": active,
                    "category": categories[slug],
                    "organizer": organizer,
                },
            )
            if created:
                new_events += 1
                Registration.objects.bulk_create(
                    [Registration(event=event, user=u) for u in attendees[:regs]]
                )
                event.registered_attendees = regs
                event.save(update_fields=["registered_attendees"])

        self.stdout.write(self.style.SUCCESS(f"Seed complete ({new_events} new events)."))
        self.stdout.write(f"  organizer login : organizer@eventhub.test / {PASSWORD}")
        self.stdout.write(f"  attendee login  : attendee1@eventhub.test / {PASSWORD}")
        self.stdout.write("  admin login     : admin@eventhub.test / Admin12345!")
