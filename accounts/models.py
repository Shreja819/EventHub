from django.contrib.auth.models import AbstractUser
from django.db import models

from .managers import UserManager


class User(AbstractUser):
    """Custom user: the email address is the unique login identifier."""

    username = None  # remove the legacy username column
    email = models.EmailField("email address", unique=True)
    bio = models.TextField(blank=True)
    is_organizer = models.BooleanField(
        default=False,
        help_text="Organizers are allowed to create and manage events.",
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]  # asked by createsuperuser

    objects = UserManager()

    class Meta:
        ordering = ["email"]

    def __str__(self):
        return self.email
