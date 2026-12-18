from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def require_empty_budget(apps, schema_editor):
    database = schema_editor.connection.alias
    for app_label, model_name in (
        ("categories", "Type"),
        ("tags", "Tag"),
        ("transactions", "Transaction"),
    ):
        model = apps.get_model(app_label, model_name)
        if model.objects.using(database).exists():
            raise RuntimeError(
                "Budget ownership migration requires an empty budget. Back up "
                "and remove or migrate existing types, tags and transactions first."
            )


class Migration(migrations.Migration):
    dependencies = [
        ("categories", "0001_initial"),
        ("transactions", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(require_empty_budget, migrations.RunPython.noop),
        migrations.AddField(
            model_name="type",
            name="owner",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterUniqueTogether(
            name="type",
            unique_together={("owner", "category", "name")},
        ),
    ]
