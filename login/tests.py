from urllib.parse import urlsplit

from django.core import mail
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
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

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_password_reset_flow_sends_link_and_updates_password(self):
        reset_response = self.client.post(
            reverse("password_reset"),
            {"email": self.user.email},
        )

        self.assertRedirects(reset_response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        reset_url = next(
            line for line in mail.outbox[0].body.splitlines() if "/signin/reset/" in line
        )
        reset_path = urlsplit(reset_url).path
        confirm_page = self.client.get(reset_path, follow=True)
        self.assertEqual(confirm_page.status_code, 200)
        self.assertTrue(confirm_page.context["validlink"])
        confirm_path = urlsplit(confirm_page.redirect_chain[-1][0]).path

        confirm_response = self.client.post(
            confirm_path,
            {
                "new_password1": "Unrelated-new-password-938!",
                "new_password2": "Unrelated-new-password-938!",
            },
        )

        self.assertRedirects(confirm_response, reverse("password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Unrelated-new-password-938!"))

    def test_password_reset_rejects_invalid_token(self):
        response = self.client.get(
            reverse(
                "password_reset_confirm",
                kwargs={
                    "uidb64": urlsafe_base64_encode(force_bytes(self.user.pk)),
                    "token": "invalid-token",
                },
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["validlink"])


class AdminAuthenticationTests(TestCase):
    def setUp(self):
        self.admin_user = get_user_model().objects.create_superuser(
            username="admin-moderator",
            email="admin-moderator@example.com",
            password="AdminPassword938!",
        )
        self.member = get_user_model().objects.create_user(
            username="regular-member",
            email="regular-member@example.com",
            password="MemberPassword938!",
        )

    def test_admin_login_accepts_username_or_email(self):
        for identifier in (
            self.admin_user.username,
            self.admin_user.email,
            self.admin_user.email.upper(),
        ):
            with self.subTest(identifier=identifier):
                self.client.logout()
                response = self.client.post(
                    reverse("admin:login"),
                    {
                        "username": identifier,
                        "password": "AdminPassword938!",
                        "next": reverse("admin:index"),
                    },
                )

                self.assertEqual(response.status_code, 302)
                self.assertEqual(response["Location"], reverse("admin:index"))

    def test_admin_login_rejects_non_staff_users(self):
        response = self.client.post(
            reverse("admin:login"),
            {
                "username": self.member.email,
                "password": "MemberPassword938!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_admin_login_rejects_ambiguous_email_addresses(self):
        user_model = get_user_model()
        user_model.objects.create_user(
            username="duplicate-email-member",
            email=self.admin_user.email,
            password="MemberPassword938!",
        )

        response = self.client.post(
            reverse("admin:login"),
            {
                "username": self.admin_user.email,
                "password": "AdminPassword938!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
