from __future__ import annotations

import asyncio
import json
import shutil
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Optional

try:
    from botocore.exceptions import ClientError
except Exception:  # pragma: no cover - optional dependency path
    ClientError = Exception  # type: ignore[assignment]


class ObjectStore(ABC):
    @abstractmethod
    async def exists(self, key: str) -> bool:
        pass

    @abstractmethod
    async def put_text(self, key: str, content: str) -> None:
        pass

    @abstractmethod
    async def put_bytes(self, key: str, content: bytes) -> None:
        pass

    @abstractmethod
    async def put_json(self, key: str, data: dict) -> None:
        pass

    @abstractmethod
    async def read_text(self, key: str) -> str:
        pass

    @abstractmethod
    async def read_bytes(self, key: str) -> bytes:
        pass

    @abstractmethod
    async def copy_object(self, src_key: str, dest_key: str) -> None:
        pass

    @abstractmethod
    async def delete_prefix(self, prefix: str) -> None:
        pass

    @abstractmethod
    async def list_objects(self, prefix: str) -> List[str]:
        pass

    @abstractmethod
    def location_for_key(self, key: str) -> str:
        pass


class LocalObjectStore(ObjectStore):
    def __init__(self, root_dir: Path):
        self.root_dir = root_dir
        self.root_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _normalize_key(key: str) -> str:
        normalized = key.replace("\\", "/").lstrip("/")
        if not normalized:
            raise ValueError("Empty object key")
        parts = [part for part in normalized.split("/") if part]
        if any(part in (".", "..") for part in parts):
            raise ValueError(f"Invalid object key: {key}")
        return "/".join(parts)

    def key_to_path(self, key: str) -> Path:
        return self.root_dir / self._normalize_key(key)

    async def exists(self, key: str) -> bool:
        return await asyncio.to_thread(self.key_to_path(key).exists)

    async def put_text(self, key: str, content: str) -> None:
        path = self.key_to_path(key)
        await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_text, content, "utf-8")

    async def put_bytes(self, key: str, content: bytes) -> None:
        path = self.key_to_path(key)
        await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_bytes, content)

    async def put_json(self, key: str, data: dict) -> None:
        await self.put_text(key, json.dumps(data, ensure_ascii=False))

    async def read_text(self, key: str) -> str:
        return await asyncio.to_thread(self.key_to_path(key).read_text, "utf-8")

    async def read_bytes(self, key: str) -> bytes:
        return await asyncio.to_thread(self.key_to_path(key).read_bytes)

    async def copy_object(self, src_key: str, dest_key: str) -> None:
        src = self.key_to_path(src_key)
        dst = self.key_to_path(dest_key)
        await asyncio.to_thread(dst.parent.mkdir, parents=True, exist_ok=True)
        content = await asyncio.to_thread(src.read_bytes)
        await asyncio.to_thread(dst.write_bytes, content)

    async def delete_prefix(self, prefix: str) -> None:
        prefix_path = self.key_to_path(prefix)
        if await asyncio.to_thread(prefix_path.exists):
            await asyncio.to_thread(shutil.rmtree, prefix_path)

    async def list_objects(self, prefix: str) -> List[str]:
        prefix_path = self.key_to_path(prefix)
        if not await asyncio.to_thread(prefix_path.exists):
            return []

        def _list() -> List[str]:
            out: List[str] = []
            for p in prefix_path.rglob("*"):
                if p.is_file():
                    out.append(p.relative_to(self.root_dir).as_posix())
            out.sort()
            return out

        return await asyncio.to_thread(_list)

    def location_for_key(self, key: str) -> str:
        return str(self.key_to_path(key))


class S3ObjectStore(ObjectStore):
    def __init__(self, s3_client, bucket_name: str, prefix: str = ""):
        self.s3_client = s3_client
        self.bucket_name = bucket_name
        self.prefix = prefix.strip("/") + "/" if prefix else ""

    @staticmethod
    def _normalize_key(key: str) -> str:
        normalized = key.replace("\\", "/").lstrip("/")
        if not normalized:
            raise ValueError("Empty object key")
        parts = [part for part in normalized.split("/") if part]
        if any(part in (".", "..") for part in parts):
            raise ValueError(f"Invalid object key: {key}")
        return "/".join(parts)

    def _full_key(self, key: str) -> str:
        return f"{self.prefix}{self._normalize_key(key)}"

    async def exists(self, key: str) -> bool:
        full = self._full_key(key)
        try:
            await asyncio.to_thread(self.s3_client.head_object, Bucket=self.bucket_name, Key=full)
            return True
        except ClientError as e:
            response = getattr(e, "response", {}) or {}
            code = str(response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise

    async def put_text(self, key: str, content: str) -> None:
        await asyncio.to_thread(
            self.s3_client.put_object,
            Bucket=self.bucket_name,
            Key=self._full_key(key),
            Body=content,
            ContentType="text/plain",
        )

    async def put_bytes(self, key: str, content: bytes) -> None:
        await asyncio.to_thread(
            self.s3_client.put_object,
            Bucket=self.bucket_name,
            Key=self._full_key(key),
            Body=content,
            ContentType="application/octet-stream",
        )

    async def put_json(self, key: str, data: dict) -> None:
        await asyncio.to_thread(
            self.s3_client.put_object,
            Bucket=self.bucket_name,
            Key=self._full_key(key),
            Body=json.dumps(data, ensure_ascii=False),
            ContentType="application/json",
        )

    async def read_text(self, key: str) -> str:
        resp = await asyncio.to_thread(
            self.s3_client.get_object,
            Bucket=self.bucket_name,
            Key=self._full_key(key),
        )
        return await asyncio.to_thread(lambda: resp["Body"].read().decode("utf-8"))

    async def read_bytes(self, key: str) -> bytes:
        resp = await asyncio.to_thread(
            self.s3_client.get_object,
            Bucket=self.bucket_name,
            Key=self._full_key(key),
        )
        return await asyncio.to_thread(lambda: resp["Body"].read())

    async def copy_object(self, src_key: str, dest_key: str) -> None:
        await asyncio.to_thread(
            self.s3_client.copy_object,
            Bucket=self.bucket_name,
            CopySource={"Bucket": self.bucket_name, "Key": self._full_key(src_key)},
            Key=self._full_key(dest_key),
        )

    async def delete_prefix(self, prefix: str) -> None:
        keys = await self.list_objects(prefix)
        if not keys:
            return
        objects = [{"Key": self._full_key(key)} for key in keys]
        # batch delete up to 1000 each request
        for i in range(0, len(objects), 1000):
            batch = objects[i : i + 1000]
            await asyncio.to_thread(
                self.s3_client.delete_objects,
                Bucket=self.bucket_name,
                Delete={"Objects": batch, "Quiet": True},
            )

    async def list_objects(self, prefix: str) -> List[str]:
        full_prefix = self._full_key(prefix)
        paginator = self.s3_client.get_paginator("list_objects_v2")

        def _list() -> List[str]:
            out: List[str] = []
            for page in paginator.paginate(Bucket=self.bucket_name, Prefix=full_prefix):
                for obj in page.get("Contents", []):
                    key = obj["Key"]
                    if key.startswith(self.prefix):
                        key = key[len(self.prefix) :]
                    out.append(key)
            out.sort()
            return out

        return await asyncio.to_thread(_list)

    def location_for_key(self, key: str) -> str:
        return f"s3://{self.bucket_name}/{self._full_key(key)}"
