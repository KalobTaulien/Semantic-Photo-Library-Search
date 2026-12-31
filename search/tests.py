from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from photos.models import Photo


def unit_vector(axis):
    vector = [0.0] * settings.OPENAI_EMBEDDING_DIMENSIONS
    vector[axis] = 1.0
    return vector


@patch("search.retrieval.embed_text", return_value=unit_vector(0))
class SearchTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user("sam", password="pw")
        self.client.force_login(self.user)
        self.create_photo("A church by a road", unit_vector(0))
        self.create_photo("A plate of beans", unit_vector(1))
        self.create_photo("Unchecked church", unit_vector(0), status=Photo.Status.FAILED)
        self.create_photo("Someone else's church", unit_vector(0), user=User.objects.create_user("alex"))

    def create_photo(self, description, embedding, **kwargs):
        kwargs = {"user": self.user, "status": Photo.Status.DONE} | kwargs
        return Photo.objects.create(description=description, embedding=embedding, image="x.jpg", **kwargs)

    def search(self, query, **kwargs):
        return self.client.get(reverse("search:index"), {"q": query}, **kwargs)

    def test_returns_only_the_users_own_checked_matches(self, embed_text):
        response = self.search("church")
        self.assertEqual([p.description for p in response.context["photos"]], ["A church by a road"])
        self.assertContains(response, 'id="search-form"')

    def test_htmx_request_gets_only_the_results(self, embed_text):
        response = self.search("church", headers={"HX-Request": "true"})
        self.assertContains(response, "A church by a road")
        self.assertNotContains(response, 'id="search-form"')

    def test_empty_query_goes_to_the_library(self, embed_text):
        self.assertRedirects(self.search("  "), reverse("photos:library"))

    def test_failure_is_reported(self, embed_text):
        embed_text.side_effect = RuntimeError("no key")
        with self.assertLogs("search.views", level="ERROR"):
            response = self.search("church")
        self.assertContains(response, "Search isn&rsquo;t working right now")
