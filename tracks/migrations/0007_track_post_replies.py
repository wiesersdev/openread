import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tracks", "0006_track_notes"),
    ]

    operations = [
        migrations.AddField(
            model_name="trackpost",
            name="parent",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="replies",
                to="tracks.trackpost",
            ),
        ),
    ]
