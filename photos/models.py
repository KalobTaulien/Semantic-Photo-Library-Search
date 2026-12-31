from django.conf import settings
from django.db import models
from pgvector.django import HnswIndex, VectorField

from common.models import TimeStampedModel

from .storage import user_photo_upload_path


class Photo(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"
        # Failed the content check. The image is already deleted; the row only
        # remains so the uploader is told about it, and goes once they dismiss that.
        REJECTED = "rejected", "Rejected"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to=user_photo_upload_path)
    original_filename = models.CharField(max_length=255, blank=True)
    # As displayed (after EXIF rotation), so the gallery can lay out rows before images load.
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    description = models.TextField(blank=True)
    extracted_text = models.TextField(blank=True, default="")
    embedding = VectorField(dimensions=settings.OPENAI_EMBEDDING_DIMENSIONS, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    error_message = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            HnswIndex(
                name="photo_embedding_hnsw_idx",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            ),
            models.Index(fields=["user", "status"]),
        ]

    def __str__(self):
        return f"Photo({self.pk}) user={self.user_id} status={self.status}"

    @property
    def is_in_progress(self) -> bool:
        return self.status in (self.Status.PENDING, self.Status.PROCESSING)

    @property
    def aspect_ratio(self) -> str:
        """Width / height as a CSS number (a string, so template localization can't alter it)."""
        if not self.width or not self.height:
            return "1"
        return f"{self.width / self.height:.4f}"

    def mark_failed(self, message: str) -> None:
        self.status = self.Status.FAILED
        self.error_message = message[:2000]
        self.save(update_fields=["status", "error_message", "updated_at"])

    def reject(self, reason: str) -> None:
        """Delete the image and everything derived from it, keeping only a record that it was removed."""
        self.image.delete(save=False)
        self.description = ""
        self.extracted_text = ""
        self.embedding = None
        self.status = self.Status.REJECTED
        self.error_message = reason[:2000]
        self.save()

    def discard(self) -> None:
        """Delete the row and, if there still is one, its image file."""
        if self.image:
            self.image.delete(save=False)
        self.delete()
