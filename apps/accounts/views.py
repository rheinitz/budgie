from django.contrib import messages
from django.contrib.auth import login
# Pylance's bundled Django stubs omit this decorator.
from django.contrib.auth.decorators import login_not_required  # pyright: ignore[reportAttributeAccessIssue]
from django.contrib.auth import views as auth_views
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views.generic import CreateView

from apps.accounts.forms import LoginForm, RegisterForm
from apps.accounts.mixins import AnonymousRequiredMixin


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
