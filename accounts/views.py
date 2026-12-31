from django.conf import settings
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView

from .forms import LoginForm, SignupForm


class AccountLoginView(LoginView):
    template_name = "accounts/login.html"
    form_class = LoginForm

    def get_context_data(self, **kwargs):
        return super().get_context_data(allow_signup=settings.ALLOW_SIGNUP, **kwargs)


class AccountLogoutView(LogoutView):
    pass


class SignupView(CreateView):
    form_class = SignupForm
    template_name = "accounts/signup.html"
    success_url = reverse_lazy("accounts:login")

    def dispatch(self, request, *args, **kwargs):
        if not settings.ALLOW_SIGNUP:
            return redirect("accounts:login")  # Which says how to request access.
        return super().dispatch(request, *args, **kwargs)
