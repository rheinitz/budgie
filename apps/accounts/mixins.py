from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.views import View

from apps.accounts.models import Profile


class AnonymousRequiredMixin(View):
    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        if request.user.is_authenticated:
            return redirect(settings.LOGIN_REDIRECT_URL)
        return super().dispatch(request, *args, **kwargs)


class CurrentProfileMixin:
    request: HttpRequest

    def get_object(self, queryset=None) -> Profile:
        return Profile.objects.get(user=self.request.user)
