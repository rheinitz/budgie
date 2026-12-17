from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    name = "apps.accounts"

    def ready(self):
        from apps.accounts import signals

        post_migrate.connect(signals.sync_roles_after_migrate, sender=self)
