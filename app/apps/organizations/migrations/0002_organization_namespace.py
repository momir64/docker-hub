import django.core.validators
from django.db import migrations, models


def copy_namespace_to_name(apps, schema_editor):
    apps.get_model("organizations", "Organization").objects.update(name=models.F("namespace"))


class Migration(migrations.Migration):
    """The old name was the prefix of the images, so it becomes the namespace. The new name starts as its copy."""

    dependencies = [
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.RenameField(model_name="organization", old_name="name", new_name="namespace"),
        migrations.AddField(
            model_name="organization",
            name="name",
            field=models.CharField(
                default="", max_length=50, validators=[django.core.validators.MinLengthValidator(2)]
            ),
            preserve_default=False,
        ),
        migrations.RunPython(copy_namespace_to_name, migrations.RunPython.noop),
    ]
