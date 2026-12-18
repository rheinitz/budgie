from django.conf import settings
import django.core.validators
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("categories", "0002_type_owner"),
        ("tags", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="tag",
            name="owner",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="tag",
            name="name",
            field=models.CharField(
                max_length=30,
                validators=[
                    django.core.validators.MinLengthValidator(2),
                    django.core.validators.RegexValidator(
                        regex=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
                        message='Use lowercase letters, digits and single hyphens, e.g. "summer-trip".',
                    ),
                ],
            ),
        ),
        migrations.AlterUniqueTogether(
            name="tag",
            unique_together={("owner", "name")},
        ),
    ]
