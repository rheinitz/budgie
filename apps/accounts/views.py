from django.contrib import messages
from django.contrib.auth import login, logout
# Pylance's bundled Django stubs omit this decorator.
from django.contrib.auth.decorators import login_not_required  # pyright: ignore[reportAttributeAccessIssue]
from django.contrib.auth import views as auth_views
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views.generic import CreateView, DetailView, FormView, UpdateView

from apps.accounts.forms import (
    AccountDeleteForm,
    ChangePasswordForm,
    LoginForm,
    PasswordResetConfirmForm,
    PasswordResetForm,
    ProfileForm,
    RegisterForm,
)
from apps.accounts.mixins import AnonymousRequiredMixin, CurrentProfileMixin


class LoginView(auth_views.LoginView):
    authentication_form = LoginForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def get_default_redirect_url(self) -> str:
        if not self.request.user.has_perm("transactions.view_transaction"):
            return reverse("common:home")
        return super().get_default_redirect_url()  # pyright: ignore[reportAttributeAccessIssue]


@method_decorator(login_not_required, name="dispatch")
class RegisterView(AnonymousRequiredMixin, CreateView):
    form_class = RegisterForm
    template_name = "accounts/register.html"
    success_url = reverse_lazy("transactions:current")

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, form.instance)
        messages.success(self.request, "Welcome to Budgie!")
        return response


class ProfileDetailView(PermissionRequiredMixin, CurrentProfileMixin, DetailView):
    permission_required = "accounts.view_profile"
    template_name = "accounts/profile_detail.html"
    context_object_name = "profile"


class ProfileUpdateView(PermissionRequiredMixin, CurrentProfileMixin, UpdateView):
    permission_required = "accounts.change_profile"
    form_class = ProfileForm
    template_name = "accounts/profile_form.html"
    success_url = reverse_lazy("accounts:profile")


class PasswordChangeView(auth_views.PasswordChangeView):
    form_class = ChangePasswordForm
    template_name = "accounts/password_change_form.html"
    success_url = reverse_lazy("common:home")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Your password was changed.")
        return response


class PasswordResetView(auth_views.PasswordResetView):
    form_class = PasswordResetForm
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/email/password_reset_email.txt"
    subject_template_name = "accounts/email/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    form_class = PasswordResetConfirmForm
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"


class AccountDeleteView(PermissionRequiredMixin, FormView):
    permission_required = "accounts.delete_own_account"
    form_class = AccountDeleteForm
    template_name = "accounts/account_confirm_delete.html"
    success_url = reverse_lazy("common:home")

    def has_permission(self):
        return not self.request.user.is_staff and super().has_permission()

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        user = self.request.user
        logout(self.request)
        user.delete()
        messages.success(self.request, "Your account was deleted.")
        return super().form_valid(form)
