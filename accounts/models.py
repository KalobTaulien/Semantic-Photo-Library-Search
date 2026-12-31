import secrets

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.urls import reverse


class User(AbstractUser):
    pass


def new_token():
    return secrets.token_urlsafe(24)


class Invitation(models.Model):
    """Lets one person create one account, through a link that staff email to them."""

    email = models.EmailField(help_text="Who the link is for. Their account gets this address.")
    token = models.CharField(max_length=64, unique=True, default=new_token, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    # Kept apart from `user`, so that deleting the account doesn't make the link work again.
    used_at = models.DateTimeField(null=True, blank=True, editable=False)
    user = models.OneToOneField(User, on_delete=models.SET_NULL, null=True, blank=True, editable=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.email

    def get_absolute_url(self):
        return reverse("accounts:invitation", args=[self.token])
