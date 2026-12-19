from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

User = get_user_model()


class CustomUserModelTests(APITestCase):
    def test_create_user_uses_email_and_lowercases_it(self):
        user = User.objects.create_user("Test@Example.COM", "StrongPass123!")
        self.assertEqual(user.email, "test@example.com")
        self.assertTrue(user.check_password("StrongPass123!"))
        self.assertFalse(user.is_staff)

    def test_create_user_requires_email(self):
        with self.assertRaises(ValueError):
            User.objects.create_user("", "StrongPass123!")

    def test_create_superuser(self):
        admin = User.objects.create_superuser("root@example.com", "StrongPass123!")
        self.assertTrue(admin.is_staff and admin.is_superuser)

    def test_user_has_no_username_field(self):
        self.assertEqual(User.USERNAME_FIELD, "email")
        self.assertIsNone(User.username)


class AuthApiTests(APITestCase):
    def test_register_returns_201_and_token(self):
        res = self.client.post(
            "/api/auth/register/",
            {"email": "new@example.com", "password": "StrongPass123!", "first_name": "N", "last_name": "U"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertIn("token", res.data)
        self.assertNotIn("password", res.data["user"])

    def test_register_duplicate_email_is_400(self):
        User.objects.create_user("dup@example.com", "StrongPass123!")
        res = self.client.post(
            "/api/auth/register/", {"email": "DUP@example.com", "password": "StrongPass123!"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_weak_password_is_400(self):
        res = self.client.post("/api/auth/register/", {"email": "a@example.com", "password": "123"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_with_email_returns_200(self):
        User.objects.create_user("login@example.com", "StrongPass123!")
        res = self.client.post(
            "/api/auth/login/", {"email": "login@example.com", "password": "StrongPass123!"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("token", res.data)

    def test_login_wrong_password_is_400(self):
        User.objects.create_user("login@example.com", "StrongPass123!")
        res = self.client.post("/api/auth/login/", {"email": "login@example.com", "password": "nope"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_me_requires_token(self):
        self.assertEqual(self.client.get("/api/auth/me/").status_code, status.HTTP_401_UNAUTHORIZED)
