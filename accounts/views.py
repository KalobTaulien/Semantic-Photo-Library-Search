from django.conf import settings
from django.contrib.auth.views import LoginView, LogoutView
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic import CreateView

from .forms import LoginForm, SignupForm
from .models import Invitation


class AccountLoginView(LoginView):
    template_name = "accounts/login.html"
    form_class = LoginForm

    def get_context_data(self, **kwargs):
        return super().get_context_data(allow_signup=settings.ALLOW_SIGNUP, **kwargs)


class AccountLogoutView(LogoutView):
    pass


class SignupView(CreateView):
    """Sign-up without an invitation, for when ALLOW_SIGNUP is on."""

    form_class = SignupForm
    template_name = "accounts/signup.html"
    success_url = reverse_lazy("accounts:login")

    def dispatch(self, request, *args, **kwargs):
        if not settings.ALLOW_SIGNUP:
            return redirect("accounts:login")  # Which says how to request access.
        return super().dispatch(request, *args, **kwargs)


class InvitationSignupView(CreateView):
    """Sign-up through the link in an invitation. Works whether or not ALLOW_SIGNUP is on."""

    form_class = SignupForm
    template_name = "accounts/signup.html"
    success_url = reverse_lazy("accounts:login")

    @transaction.atomic
    def dispatch(self, request, *args, **kwargs):
        # Locked, so that two people submitting the same link can't both get an account.
        invitations = Invitation.objects.select_for_update().filter(used_at=None)
        self.invitation = invitations.filter(token=kwargs["token"]).first()
        if self.invitation is None:
            return render(request, "accounts/invitation_invalid.html", status=404)
        return super().dispatch(request, *args, **kwargs)

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        del form.fields["email"]
        form.instance.email = self.invitation.email
        return form

    def form_valid(self, form):
        response = super().form_valid(form)
        self.invitation.user = self.object
        self.invitation.used_at = timezone.now()
        self.invitation.save()
        return response
