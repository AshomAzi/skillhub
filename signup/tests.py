from django.test import TestCase
from django.contrib.auth import get_user_model


class SignupTests(TestCase):
    def setUp(self):
        self.form_data = {
            "firstname": "Taylor",
            "lastname": "Morgan",
            "username": "taylorm",
            "email": "taylor@example.com",
            "password": "Jx!9qW#2vLm8",
            "confirm_password": "Jx!9qW#2vLm8",
            "terms": "on",
        }

    def test_successful_signup_creates_user_and_redirects_to_login(self):
        response = self.client.post("/signup/", self.form_data)

        self.assertRedirects(response, "/signin/")
        user = get_user_model().objects.get(username="taylorm")
        self.assertEqual(user.email, "taylor@example.com")
        self.assertTrue(user.check_password(self.form_data["password"]))

    def test_signup_accepts_common_password_when_confirmation_matches(self):
        self.form_data["password"] = "password123"
        self.form_data["confirm_password"] = "password123"

        response = self.client.post("/signup/", self.form_data)

        self.assertRedirects(response, "/signin/")
        user = get_user_model().objects.get(username="taylorm")
        self.assertTrue(user.check_password("password123"))

    def test_signup_rejects_mismatched_passwords(self):
        self.form_data["confirm_password"] = "different-password"

        response = self.client.post("/signup/", self.form_data)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Passwords do not match.")
        self.assertFalse(get_user_model().objects.filter(username="taylorm").exists())

    def test_signup_displays_errors_under_their_fields(self):
        self.form_data["confirm_password"] = "different-password"
        self.form_data.pop("terms")

        response = self.client.post("/signup/", self.form_data)

        self.assertContains(response, 'id="confirm-password-error" role="alert">Passwords do not match.')
        self.assertContains(response, 'id="terms-error" role="alert">Please accept the terms')
        self.assertContains(response, 'class="field-error', count=2)

    def test_signup_rejects_existing_username(self):
        get_user_model().objects.create_user(
            username="taylorm",
            email="existing@example.com",
            password="ExistingPassword123!",
        )

        response = self.client.post("/signup/", self.form_data)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "That username is already taken.")
        self.assertEqual(get_user_model().objects.filter(username="taylorm").count(), 1)

    def test_signup_requires_terms_acceptance(self):
        self.form_data.pop("terms")

        response = self.client.post("/signup/", self.form_data)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please accept the terms")
        self.assertFalse(get_user_model().objects.filter(username="taylorm").exists())
