from django.db import models


class TimeStampMixin(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SeedFile(models.Model):
    name = models.CharField(max_length=255, unique=True)
    applied_at = models.DateTimeField(auto_now_add=True)
