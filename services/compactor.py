"""
Journal Compactor for Skill Backend
Merges snapshot and journal files to prevent infinite startup time.
"""
import asyncio
import json
import time
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any

from loaders.models import SkillSummary, JournalEntry, JournalAction, IndexSnapshot
from loaders.s3.s3_loader import SplitBrainS3Loader

logger = logging.getLogger(__name__)

class JournalCompactor:
    
    def __init__(self, loader: SplitBrainS3Loader):
        self.loader = loader
        self.s3 = loader.s3_client
        self.bucket = loader.bucket_name
        self.prefix = loader.prefix
        
    async def compact(self) -> int:
        """
        Executes the compaction process:
        1. Load current Snapshot
        2. List & Load ALL Journals
        3. Merge
        4. Write new Snapshot
        5. Archive Journals
        """
        logger.info("Starting Journal Compaction...")
        start_time = time.time()
        
        # 1. Load Snapshot
        snapshot_key = f"{self.prefix}system/index_snapshot.json"
        
        current_skills: Dict[tuple[str, str], SkillSummary] = {}

        def _normalize_namespace(namespace: str | None) -> str:
            return (namespace or "default").strip() or "default"
        
        try:
            resp = await asyncio.to_thread(self.s3.get_object, Bucket=self.bucket, Key=snapshot_key)
            content = await asyncio.to_thread(lambda: resp['Body'].read().decode('utf-8'))
            snapshot = IndexSnapshot(**json.loads(content))
            for s in snapshot.skills:
                current_skills[(_normalize_namespace(s.namespace), s.id)] = s
        except Exception as e:
            logger.warning(f"Could not load snapshot (might be first run): {e}")
            
        # 2. List & Load Journals
        journal_prefix = f"{self.prefix}system/journal/"
        processed_keys = []
        
        paginator = self.s3.get_paginator('list_objects_v2')
        pages = paginator.paginate(Bucket=self.bucket, Prefix=journal_prefix, Delimiter='/')
        
        journal_keys = []
        for page in pages:
            if 'Contents' in page:
                for obj in page['Contents']:
                    if obj['Key'].endswith('.json') and '/archive/' not in obj['Key']:
                        journal_keys.append(obj['Key'])
        
        if not journal_keys:
            logger.info("No journals to compact.")
            return 0
            
        # Download and Merge
        async def fetch_entry(key):
            try:
                r = await asyncio.to_thread(self.s3.get_object, Bucket=self.bucket, Key=key)
                c = await asyncio.to_thread(lambda: r['Body'].read().decode('utf-8'))
                return key, JournalEntry(**json.loads(c))
            except Exception as ex:
                logger.error(f"Error reading journal {key}: {ex}")
                return key, None

        tasks = [fetch_entry(k) for k in journal_keys]
        results = await asyncio.gather(*tasks)
        
        # Filter and Sort
        valid_entries: List[tuple[str, JournalEntry]] = []
        for key, entry in results:
            if entry:
                valid_entries.append((key, entry))
                
        # Sort by timestamp
        valid_entries.sort(key=lambda x: x[1].timestamp)
        
        # 3. Merge In-Memory
        for journal_key, entry in valid_entries:
            try:
                payload = entry.payload_dict()
                namespace = _normalize_namespace(entry.namespace)
                if entry.action == JournalAction.DELETE:
                    skill_key = (namespace, entry.skill_id)
                    current_skills.pop(skill_key, None)
                else:
                    skill_key = (namespace, entry.skill_id)
                    existing = current_skills.get(skill_key)

                    merged: Dict[str, Any] = {}
                    if existing:
                        merged.update(existing.model_dump(mode="json"))
                    merged.update(payload)
                    merged["id"] = entry.skill_id
                    merged["namespace"] = namespace

                    if not merged.get("name"):
                        merged["name"] = existing.name if existing else entry.skill_id
                    if not merged.get("description"):
                        merged["description"] = existing.description if existing else ""
                    if not merged.get("when_to_use"):
                        merged["when_to_use"] = existing.when_to_use if existing else ""
                    if "tags" not in merged or merged["tags"] is None:
                        merged["tags"] = list(existing.tags) if existing else []
                    if not merged.get("latest_version"):
                        merged["latest_version"] = existing.latest_version if existing else "latest"
                    if not merged.get("s3_key"):
                        merged["s3_key"] = (
                            existing.s3_key if existing else f"skills/{namespace}/{entry.skill_id}/latest/SKILL.md"
                        )
                    if not merged.get("updated_at"):
                        merged["updated_at"] = (
                            existing.updated_at.isoformat() if existing else datetime.now(timezone.utc).isoformat()
                        )

                    summary = SkillSummary(**merged)
                    current_skills[skill_key] = summary

                processed_keys.append(journal_key)
            except Exception as ex:
                logger.warning(
                    "Skipping invalid journal entry for skill '%s' (%s): %s",
                    entry.skill_id,
                    entry.action,
                    ex,
                )
            
        # 4. Write New Snapshot
        new_snapshot = IndexSnapshot(
            version=datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S"),
            generated_at=datetime.now(timezone.utc),
            total_skills=len(current_skills),
            skills=list(current_skills.values())
        )
        
        await asyncio.to_thread(
            self.s3.put_object,
            Bucket=self.bucket,
            Key=snapshot_key,
            Body=new_snapshot.model_dump_json(),
            ContentType='application/json'
        )
        logger.info(f"Wrote new snapshot with {len(current_skills)} skills")
        
        # 5. Archive Journals
        # Move processed keys to archive/ folder
        # Copy then Delete
        archive_tasks = []
        for key in processed_keys:
            archive_key = key.replace("system/journal/", "system/journal/archive/")
            archive_tasks.append(self._archive_file(key, archive_key))
            
        await asyncio.gather(*archive_tasks)
        
        logger.info(f"Compaction finished in {time.time() - start_time:.2f}s. Archived {len(processed_keys)} files.")
        
        # Trigger reload on loader if shared?
        # self.loader.index = current_skills # Optional: instant update
        return len(processed_keys)

    async def _archive_file(self, src_key, dest_key):
        try:
            await asyncio.to_thread(
                self.s3.copy_object,
                Bucket=self.bucket,
                CopySource={'Bucket': self.bucket, 'Key': src_key},
                Key=dest_key
            )
            await asyncio.to_thread(
                self.s3.delete_object,
                Bucket=self.bucket,
                Key=src_key
            )
        except Exception as e:
            logger.error(f"Failed to archive {src_key}: {e}")
