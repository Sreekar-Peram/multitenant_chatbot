from django.db import migrations, models
import django.conf


class Migration(migrations.Migration):

    dependencies = [
        ("clients", "0001_initial"),
        ("authentication", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="client",
            name="owner",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.SET_NULL,
                related_name="owned_clients",
                to=django.conf.settings.AUTH_USER_MODEL,
            ),
        ),
    ]
