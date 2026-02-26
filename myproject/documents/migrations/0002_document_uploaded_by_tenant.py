from django.db import migrations, models
import django.conf


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0001_initial"),
        ("authentication", "0001_initial"),
        ("clients", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="document",
            name="tenant",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.CASCADE,
                related_name="documents",
                to="clients.client",
            ),
        ),
        migrations.AddField(
            model_name="document",
            name="uploaded_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.SET_NULL,
                related_name="documents_uploaded",
                to=django.conf.settings.AUTH_USER_MODEL,
            ),
        ),
    ]
