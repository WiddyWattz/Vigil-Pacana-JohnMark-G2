"""
A Django file storage that keeps uploaded files in the database (StoredFile).

Used for profile photos because Vercel only allows writing to /tmp, which is
wiped between requests. Photos are limited to 2 MB (accounts/forms.py), so
storing them in PostgreSQL is fine for this project's size.
"""

import mimetypes

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.urls import reverse
from django.utils.deconstruct import deconstructible


def _model():
    from .models import StoredFile  # imported lazily: storages load before the app registry is ready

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
        # Only images are ever served with their own type; anything else is a download,
        # so an uploaded file can never be shown as an HTML page on this site.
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
