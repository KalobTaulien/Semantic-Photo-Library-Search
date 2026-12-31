from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Invitation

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


@override_settings(ALLOW_SIGNUP=False)
class InvitationTests(TestCase):
    def setUp(self):
        self.invitation = Invitation.objects.create(email="sam@example.com")
        self.url = self.invitation.get_absolute_url()

    def test_an_invitation_creates_one_account(self):
        self.assertContains(self.client.get(self.url), "Create your account")
        self.assertRedirects(self.client.post(self.url, SIGNUP_DATA), reverse("accounts:login"))
        user = get_user_model().objects.get()
        self.assertEqual((user.username, user.email), ("sam", "sam@example.com"))
        self.assertTrue(self.client.login(username="sam", password=SIGNUP_DATA["password1"]))

        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url, SIGNUP_DATA | {"username": "alex"}).status_code, 404)
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_a_used_link_stays_used_after_its_account_is_deleted(self):
        self.client.post(self.url, SIGNUP_DATA)
        get_user_model().objects.get().delete()
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_a_mistake_in_the_form_does_not_use_up_the_link(self):
        response = self.client.post(self.url, SIGNUP_DATA | {"password2": "different"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_the_email_address_cannot_be_changed(self):
        self.client.post(self.url, SIGNUP_DATA | {"email": "other@example.com"})
        self.assertEqual(get_user_model().objects.get().email, "sam@example.com")

    def test_made_up_and_cancelled_links_do_not_work(self):
        made_up = reverse("accounts:invitation", args=["made-up"])
        self.assertContains(self.client.get(made_up), "ai@kalob.io", status_code=404)
        self.invitation.delete()
        self.assertEqual(self.client.post(self.url, SIGNUP_DATA).status_code, 404)
        self.assertFalse(get_user_model().objects.exists())

    def test_staff_get_the_link_in_the_admin(self):
        self.client.force_login(get_user_model().objects.create_superuser("admin"))
        add_url = reverse("admin:accounts_invitation_add")
        response = self.client.post(add_url, {"email": "alex@example.com"}, follow=True)
        invitation = Invitation.objects.get(email="alex@example.com")
        self.assertContains(response, f"http://testserver{invitation.get_absolute_url()}", count=2)
