import shutil

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django_htmx.http import replace_url
from PIL import Image

from .forms import PhotoUploadForm
from .images import display_size
from .models import Photo
from .tasks import process_photo


def _disk_is_full():
    return shutil.disk_usage(settings.MEDIA_ROOT).free < settings.MIN_FREE_DISK_BYTES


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
        if _disk_is_full():
            errors.append({"filename": file.name, "message": "There's no storage space left right now."})
            continue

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
def photo_file(request, name):
    """Serve a photo's image, to its owner only.

    "private" matters here: CDNs cache by file extension, and one holding on to
    a copy would leak private photos and outlive the deletion of rejected ones.
    """
    photo = get_object_or_404(Photo.objects.only("image"), user=request.user, image=name)
    try:
        response = FileResponse(photo.image.open("rb"))
    except FileNotFoundError as exc:
        raise Http404 from exc
    response["Cache-Control"] = "private, max-age=86400"
    return response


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
