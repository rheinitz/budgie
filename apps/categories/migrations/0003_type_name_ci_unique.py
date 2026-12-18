from django.conf import settings
from django.db import migrations, models
from django.db.models.functions import Lower


class Migration(migrations.Migration):
    dependencies = [
        ("categories", "0002_type_owner"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterUniqueTogether(
            name="type",
            unique_together=set(),
        ),
        migrations.AddConstraint(
            model_name="type",
            constraint=models.UniqueConstraint(
                models.F("owner"),
                models.F("category"),
                Lower("name"),
                name="categories_type_owner_category_name_ci_unique",
                violation_error_message="A type with this name already exists.",
            ),
        ),
    ]
