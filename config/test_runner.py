from django.conf import settings
from django.test.runner import DiscoverRunner
from django.test.utils import override_settings

from config.celery import app as celery_app
from config.settings import REDIS_TEST_DB, redis_url


class BudgieTestRunner(DiscoverRunner):
    """Keep test runs away from the development cache and Celery worker."""

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        self.test_settings = override_settings(
            CACHES={
                "default": {
                    **settings.CACHES["default"],
                    "LOCATION": redis_url(REDIS_TEST_DB),
                }
            }
        )
        self.test_settings.enable()
        # A forgotten .delay() in a test never reaches the development worker.
        self.celery_settings = {
            "broker_url": celery_app.conf.broker_url,
            "result_backend": celery_app.conf.result_backend,
        }
        celery_app.conf.update(broker_url="memory://", result_backend="cache+memory://")

    def teardown_test_environment(self, **kwargs):
        celery_app.conf.update(self.celery_settings)
        self.test_settings.disable()
        super().teardown_test_environment(**kwargs)
