"""
File storage that keeps uploads in the database (StoredFile). Vercel only allows
writing to /tmp, which doesn't persist, and photos are small (2 MB at most).
"""

import mimetypes

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.urls import reverse
from django.utils.deconstruct import deconstructible


def _model():
    from .models import StoredFile  # lazy import: storages load before the app registry is ready

    return StoredFile


@deconstructible
class DatabaseStorage(Storage):
    def _open(self, name, mode="rb"):
        stored = _model().objects.get(name=name)
        return ContentFile(bytes(stored.content), name=name)

    def _save(self, name, content):
        content.seek(0)
        data = b"".join(content.chunks())
        content_type = mimetypes.guess_type(name)[0] or ""
        # Anything that isn't an image is served as a download, so an upload can never run as a web page.
        if not content_type.startswith("image/") or content_type == "image/svg+xml":
            content_type = "application/octet-stream"
        _model().objects.create(name=name, content=data, content_type=content_type, size=len(data))
        return name

    def exists(self, name):
        return _model().objects.filter(name=name).exists()

    def delete(self, name):
        _model().objects.filter(name=name).delete()

    def size(self, name):
        return _model().objects.values_list("size", flat=True).get(name=name)

    def url(self, name):
        return reverse("media", args=[name])
