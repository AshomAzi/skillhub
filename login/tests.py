from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse


class LoginTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="taylorm",
            email="taylor@example.com",
            password="UserPassword123!",
            first_name="Taylor",
            last_name="Morgan",
        )

    def test_login_with_email_redirects_to_home_with_member_navigation(self):
        response = self.client.post(reverse("login"), {
            "email": "TAYLOR@example.com",
            "password": "UserPassword123!",
            "remember": "on",
        })

        self.assertRedirects(response, reverse("home"))
        home_response = self.client.get(reverse("home"))
        self.assertContains(home_response, "Member navigation")
        self.assertContains(home_response, "Taylor Morgan")
        self.assertNotContains(home_response, 'id="primary-navigation"')

    def test_login_with_incorrect_password_shows_error(self):
        response = self.client.post(reverse("login"), {
            "email": self.user.email,
            "password": "wrong-password",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Email or password is incorrect.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_unchecked_remember_me_uses_browser_session_expiry(self):
        self.client.post(reverse("login"), {
            "email": self.user.email,
            "password": "UserPassword123!",
        })

        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_logout_clears_authenticated_session(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("logout"))

        self.assertRedirects(response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)
