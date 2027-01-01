from django.db import migrations


def seed(apps, schema_editor):
    from bookshelf.logs import ensure_catalogue

    ensure_catalogue()


def unseed(apps, schema_editor):
    LogField = apps.get_model("bookshelf", "LogField")
    LogTemplate = apps.get_model("bookshelf", "LogTemplate")
    LogTemplate.objects.filter(user=None).delete()
    LogField.objects.filter(user=None).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("bookshelf", "0003_logfield_logtemplate_logtemplatefield_logvalue_and_more"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
