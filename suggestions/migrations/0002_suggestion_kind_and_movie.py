import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalogue", "0004_movie"),
        ("suggestions", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="suggestion",
            name="kind",
            field=models.CharField(
                choices=[("book", "Book"), ("movie", "Movie")],
                default="book",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="suggestion",
            name="movie",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="suggestions",
                to="catalogue.movie",
            ),
        ),
        migrations.AlterField(
            model_name="suggestion",
            name="author",
            field=models.CharField(blank=True, max_length=200),
        ),
        migrations.AddConstraint(
            model_name="suggestion",
            constraint=models.CheckConstraint(
                condition=models.Q(("kind__in", ["book", "movie"])),
                name="suggestions_kind_known",
            ),
        ),
    ]
