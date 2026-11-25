"""Armazenamento de objetos (ADR-010): o navegador envia e baixa direto, por URL assinada.

Os módulos dependem de `ObjectStorage` (porta). A implementação vem do setting
DOCUMENT_STORAGE: S3 (SeaweedFS no desenvolvimento, Oracle Object Storage em
produção) ou memória (testes).
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

from django.conf import settings
from django.utils.module_loading import import_string


@dataclass(frozen=True, slots=True)
class ObjectInfo:
    size: int
    content_type: str


class ObjectStorage(Protocol):
    def presign_put(self, key: str, content_type: str, size: int, expires: int) -> str: ...
    def presign_get(self, key: str, download_name: str, expires: int) -> str: ...
    def head(self, key: str) -> ObjectInfo | None: ...
    def read(self, key: str, max_bytes: int) -> bytes: ...
    def delete(self, key: str) -> None: ...


class S3Storage:
    """Duas conexões: a interna (servidor) e a pública (URLs entregues ao navegador)."""

    def __init__(self) -> None:
        import boto3
        from botocore.config import Config

        common: dict[str, Any] = {
            "aws_access_key_id": settings.STORAGE_ACCESS_KEY,
            "aws_secret_access_key": settings.STORAGE_SECRET_KEY,
            "region_name": settings.STORAGE_REGION,
            "config": Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        }
        self.bucket = settings.STORAGE_BUCKET
        self.internal = boto3.client("s3", endpoint_url=settings.STORAGE_ENDPOINT, **common)
        self.public = boto3.client(
            "s3",
            endpoint_url=settings.STORAGE_PUBLIC_ENDPOINT or settings.STORAGE_ENDPOINT,
            **common,
        )
        self._bucket_ready = False

    def _ensure_bucket(self) -> None:
        if self._bucket_ready:
            return
        from botocore.exceptions import ClientError

        try:
            self.internal.head_bucket(Bucket=self.bucket)
        except ClientError:
            self.internal.create_bucket(Bucket=self.bucket)
        self._bucket_ready = True

    def presign_put(self, key: str, content_type: str, size: int, expires: int) -> str:
        self._ensure_bucket()
        url: str = self.public.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ContentType": content_type,
                "ContentLength": size,
            },
            ExpiresIn=expires,
        )
        return url

    def presign_get(self, key: str, download_name: str, expires: int) -> str:
        url: str = self.public.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentDisposition": f'attachment; filename="{download_name}"',
            },
            ExpiresIn=expires,
        )
        return url

    def head(self, key: str) -> ObjectInfo | None:
        from botocore.exceptions import ClientError

        try:
            res = self.internal.head_object(Bucket=self.bucket, Key=key)
        except ClientError:
            return None
        return ObjectInfo(
            size=int(res["ContentLength"]), content_type=str(res.get("ContentType", ""))
        )

    def read(self, key: str, max_bytes: int) -> bytes:
        res = self.internal.get_object(
            Bucket=self.bucket, Key=key, Range=f"bytes=0-{max_bytes - 1}"
        )
        data: bytes = res["Body"].read()
        return data

    def delete(self, key: str) -> None:
        self.internal.delete_object(Bucket=self.bucket, Key=key)


class MemoryStorage:
    """Para testes: guarda os objetos em memória e simula as URLs."""

    objects: dict[str, tuple[bytes, str]] = {}

    def presign_put(self, key: str, content_type: str, size: int, expires: int) -> str:
        return f"memory://put/{key}?expires={expires}"

    def presign_get(self, key: str, download_name: str, expires: int) -> str:
        return f"memory://get/{key}?name={download_name}&expires={expires}"

    def head(self, key: str) -> ObjectInfo | None:
        if key not in self.objects:
            return None
        data, content_type = self.objects[key]
        return ObjectInfo(size=len(data), content_type=content_type)

    def read(self, key: str, max_bytes: int) -> bytes:
        return self.objects[key][0][:max_bytes]

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    @classmethod
    def put(cls, key: str, data: bytes, content_type: str) -> None:
        cls.objects[key] = (data, content_type)


@lru_cache(maxsize=1)
def _storage(path: str) -> ObjectStorage:
    storage: ObjectStorage = import_string(path)()
    return storage


def get_storage() -> ObjectStorage:
    return _storage(settings.DOCUMENT_STORAGE)
