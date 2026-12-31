from django.db import migrations, models
from PIL import Image, UnidentifiedImageError

from photos.images import display_size


def backfill_dimensions(apps, schema_editor):
    Photo = apps.get_model("photos", "Photo")
    for photo in Photo.objects.filter(width=None).only("image"):
        try:
            with photo.image.open("rb") as f, Image.open(f) as image:
                photo.width, photo.height = display_size(image)
        except (OSError, ValueError, UnidentifiedImageError):
            continue  # Missing or unreadable file; the gallery falls back to a square.
        photo.save(update_fields=["width", "height"])


class Migration(migrations.Migration):

    dependencies = [
        ("photos", "0002_photo_extracted_text"),
    ]

    operations = [
        migrations.AddField(
            model_name="photo",
            name="original_filename",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="photo",
            name="width",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="photo",
            name="height",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="photo",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("processing", "Processing"),
                    ("done", "Done"),
                    ("failed", "Failed"),
                    ("rejected", "Rejected"),
                ],
                default="pending",
                max_length=20,
            ),
        ),
        migrations.RunPython(backfill_dimensions, migrations.RunPython.noop),
    ]
