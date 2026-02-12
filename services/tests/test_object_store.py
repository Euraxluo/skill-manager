import asyncio

import pytest
from botocore.exceptions import ClientError

from services.object_store import S3ObjectStore


def _client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code}}, "HeadObject")


class _HeadObjectClient:
    def __init__(self, error_code: str):
        self.error_code = error_code

    def head_object(self, **kwargs):
        raise _client_error(self.error_code)


def test_s3_object_store_exists_returns_false_for_not_found():
    store = S3ObjectStore(
        s3_client=_HeadObjectClient("404"),
        bucket_name="bucket",
        prefix="root",
    )
    exists = asyncio.run(store.exists("skills/default/a.txt"))
    assert exists is False


def test_s3_object_store_exists_raises_for_non_not_found_errors():
    store = S3ObjectStore(
        s3_client=_HeadObjectClient("AccessDenied"),
        bucket_name="bucket",
        prefix="root",
    )
    with pytest.raises(ClientError):
        asyncio.run(store.exists("skills/default/a.txt"))
