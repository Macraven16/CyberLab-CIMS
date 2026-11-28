"""Evidence object storage: local MinIO (S3-compatible) or a local directory fallback.

Files are streamed once; SHA-256 and MD5 are computed server-side while reading.
"""
import hashlib
import io
import os
import re
import tempfile
import uuid

from fastapi import HTTPException, UploadFile

from .config import settings

_minio = None


def _client():
    global _minio
    if _minio is None:
        from minio import Minio
        _minio = Minio(settings.MINIO_ENDPOINT, access_key=settings.MINIO_ACCESS_KEY,
                       secret_key=settings.MINIO_SECRET_KEY, secure=False)
        if not _minio.bucket_exists(settings.MINIO_BUCKET):
            _minio.make_bucket(settings.MINIO_BUCKET)
    return _minio


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(name or "file"))[:120] or "file"


def store_upload(upload: UploadFile, prefix: str) -> dict:
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    sha, md5, size = hashlib.sha256(), hashlib.md5(), 0
    with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as tmp:
        while chunk := upload.file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, {"code": "TOO_LARGE", "message": f"Local test mode accepts files up to {settings.MAX_UPLOAD_MB} MB"})
            sha.update(chunk)
            md5.update(chunk)
            tmp.write(chunk)
        tmp.seek(0)
        key = f"{prefix}/{uuid.uuid4().hex[:12]}_{_safe(upload.filename)}"
        if settings.STORAGE_BACKEND == "minio":
            _client().put_object(settings.MINIO_BUCKET, key, tmp, size,
                                 content_type=upload.content_type or "application/octet-stream")
            uri, backend = f"s3://{settings.MINIO_BUCKET}/{key}", "minio"
        else:
            path = os.path.join(settings.FS_STORE_PATH, key)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as out:
                while chunk := tmp.read(1024 * 1024):
                    out.write(chunk)
            uri, backend = f"file://{os.path.abspath(path)}", "filesystem"
    return {"filename": _safe(upload.filename), "size_bytes": size, "sha256": sha.hexdigest(),
            "md5": md5.hexdigest(), "storage_uri": uri, "storage_backend": backend}


def store_bytes(data: bytes, prefix: str, filename: str, content_type: str = "application/pdf") -> dict:
    """Store an exact byte sequence (e.g. an issued court report) and return its hashes + URI."""
    class _U:  # minimal UploadFile stand-in
        def __init__(self):
            self.filename, self.content_type, self.file = filename, content_type, io.BytesIO(data)
    return store_upload(_U(), prefix)


def read_stored(uri: str) -> bytes:
    return b"".join(open_stored(uri))


def open_stored(uri: str):
    """Return (iterator_of_bytes) for a stored object."""
    if uri.startswith("s3://"):
        bucket, key = uri[5:].split("/", 1)
        resp = _client().get_object(bucket, key)

        def gen():
            try:
                yield from resp.stream(1024 * 1024)
            finally:
                resp.close()
                resp.release_conn()
        return gen()
    if uri.startswith("file://"):
        path = uri[7:]

        def gen():
            with open(path, "rb") as fh:
                while chunk := fh.read(1024 * 1024):
                    yield chunk
        return gen()
    raise HTTPException(404, {"code": "NOT_FOUND", "message": "Unknown storage URI"})
