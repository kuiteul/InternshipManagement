import phonenumber_field.modelfields
from django.db import migrations


class Migration(migrations.Migration):
    """User.phone was renamed to phone_number (PhoneNumberField) in the model
    without a migration. Rename the column so existing values are kept."""

    dependencies = [
        ("users", "0006_intern_created_by_intern_is_deleted_and_more"),
    ]

    operations = [
        migrations.RenameField(
            model_name="user",
            old_name="phone",
            new_name="phone_number",
        ),
        migrations.AlterField(
            model_name="user",
            name="phone_number",
            field=phonenumber_field.modelfields.PhoneNumberField(
                blank=True,
                max_length=128,
                region=None,
                verbose_name="phone number",
            ),
        ),
    ]
