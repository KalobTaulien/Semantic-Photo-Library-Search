from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django_htmx.http import replace_url
from PIL import Image

from .forms import PhotoUploadForm
from .images import display_size
from .models import Photo
from .tasks import process_photo


def _library_photos(user):
    return Photo.objects.filter(user=user).exclude(status=Photo.Status.REJECTED).defer("embedding")


@login_required
def library(request):
    context = {
        "photos": _library_photos(request.user),
        # Rejections the user hasn't dismissed yet, e.g. because they left before the check finished.
        "rejected_photos": Photo.objects.filter(user=request.user, status=Photo.Status.REJECTED),
    }
    return render(request, "photos/library.html", context)


@login_required
@require_POST
def upload(request):
    errors = []
    for file in request.FILES.getlist("images"):
        form = PhotoUploadForm(files={"image": file})
        if not form.is_valid():
            errors.append({"filename": file.name, "message": " ".join(form.errors["image"])})
            continue

        with Image.open(file) as image:
            width, height = display_size(image)
            file.seek(0)
            photo = Photo.objects.create(
                user=request.user,
                image=file,
                original_filename=file.name[:255],
                width=width,
                height=height,
            )
        process_photo.delay(photo.pk)

    context = {"photos": _library_photos(request.user), "upload_errors": errors}
    response = render(request, "photos/_upload_response.html", context)
    # An upload can start from the search page but always lands on the library.
    return replace_url(response, reverse("photos:library"))


@login_required
def photo_status(request, pk):
    """Polled by each in-progress card until its photo is done, failed, or rejected."""
    photo = Photo.objects.filter(pk=pk, user=request.user).defer("embedding").first()
    if photo is None:
        return HttpResponse()  # Swapped in as nothing, which removes the card.
    if photo.is_in_progress:
        return HttpResponse(status=204)  # Tells htmx to leave the card alone and keep polling.
    if photo.status == Photo.Status.REJECTED:
        return render(request, "photos/_photo_rejected.html", {"photo": photo})
    return render(request, "photos/_photo_card.html", {"photo": photo, "just_finished": True})


@login_required
@require_POST
def retry(request, pk):
    photo = get_object_or_404(Photo, pk=pk, user=request.user, status=Photo.Status.FAILED)
    photo.status = Photo.Status.PENDING
    photo.save(update_fields=["status", "updated_at"])
    process_photo.delay(photo.pk)
    return render(request, "photos/_photo_card.html", {"photo": photo})


@login_required
@require_POST
def discard(request, pk):
    """Remove a failed upload, or dismiss the notice about a rejected one."""
    removable = (Photo.Status.FAILED, Photo.Status.REJECTED)
    photo = Photo.objects.filter(pk=pk, user=request.user, status__in=removable).first()
    if photo is not None:
        photo.discard()
    return HttpResponse()
