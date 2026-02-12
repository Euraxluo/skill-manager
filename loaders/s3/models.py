
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
import asyncio


@dataclass
class SkillMetadata:
    s3_key: str
    etag: str
    last_modified: datetime
    skill_id: Optional[str] = None
    loaded: bool = False


@dataclass
class SkillIndex:
    skill_id: str
    s3_key: str
    etag: str
    size: int
    last_modified: datetime


@dataclass
class DownloadTask:
    skill_id: str
    priority: int  # 0=紧急, 1=高, 2=正常, 3=后台
    future: Optional[asyncio.Future]
    namespace: str = "default"
    
    def __lt__(self, other):
        """优先级队列排序: 优先级高的先执行"""
        return self.priority < other.priority
