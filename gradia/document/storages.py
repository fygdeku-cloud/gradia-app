"""
Stockages sécurisés du module Document.
"""

from __future__ import annotations

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.signals import setting_changed
from django.utils.functional import cached_property
from storages.backends.s3boto3 import S3Boto3Storage


class S3ProtectedStorage(S3Boto3Storage):
    def __init__(self, **kwargs):
        super().__init__(
            bucket_name=settings.AWS_STORAGE_BUCKET_NAME,
            region_name=settings.AWS_S3_REGION_NAME,
            endpoint_url=settings.AWS_S3_ENDPOINT_URL,
            access_key=settings.AWS_ACCESS_KEY_ID,
            secret_key=settings.AWS_SECRET_ACCESS_KEY,
            default_acl="private",
            **kwargs,
        )

    def url(self, name):
        return ""


class LocalProtectedStorage(FileSystemStorage):
    def __init__(self, **kwargs):
        location = kwargs.pop("location", None)
        super().__init__(location=location, base_url=None, **kwargs)

    @cached_property
    def base_location(self):
        return self._value_or_setting(
            self._location,
            getattr(settings, "PROTECTED_MEDIA_ROOT", settings.MEDIA_ROOT),
        )

    def url(self, name):
        return ""


class ProtectedDocumentStorage(FileSystemStorage):
    """Stockage sécurisé qui sélectionne dynamiquement le backend."""

    def __init__(self, *args, **kwargs):
        self._init_args = args
        self._init_kwargs = kwargs
        self.backend = self._build_backend()
        super().__init__(*args, **kwargs)
        setting_changed.connect(self._on_setting_changed)

    def _build_backend(self):
        if getattr(settings, "USE_S3_STORAGE", False):
            return S3ProtectedStorage(*self._init_args, **self._init_kwargs)
        return LocalProtectedStorage(*self._init_args, **self._init_kwargs)

    def _on_setting_changed(self, setting, **kwargs):
        if setting in {
            "USE_S3_STORAGE",
            "PROTECTED_MEDIA_ROOT",
            "AWS_STORAGE_BUCKET_NAME",
            "AWS_S3_REGION_NAME",
            "AWS_S3_ENDPOINT_URL",
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
        }:
            self.backend = self._build_backend()

    def _save(self, name, content):
        return self.backend._save(name, content)  # noqa: SLF001

    def _open(self, name, mode="rb"):
        return self.backend._open(name, mode)  # noqa: SLF001

    def url(self, name):
        return self.backend.url(name)

    def exists(self, name):
        return self.backend.exists(name)

    def delete(self, name):
        return self.backend.delete(name)

    def deconstruct(self):
        return ("gradia.document.storages.ProtectedDocumentStorage", [], {})


# Instance réutilisable par les champs de modèle.
protected_document_storage = ProtectedDocumentStorage()
