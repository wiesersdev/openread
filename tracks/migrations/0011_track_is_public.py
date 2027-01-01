from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tracks", "0010_remove_trackrating_track_rating_score_known_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="track",
            name="is_public",
            field=models.BooleanField(default=False),
        ),
    ]
