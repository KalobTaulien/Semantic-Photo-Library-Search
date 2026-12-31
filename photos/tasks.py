from celery import shared_task
from celery.utils.time import get_exponential_backoff_interval
from openai import APIConnectionError, InternalServerError, RateLimitError

from .images import to_model_data_url
from .models import Photo
from .services import ContentRefused, analyze_image, embed_text, evaluate_content

# APITimeoutError is a subclass of APIConnectionError.
TRANSIENT_ERRORS = (RateLimitError, APIConnectionError, InternalServerError)


# acks_late: if a worker dies, its tasks are handed out again instead of leaving
# photos stuck in "processing" forever.
@shared_task(bind=True, max_retries=3, acks_late=True)
def process_photo(self, photo_id: int) -> None:
    """Describe a photo, check that it's PG-13 friendly, then index it for search.

    A photo only becomes DONE (visible and searchable) after passing the content
    check. If the check says no, or the model refuses to look at the image at
    all, the photo is deleted. If the check can't run, the photo is FAILED and
    stays hidden -- it is never let through unchecked.
    """
    photo = Photo.objects.filter(pk=photo_id).first()
    if photo is None or not photo.image:
        return

    if self.request.delivery_info.get("redelivered") and photo.status == Photo.Status.PROCESSING:
        # A worker died while on this photo, and the photo may well be why. Leave
        # another attempt up to the user rather than risk crashing in a loop.
        photo.mark_failed("The worker stopped while processing this photo.")
        return

    photo.status = Photo.Status.PROCESSING
    photo.error_message = ""
    photo.save(update_fields=["status", "error_message", "updated_at"])

    try:
        with photo.image.open("rb") as f:
            image_url = to_model_data_url(f.read())

        analysis = analyze_image(image_url)
        evaluation = evaluate_content(image_url, analysis)
        if not evaluation.is_appropriate:
            photo.reject(evaluation.reason)
            return

        embedding_input = analysis.description
        if analysis.extracted_text:
            embedding_input += f"\n\nText visible in the image: {analysis.extracted_text}"
        embedding = embed_text(embedding_input)
    except ContentRefused as exc:
        photo.reject(f"The model refused to process this image: {exc}")
        return
    except TRANSIENT_ERRORS as exc:
        if self.request.retries < self.max_retries:
            countdown = get_exponential_backoff_interval(
                factor=5, retries=self.request.retries, maximum=60, full_jitter=True
            )
            raise self.retry(exc=exc, countdown=countdown)
        photo.mark_failed(f"Gave up after retries: {exc}")
        return
    except Exception as exc:
        photo.mark_failed(str(exc))
        return

    photo.description = analysis.description
    photo.extracted_text = analysis.extracted_text
    photo.embedding = embedding
    photo.status = Photo.Status.DONE
    photo.save(update_fields=["description", "extracted_text", "embedding", "status", "updated_at"])
