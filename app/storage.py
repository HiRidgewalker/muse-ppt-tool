"""存储抽象：S3/MinIO（boto3） / memory（测试） / local（本地目录）。DB 只存 object key。"""
import os
from abc import ABC, abstractmethod
from app.config import settings


class Storage(ABC):
    @abstractmethod
    def put_object(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None: ...
    @abstractmethod
    def head_object(self, key: str) -> dict: ...  # {"size": int}
    @abstractmethod
    def presigned_url(self, key: str, expires_in: int = 3600) -> str: ...
    @abstractmethod
    def exists(self, key: str) -> bool: ...


class MemoryStorage(Storage):
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def put_object(self, key, data, content_type="application/octet-stream"):
        self.objects[key] = data

    def head_object(self, key):
        if key not in self.objects:
            raise FileNotFoundError(key)
        return {"size": len(self.objects[key])}

    def presigned_url(self, key, expires_in=3600):
        return f"memory://{settings.minio_bucket}/{key}?expires_in={expires_in}"

    def exists(self, key):
        return key in self.objects


class LocalStorage(Storage):
    def __init__(self, base: str | None = None):
        self.base = base or settings.local_storage_dir
        os.makedirs(self.base, exist_ok=True)

    def _path(self, key):
        return os.path.join(self.base, key)

    def put_object(self, key, data, content_type="application/octet-stream"):
        p = self._path(key)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)

    def head_object(self, key):
        p = self._path(key)
        if not os.path.exists(p):
            raise FileNotFoundError(key)
        return {"size": os.path.getsize(p)}

    def presigned_url(self, key, expires_in=3600):
        return f"file://{os.path.abspath(self._path(key))}"

    def exists(self, key):
        return os.path.exists(self._path(key))


class S3Storage(Storage):
    def __init__(self):
        import boto3
        endpoint = settings.minio_endpoint
        if not endpoint.startswith("http"):
            endpoint = ("https://" if settings.minio_secure else "http://") + endpoint
        self.client = boto3.client(
            "s3", endpoint_url=endpoint,
            aws_access_key_id=settings.minio_access_key,
            aws_secret_access_key=settings.minio_secret_key,
        )
        self.bucket = settings.minio_bucket

    def _ensure_bucket(self):
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except Exception:
            self.client.create_bucket(Bucket=self.bucket)

    def put_object(self, key, data, content_type="application/octet-stream"):
        self._ensure_bucket()
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def head_object(self, key):
        r = self.client.head_object(Bucket=self.bucket, Key=key)
        return {"size": r["ContentLength"]}

    def presigned_url(self, key, expires_in=3600):
        return self.client.generate_presigned_url("get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=expires_in)

    def exists(self, key):
        try:
            self.head_object(key)
            return True
        except Exception:
            return False


_memory_singleton = MemoryStorage()


def get_storage() -> Storage:
    backend = settings.storage_backend.lower()
    if backend == "memory":
        return _memory_singleton
    if backend == "local":
        return LocalStorage()
    return S3Storage()
