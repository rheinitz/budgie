from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("common", "0001_seedfile"),
    ]

    operations = [
        migrations.DeleteModel(
            name="SeedFile",
        ),
    ]
