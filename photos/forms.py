from django import forms
from django.conf import settings
from django.core.validators import FileExtensionValidator
from PIL import Image

ALLOWED_EXTENSIONS = ["jpg", "jpeg", "png", "webp", "gif"]
ANIMATED_FORMATS = {"GIF", "PNG", "WEBP"}
UNREADABLE_MESSAGE = "This file couldn't be read. Use a JPG, PNG, WebP or GIF image."


class PhotoUploadForm(forms.Form):
    """Validates one uploaded photo. A batch is validated file by file so one bad file doesn't sink the rest."""

    image = forms.ImageField(
        error_messages={"invalid_image": UNREADABLE_MESSAGE, "empty": "This file is empty."},
        validators=[FileExtensionValidator(ALLOWED_EXTENSIONS, message=UNREADABLE_MESSAGE)],
    )

    def clean_image(self):
        upload = self.cleaned_data["image"]
        if upload.size > settings.MAX_UPLOAD_SIZE:
            max_mb = settings.MAX_UPLOAD_SIZE // (1024 * 1024)
            raise forms.ValidationError(f"This file is larger than {max_mb}MB.")

        # The content check only sees a single frame, so the others would go unchecked.
        image = Image.open(upload)
        # MPO is what many phones produce under a .jpg name.
        max_pixels = settings.MAX_JPEG_PIXELS if image.format in {"JPEG", "MPO"} else settings.MAX_OTHER_PIXELS
        if image.width * image.height > max_pixels:
            max_megapixels = max_pixels // 1_000_000
            raise forms.ValidationError(f"This image is larger than {max_megapixels} megapixels.")
        if image.format in ANIMATED_FORMATS and getattr(image, "is_animated", False):
            raise forms.ValidationError("Animated images aren't supported.")
        upload.seek(0)
        return upload
