from django.contrib import admin
from django.urls import include, path

from photos.views import photo_file

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("search/", include("search.urls")),
    path("media/<path:name>", photo_file, name="photo_file"),
    path("", include("photos.urls")),
]
