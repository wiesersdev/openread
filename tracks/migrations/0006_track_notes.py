from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tracks", "0005_track_posts"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="trackpost",
            name="track_post_kind_known",
        ),
        migrations.RemoveConstraint(
            model_name="trackpost",
            name="track_finding_once",
        ),
        migrations.RemoveField(
            model_name="trackpost",
            name="kind",
        ),
    ]
