from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

SIGNUP_DATA = {"username": "sam", "password1": "Prussian-9-blue", "password2": "Prussian-9-blue"}


class SignupTests(TestCase):
    @override_settings(ALLOW_SIGNUP=False)
    def test_nobody_can_sign_up_when_it_is_off(self):
        login_url = reverse("accounts:login")
        self.assertRedirects(self.client.get(reverse("accounts:signup")), login_url)
        self.assertRedirects(self.client.post(reverse("accounts:signup"), SIGNUP_DATA), login_url)
        self.assertFalse(get_user_model().objects.exists())

        response = self.client.get(login_url)
        self.assertNotContains(response, reverse("accounts:signup"))
        self.assertContains(response, "ai@kalob.io")

    @override_settings(ALLOW_SIGNUP=True)
    def test_people_can_sign_up_when_it_is_on(self):
        self.assertContains(self.client.get(reverse("accounts:login")), reverse("accounts:signup"))
        self.client.post(reverse("accounts:signup"), SIGNUP_DATA)
        self.assertTrue(get_user_model().objects.filter(username="sam").exists())
