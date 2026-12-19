from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import Category, Event

User = get_user_model()


def make_event(organizer, category, **kwargs):
    data = {
        "title": "Sample Event",
        "start_date": timezone.now() + timedelta(days=5),
        "price": Decimal("20.00"),
        "max_capacity": 10,
        "category": category,
        "organizer": organizer,
    }
    data.update(kwargs)
    return Event.objects.create(**data)


class BaseEventTestCase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.webdev = Category.objects.create(name="Web Development", slug="webdev")
        cls.ai = Category.objects.create(name="AI", slug="ai")
        cls.organizer = User.objects.create_user("org@example.com", "StrongPass123!", is_organizer=True)
        cls.other_organizer = User.objects.create_user("org2@example.com", "StrongPass123!", is_organizer=True)
        cls.attendee = User.objects.create_user("att@example.com", "StrongPass123!")

    def login(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def payload(self, **overrides):
        data = {
            "title": "New Event",
            "description": "desc",
            "venue": "Hall A",
            "start_date": (timezone.now() + timedelta(days=10)).isoformat(),
            "price": "25.00",
            "max_capacity": 30,
            "category_id": self.webdev.id,
        }
        data.update(overrides)
        return data


class QuerySetTests(BaseEventTestCase):
    """Task 3: ORM tuning, Q objects and F expressions."""

    def test_catalog_uses_a_single_query(self):
        for i in range(5):
            make_event(self.organizer, self.webdev, title=f"E{i}")
        with self.assertNumQueries(1):
            rows = [(e.category.name, e.organizer.email) for e in Event.objects.catalog()]
        self.assertEqual(len(rows), 5)

    def test_catalog_hides_inactive_events(self):
        make_event(self.organizer, self.webdev, title="Visible")
        make_event(self.organizer, self.webdev, title="Hidden", is_active=False)
        self.assertEqual([e.title for e in Event.objects.catalog()], ["Visible"])

    def test_q_object_price_or_webdev(self):
        cheap = make_event(self.organizer, self.ai, title="Cheap", price=Decimal("49.99"))
        webdev = make_event(self.organizer, self.webdev, title="Webdev", price=Decimal("300.00"))
        make_event(self.organizer, self.ai, title="Neither", price=Decimal("50.00"))
        result = set(Event.objects.affordable_or_webdev())
        self.assertEqual(result, {cheap, webdev})

    def test_f_expression_over_capacity(self):
        over = make_event(self.organizer, self.ai, title="Over", max_capacity=5, registered_attendees=8)
        make_event(self.organizer, self.ai, title="Exact", max_capacity=5, registered_attendees=5)
        make_event(self.organizer, self.ai, title="Under", max_capacity=5, registered_attendees=1)
        self.assertEqual(list(Event.objects.over_capacity()), [over])


class EventCrudApiTests(BaseEventTestCase):
    def test_list_is_public_and_200(self):
        make_event(self.organizer, self.webdev)
        res = self.client.get("/api/events/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["category"]["slug"], "webdev")

    def test_create_as_organizer_is_201(self):
        self.login(self.organizer)
        res = self.client.post("/api/events/", self.payload(), format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["organizer"]["email"], "org@example.com")

    def test_create_without_token_is_401(self):
        res = self.client.post("/api/events/", self.payload(), format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_create_as_regular_attendee_is_403(self):
        self.login(self.attendee)
        res = self.client.post("/api/events/", self.payload(), format="json")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_with_invalid_data_is_400(self):
        self.login(self.organizer)
        res = self.client.post("/api/events/", self.payload(price="-5", max_capacity=0), format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("price", res.data)
        self.assertIn("max_capacity", res.data)

    def test_create_with_past_date_is_400(self):
        self.login(self.organizer)
        past = (timezone.now() - timedelta(days=1)).isoformat()
        res = self.client.post("/api/events/", self.payload(start_date=past), format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_with_unknown_category_is_400(self):
        self.login(self.organizer)
        res = self.client.post("/api/events/", self.payload(category_id=9999), format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_retrieve_200_and_404(self):
        event = make_event(self.organizer, self.webdev)
        self.assertEqual(self.client.get(f"/api/events/{event.id}/").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get("/api/events/99999/").status_code, status.HTTP_404_NOT_FOUND)

    def test_put_and_patch_by_owner_are_200(self):
        event = make_event(self.organizer, self.webdev)
        self.login(self.organizer)
        res = self.client.put(f"/api/events/{event.id}/", self.payload(title="Renamed"), format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["title"], "Renamed")
        res = self.client.patch(f"/api/events/{event.id}/", {"price": "10.00"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["price"], "10.00")

    def test_update_by_another_organizer_is_403(self):
        event = make_event(self.organizer, self.webdev)
        self.login(self.other_organizer)
        res = self.client.patch(f"/api/events/{event.id}/", {"title": "Hacked"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_delete_is_204_then_404(self):
        event = make_event(self.organizer, self.webdev)
        self.login(self.organizer)
        self.assertEqual(self.client.delete(f"/api/events/{event.id}/").status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self.client.get(f"/api/events/{event.id}/").status_code, status.HTTP_404_NOT_FOUND)

    def test_filters(self):
        make_event(self.organizer, self.webdev, title="Cheap web", price=Decimal("10.00"))
        make_event(self.organizer, self.ai, title="Pricey AI", price=Decimal("200.00"))
        res = self.client.get("/api/events/?category=ai")
        self.assertEqual([e["title"] for e in res.data["results"]], ["Pricey AI"])
        res = self.client.get("/api/events/?max_price=50")
        self.assertEqual([e["title"] for e in res.data["results"]], ["Cheap web"])
        res = self.client.get("/api/events/?search=pricey")
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(self.client.get("/api/events/?max_price=abc").status_code, status.HTTP_400_BAD_REQUEST)

    def test_affordable_and_over_capacity_endpoints(self):
        make_event(self.organizer, self.ai, title="Cheap", price=Decimal("5.00"))
        make_event(self.organizer, self.ai, title="Pricey", price=Decimal("500.00"))
        make_event(self.organizer, self.ai, title="Over", price=Decimal("500.00"), max_capacity=2, registered_attendees=3)
        res = self.client.get("/api/events/affordable/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual([e["title"] for e in res.data["results"]], ["Cheap"])
        res = self.client.get("/api/events/over-capacity/")
        self.assertEqual([e["title"] for e in res.data["results"]], ["Over"])


class RegistrationApiTests(BaseEventTestCase):
    def test_register_unregister_flow(self):
        event = make_event(self.organizer, self.webdev, max_capacity=2)
        self.login(self.attendee)

        res = self.client.post(f"/api/events/{event.id}/register/")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        event.refresh_from_db()
        self.assertEqual(event.registered_attendees, 1)

        # registering twice -> 400
        self.assertEqual(self.client.post(f"/api/events/{event.id}/register/").status_code, status.HTTP_400_BAD_REQUEST)

        res = self.client.delete(f"/api/events/{event.id}/unregister/")
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        event.refresh_from_db()
        self.assertEqual(event.registered_attendees, 0)

        # not registered any more -> 404
        self.assertEqual(self.client.delete(f"/api/events/{event.id}/unregister/").status_code, status.HTTP_404_NOT_FOUND)

    def test_full_event_rejects_registration_with_400(self):
        event = make_event(self.organizer, self.webdev, max_capacity=1, registered_attendees=1)
        self.login(self.attendee)
        self.assertEqual(self.client.post(f"/api/events/{event.id}/register/").status_code, status.HTTP_400_BAD_REQUEST)

    def test_attendee_list_is_organizer_only(self):
        event = make_event(self.organizer, self.webdev)
        self.login(self.attendee)
        self.client.post(f"/api/events/{event.id}/register/")
        self.assertEqual(self.client.get(f"/api/events/{event.id}/attendees/").status_code, status.HTTP_403_FORBIDDEN)
        self.login(self.organizer)
        res = self.client.get(f"/api/events/{event.id}/attendees/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data), 1)
