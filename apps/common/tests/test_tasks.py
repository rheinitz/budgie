from datetime import timedelta

from django.contrib.sessions.models import Session
from django.test import TestCase
from django.utils import timezone

from apps.common.tasks import clear_expired_sessions


class ClearExpiredSessionsTests(TestCase):
    def test_removes_only_expired_sessions(self):
        now = timezone.now()
        Session.objects.create(session_key="expired", session_data="", expire_date=now - timedelta(days=1))
        Session.objects.create(session_key="current", session_data="", expire_date=now + timedelta(days=1))

        clear_expired_sessions()

        self.assertEqual(list(Session.objects.values_list("session_key", flat=True)), ["current"])
