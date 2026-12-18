import asyncio
import time

from django.contrib.auth.decorators import login_not_required  # pyright: ignore[reportAttributeAccessIssue]
from django.http import Http404, HttpRequest, HttpResponseRedirect, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView

from apps.common import health as checks
from apps.common.constants import THEME_COOKIE, THEMES

THEME_COOKIE_MAX_AGE = 365 * 24 * 60 * 60


@method_decorator(login_not_required, name="dispatch")
class HomeView(TemplateView):
    template_name = "common/home.html"


@method_decorator(login_not_required, name="dispatch")
class AboutView(TemplateView):
    template_name = "common/about.html"


@login_not_required
def set_theme(request: HttpRequest, theme: str) -> HttpResponseRedirect:
    if theme not in THEMES:
        raise Http404("Unknown theme.")

    next_url = request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = reverse("common:home")

    response = redirect(next_url)
    response.set_cookie(THEME_COOKIE, theme, max_age=THEME_COOKIE_MAX_AGE, samesite="Lax")
    return response


@login_not_required
@never_cache
@require_GET
async def health(request: HttpRequest) -> JsonResponse:
    """Check PostgreSQL, Redis and the Celery worker at the same time.

    The checks overlap because each waits somewhere else: the Redis ping on the
    event loop, the worker ping in its own thread and the database query in the
    request's thread. All ORM calls of one request share that one thread, so
    database checks never overlap each other.

    The response names only ok or error per check, never hosts, versions or
    error text, because the endpoint is public.
    """
    started = time.perf_counter()
    database, redis, worker = await asyncio.gather(
        checks.run_check(checks.check_database),
        checks.run_check(checks.check_redis),
        checks.run_check(checks.check_worker),
    )
    results = {"database": database, "redis": redis, "worker": worker}
    healthy = all(result == checks.OK for result in results.values())
    return JsonResponse(
        {
            "status": "ok" if healthy else "degraded",
            "checks": results,
            "duration_ms": round((time.perf_counter() - started) * 1000),
        },
        status=200 if healthy else 503,
    )
