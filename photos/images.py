import base64
import io

from PIL import Image, ImageOps

# The vision API scales anything larger down to this before looking at it, so
# sending more pixels only makes the upload slower.
MODEL_MAX_EDGE = 2048
EXIF_ORIENTATION_TAG = 0x0112


def display_size(image: Image.Image) -> tuple[int, int]:
    """Width and height as a browser shows them, i.e. after applying EXIF rotation."""
    width, height = image.size
    if image.getexif().get(EXIF_ORIENTATION_TAG) in (5, 6, 7, 8):
        return height, width
    return width, height


def to_model_data_url(image_bytes: bytes) -> str:
    """Upright, downscaled JPEG data URL of a photo, ready to send to the vision model."""
    with Image.open(io.BytesIO(image_bytes)) as source:
        image = ImageOps.exif_transpose(source)
        image.thumbnail((MODEL_MAX_EDGE, MODEL_MAX_EDGE))
        image = image.convert("RGBA")
        flattened = Image.new("RGB", image.size, "white")
        flattened.paste(image, mask=image.getchannel("A"))

    buffer = io.BytesIO()
    flattened.save(buffer, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
