"""S3-compatible document storage with signed, expiring URLs.

Private documents (licences, identity docs) are only reachable through short-lived signed URLs.
Only logos and pharmacist photos are marked public.
"""
import hashlib
import io
import socket
import time
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from ..config import get_settings
from ..security import sign_storage_key

ALLOWED = {
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG",
    "image/webp": b"RIFF",
    "application/pdf": b"%PDF",
}


def _scan_clamav(data: bytes) -> str:
    host = get_settings().clamav_host
    if not host:
        return "not_scanned"
    h, _, p = host.partition(":")
    with socket.create_connection((h, int(p or 3310)), timeout=10) as s:
        s.sendall(b"zINSTREAM\0")
        for i in range(0, len(data), 8192):
            chunk = data[i:i + 8192]
            s.sendall(len(chunk).to_bytes(4, "big") + chunk)
        s.sendall(b"\0\0\0\0")
        resp = s.recv(4096)
    return "clean" if b"OK" in resp and b"FOUND" not in resp else "infected"


async def read_and_validate(file: UploadFile) -> tuple[bytes, str]:
    from ..config import storage_problem
    if prob := storage_problem():
        raise HTTPException(503, detail={"code": "storage_not_configured", "message": prob})
    s = get_settings()
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, detail={"code": "file_too_large", "message": f"Max {s.max_upload_mb} MB"})
    ctype = file.content_type or ""
    magic = ALLOWED.get(ctype)
    if magic is None or not data.startswith(magic):
        raise HTTPException(415, detail={"code": "bad_file_type", "message": "Upload a JPG, PNG, WEBP or PDF file"})
    status = _scan_clamav(data)
    if status == "infected":
        raise HTTPException(422, detail={"code": "malware_detected", "message": "File rejected by malware scan"})
    return data, status


class Storage:
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...
    def signed_url(self, key: str, base: str) -> str: ...


class LocalStorage(Storage):
    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if not str(p).startswith(str(self.root.resolve())):
            raise ValueError("bad key")
        return p

    def put(self, key, data, content_type):
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, key):
        return self._path(key).read_bytes()

    def signed_url(self, key, base):
        exp = int(time.time()) + get_settings().signed_url_ttl_seconds
        return f"{base}/api/v1/files/{key}?exp={exp}&sig={sign_storage_key(key, exp)}"


class S3Storage(Storage):
    def __init__(self):
        import boto3

        s = get_settings()
        self.bucket = s.s3_bucket
        self.client = boto3.client("s3", endpoint_url=s.s3_endpoint_url or None, region_name=s.s3_region)

    def put(self, key, data, content_type):
        self.client.upload_fileobj(io.BytesIO(data), self.bucket, key,
                                   ExtraArgs={"ContentType": content_type, "ServerSideEncryption": "AES256"})

    def get(self, key):
        buf = io.BytesIO()
        self.client.download_fileobj(self.bucket, key, buf)
        return buf.getvalue()

    def signed_url(self, key, base):
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=get_settings().signed_url_ttl_seconds)


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        s = get_settings()
        _storage = S3Storage() if s.storage_backend == "s3" else LocalStorage(s.storage_local_dir)
    return _storage


def make_key(tenant_id, kind: str, content_type: str) -> str:
    ext = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "application/pdf": "pdf"}[content_type]
    return f"tenants/{tenant_id}/{kind}/{uuid.uuid4().hex}.{ext}"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()
