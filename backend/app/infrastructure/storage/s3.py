"""Object storage (S3 API). Works with SeaweedFS locally and any S3-compatible server later.

boto3 is a blocking library, so callers in async code wrap these calls in
`asyncio.to_thread(...)`. The worker (plain sync code) calls them directly.
"""

import logging
import time
from collections.abc import Iterator
from typing import IO, Any

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ConnectionError as NoConnection
from botocore.exceptions import HTTPClientError, IncompleteReadError

from app.core.config import get_settings

log = logging.getLogger(__name__)

# Seconds a background job waits before it asks again when the storage does not answer (a
# restart takes about this long). A person's request does not wait: they can press again.
JOB_WAITS = (1.0, 2.0, 4.0, 8.0, 15.0)


class Storage:
    def __init__(self, bucket: str | None = None, waits: tuple[float, ...] = ()) -> None:
        s = get_settings()
        self._waits = waits
        self.bucket = bucket or s.s3_bucket
        self._client: Any = boto3.client(
            "s3",
            endpoint_url=s.s3_endpoint_url,
            aws_access_key_id=s.s3_access_key,
            aws_secret_access_key=s.s3_secret_key.get_secret_value(),
            region_name=s.s3_region,
            config=BotoConfig(retries={"max_attempts": 3, "mode": "standard"}),
        )

    def ensure_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=self.bucket)
        except self._client.exceptions.ClientError:
            self._client.create_bucket(Bucket=self.bucket)

    def put(self, key: str, fileobj: IO[bytes], content_type: str) -> None:
        self._client.upload_fileobj(
            fileobj, self.bucket, key, ExtraArgs={"ContentType": content_type}
        )

    def read(self, key: str) -> bytes:
        for wait in self._waits:
            try:
                return self._read(key)
            except (NoConnection, HTTPClientError, IncompleteReadError) as exc:
                # a file that is missing is another error, and asking again would not help
                log.warning("storage did not answer (%s), again in %s s", type(exc).__name__, wait)
                time.sleep(wait)
        return self._read(key)

    def _read(self, key: str) -> bytes:
        return bytes(self._client.get_object(Bucket=self.bucket, Key=key)["Body"].read())

    def iter_chunks(self, key: str, chunk_size: int = 1024 * 1024) -> Iterator[bytes]:
        """Yields the file 1 MB at a time, so a large scan never sits whole in memory."""
        body = self._client.get_object(Bucket=self.bucket, Key=key)["Body"]
        try:
            yield from body.iter_chunks(chunk_size)
        finally:
            body.close()

    def size(self, key: str) -> int:
        return int(self._client.head_object(Bucket=self.bucket, Key=key)["ContentLength"])

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self.bucket, Key=key)

    def exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self.bucket, Key=key)
        except self._client.exceptions.ClientError:
            return False
        return True


# Files made by "Create tender" live under this prefix and belong to the draft. A generated
# tender's documents point to them (one stored copy), so deleting a tender document must never
# delete one of these files.
DRAFT_FILES = "tender-drafts/"


def is_draft_file(key: str) -> bool:
    return key.startswith(DRAFT_FILES)


def get_storage() -> Storage:
    """FastAPI dependency. Tests override it to use a separate test bucket."""
    return Storage()


def head_bucket() -> None:
    s = get_settings()
    client = boto3.client(
        "s3",
        endpoint_url=s.s3_endpoint_url,
        aws_access_key_id=s.s3_access_key,
        aws_secret_access_key=s.s3_secret_key.get_secret_value(),
        region_name=s.s3_region,
        config=BotoConfig(connect_timeout=2, read_timeout=2, retries={"max_attempts": 1}),
    )
    client.head_bucket(Bucket=s.s3_bucket)  # checks credentials AND that the bucket exists
