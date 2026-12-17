from django.apps import AppConfig


class CategoriesConfig(AppConfig):
    name = "apps.categories"

    def ready(self):
        from apps.categories import signals  # noqa: F401
