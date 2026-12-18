from celery import shared_task
from django.core.management import call_command


@shared_task
def ping() -> str:
    """Smoke test for the whole chain: web, broker, worker and result backend."""
    return "pong"


@shared_task
def clear_expired_sessions() -> None:
    # With cached_db sessions, expired rows stay in django_session until removed.
    call_command("clearsessions")
