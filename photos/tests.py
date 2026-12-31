import io
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

import httpx
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from openai import APIConnectionError
from PIL import Image

from .models import Photo
from .services import ContentEvaluation, ContentRefused, ImageAnalysis
from .tasks import process_photo

EMBEDDING = [1.0] + [0.0] * (settings.OPENAI_EMBEDDING_DIMENSIONS - 1)
ANALYSIS = ImageAnalysis(description="A red barn in a field.", extracted_text="Fresh eggs")
APPROPRIATE = ContentEvaluation(reason="An ordinary farm scene.", is_appropriate=True)
INAPPROPRIATE = ContentEvaluation(reason="Shows graphic gore.", is_appropriate=False)


def image_file(name="barn.jpg", image_format="JPEG", size=(60, 40), **save_options):
    buffer = io.BytesIO()
    Image.new("RGB", size, "red").save(buffer, format=image_format, **save_options)
    return SimpleUploadedFile(name, buffer.getvalue())


class PhotoTestCase(TestCase):
    def setUp(self):
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root)
        media_settings = override_settings(MEDIA_ROOT=media_root)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        self.user = get_user_model().objects.create_user("sam", password="pw")
        self.client.force_login(self.user)

    def create_photo(self, **kwargs):
        kwargs = {"user": self.user, "image": image_file(), "original_filename": "barn.jpg"} | kwargs
        return Photo.objects.create(**kwargs)


class ProcessPhotoTests(PhotoTestCase):
    def setUp(self):
        super().setUp()
        self.analyze = self.patch_task("analyze_image", return_value=ANALYSIS)
        self.evaluate = self.patch_task("evaluate_content", return_value=APPROPRIATE)
        self.embed = self.patch_task("embed_text", return_value=EMBEDDING)

    def patch_task(self, name, **kwargs):
        patcher = patch(f"photos.tasks.{name}", **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def assert_rejected(self, photo, path):
        photo.refresh_from_db()
        self.assertEqual(photo.status, Photo.Status.REJECTED)
        self.assertFalse(photo.image)
        self.assertFalse(path.exists())
        self.assertEqual(photo.description, "")
        self.assertEqual(photo.extracted_text, "")
        self.assertIsNone(photo.embedding)

    def test_appropriate_photo_is_described_and_indexed(self):
        photo = self.create_photo()
        process_photo.apply(args=[photo.pk])

        photo.refresh_from_db()
        self.assertEqual(photo.status, Photo.Status.DONE)
        self.assertEqual(photo.description, ANALYSIS.description)
        self.assertIsNotNone(photo.embedding)
        self.assertEqual(self.evaluate.call_args.args[1], ANALYSIS)

    def test_inappropriate_photo_is_deleted_and_never_indexed(self):
        self.evaluate.return_value = INAPPROPRIATE
        photo = self.create_photo()
        path = Path(photo.image.path)
        self.assertTrue(path.exists())
        process_photo.apply(args=[photo.pk])

        self.assert_rejected(photo, path)
        self.embed.assert_not_called()

    def test_photo_is_deleted_when_the_model_refuses_to_look_at_it(self):
        self.analyze.side_effect = ContentRefused("I can't help with that.")
        photo = self.create_photo()
        path = Path(photo.image.path)
        process_photo.apply(args=[photo.pk])

        self.assert_rejected(photo, path)

    def test_already_indexed_photo_loses_its_index_data_if_rejected_on_reprocess(self):
        self.evaluate.return_value = INAPPROPRIATE
        photo = self.create_photo(
            status=Photo.Status.DONE, description="Old", extracted_text="Old", embedding=EMBEDDING
        )
        path = Path(photo.image.path)
        process_photo.apply(args=[photo.pk])

        self.assert_rejected(photo, path)

    def test_photo_is_not_let_through_when_the_check_cannot_run(self):
        self.evaluate.side_effect = ValueError("bad response")
        photo = self.create_photo()
        process_photo.apply(args=[photo.pk])

        photo.refresh_from_db()
        self.assertEqual(photo.status, Photo.Status.FAILED)
        self.assertEqual(photo.description, "")

    def test_photo_that_took_down_a_worker_is_not_tried_again(self):
        photo = self.create_photo(status=Photo.Status.PROCESSING)
        process_photo.push_request(delivery_info={"redelivered": True})
        self.addCleanup(process_photo.pop_request)
        process_photo.run(photo.pk)

        photo.refresh_from_db()
        self.assertEqual(photo.status, Photo.Status.FAILED)
        self.analyze.assert_not_called()

    def test_photo_is_marked_failed_once_retries_run_out(self):
        self.analyze.side_effect = APIConnectionError(request=httpx.Request("POST", "https://example.com"))
        photo = self.create_photo()
        process_photo.apply(args=[photo.pk])

        photo.refresh_from_db()
        self.assertEqual(self.analyze.call_count, 4)
        self.assertEqual(photo.status, Photo.Status.FAILED)


@patch("photos.views.process_photo.delay")
class UploadTests(PhotoTestCase):
    def upload(self, *files):
        return self.client.post(reverse("photos:upload"), {"images": files})

    def test_requires_login(self, delay):
        self.client.logout()
        response = self.upload(image_file())
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('photos:upload')}")
        self.assertFalse(Photo.objects.exists())

    def test_queues_each_photo_and_records_its_dimensions(self, delay):
        response = self.upload(image_file("a.jpg"), image_file("b.png", "PNG", size=(30, 90)))

        self.assertContains(response, "Checking photo", count=2)
        self.assertEqual(delay.call_count, 2)
        photo = Photo.objects.get(original_filename="b.png")
        self.assertEqual((photo.width, photo.height), (30, 90))

    def test_dimensions_account_for_exif_rotation(self, delay):
        exif = Image.Exif()
        exif[0x0112] = 6
        self.upload(image_file(size=(60, 40), exif=exif))

        photo = Photo.objects.get()
        self.assertEqual((photo.width, photo.height), (40, 60))

    def test_stored_file_is_intact(self, delay):
        file = image_file()
        self.upload(file)
        file.seek(0)
        self.assertEqual(Photo.objects.get().image.read(), file.read())

    def test_bad_file_is_reported_without_losing_the_good_ones(self, delay):
        response = self.upload(SimpleUploadedFile("notes.jpg", b"not an image"), image_file("good.jpg"))

        self.assertContains(response, "notes.jpg wasn&#x27;t added")
        self.assertEqual([p.original_filename for p in Photo.objects.all()], ["good.jpg"])

    def test_animated_images_are_not_accepted(self, delay):
        # Only the first frame would be checked, so anything could be in the rest.
        frames = [Image.new("RGB", (20, 20), color) for color in ("blue", "green")]
        gif = image_file("loop.gif", "GIF", save_all=True, append_images=frames)
        response = self.upload(gif)

        self.assertContains(response, "Animated images aren&#x27;t supported")
        self.assertFalse(Photo.objects.exists())

    @override_settings(MAX_OTHER_PIXELS=1000)
    def test_images_with_too_many_pixels_are_not_accepted(self, delay):
        response = self.upload(image_file("big.png", "PNG"), image_file("fine.jpg"))
        self.assertContains(response, "megapixels", count=1)
        self.assertEqual([p.original_filename for p in Photo.objects.all()], ["fine.jpg"])

    @override_settings(MIN_FREE_DISK_BYTES=10**18)
    def test_uploads_stop_when_the_disk_is_nearly_full(self, delay):
        self.assertContains(self.upload(image_file()), "no storage space left")
        self.assertFalse(Photo.objects.exists())


class PhotoFileTests(PhotoTestCase):
    def test_owner_gets_the_file_and_shared_caches_may_not_keep_it(self):
        photo = self.create_photo()
        response = self.client.get(photo.image.url)
        self.assertEqual(response["Content-Type"], "image/jpeg")
        self.assertIn("private", response["Cache-Control"])
        with photo.image.open("rb") as f:
            self.assertEqual(b"".join(response.streaming_content), f.read())

    def test_nobody_else_can_open_it(self):
        photo = self.create_photo(user=get_user_model().objects.create_user("alex"))
        self.assertEqual(self.client.get(photo.image.url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(photo.image.url).status_code, 302)

    def test_file_is_gone_once_rejected(self):
        photo = self.create_photo()
        url = photo.image.url
        photo.reject("Shows graphic gore.")
        self.assertEqual(self.client.get(url).status_code, 404)


class RejectionNoticeTests(PhotoTestCase):
    MESSAGE = "Inappropriate images are not allowed"

    def setUp(self):
        super().setUp()
        self.photo = self.create_photo()
        self.photo.reject("Shows graphic gore.")

    def test_card_is_replaced_by_the_error_message(self):
        response = self.client.get(reverse("photos:photo_status", args=[self.photo.pk]))
        self.assertContains(response, self.MESSAGE)
        self.assertContains(response, 'hx-swap-oob="beforeend:#notices"')
        self.assertNotContains(response, "<img")

    def test_message_stays_on_the_library_until_dismissed(self):
        library = reverse("photos:library")
        self.assertContains(self.client.get(library), self.MESSAGE)
        self.client.post(reverse("photos:discard", args=[self.photo.pk]))
        self.assertNotContains(self.client.get(library), self.MESSAGE)
        self.assertFalse(Photo.objects.exists())


class DiscardTests(PhotoTestCase):
    def test_removes_a_failed_photo_and_its_file(self):
        photo = self.create_photo(status=Photo.Status.FAILED)
        path = Path(photo.image.path)
        self.client.post(reverse("photos:discard", args=[photo.pk]))
        self.assertFalse(Photo.objects.exists())
        self.assertFalse(path.exists())

    def test_leaves_finished_photos_and_other_users_photos_alone(self):
        other_user = get_user_model().objects.create_user("alex", password="pw")
        finished = self.create_photo(status=Photo.Status.DONE)
        not_mine = self.create_photo(status=Photo.Status.FAILED, user=other_user)
        for photo in (finished, not_mine):
            self.client.post(reverse("photos:discard", args=[photo.pk]))
        self.assertEqual(Photo.objects.count(), 2)


class PhotoStatusTests(PhotoTestCase):
    def test_in_progress_photo_keeps_polling(self):
        photo = self.create_photo()
        response = self.client.get(reverse("photos:photo_status", args=[photo.pk]))
        self.assertEqual(response.status_code, 204)

    def test_finished_photo_returns_its_card(self):
        photo = self.create_photo(status=Photo.Status.DONE, description='A "quoted" <b>sign</b>')
        response = self.client.get(reverse("photos:photo_status", args=[photo.pk]))
        self.assertContains(response, "A &quot;quoted&quot; &lt;b&gt;sign&lt;/b&gt;")
        self.assertNotContains(response, "hx-get")
