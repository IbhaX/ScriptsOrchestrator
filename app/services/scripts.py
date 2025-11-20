from sqlalchemy.orm import Session
from typing import List, Tuple, Optional
from croniter import croniter
from app.db.models.script import Script
from app.db.models.script_env import ScriptEnv
from app.db.models.script_tag import ScriptTag
from app.db.models.user import User
from app.schemas.script import ScriptCreate, ScriptUpdate, ScriptRead, ScriptEnvCreate, ScriptEnvRead, ScriptTagRead
from datetime import datetime
import uuid


class ScriptService:
    def __init__(self, db: Session):
        self.db = db

    def create(self, payload: ScriptCreate, created_by: uuid.UUID) -> ScriptRead:
        # Validate cron via croniter
        if payload.cron_schedule:
            croniter(payload.cron_schedule)  # raises ValueError if invalid
        script = Script(
            name=payload.name,
            description=payload.description,
            repo_url=payload.repo_url,
            branch=payload.branch,
            entrypoint=payload.entrypoint,
            cron_schedule=payload.cron_schedule,
            timeout_seconds=payload.timeout_seconds,
            container_image=payload.container_image,
            created_by=created_by,
        )
        self.db.add(script)
        self.db.flush()
        # Env
        for env in payload.env:
            self.db.add(
                ScriptEnv(
                    script_id=script.id,
                    key=env.key,
                    value=env.value,
                    is_secret=env.is_secret,
                )
            )
        # Tags
        for tag in payload.tags:
            self.db.add(ScriptTag(script_id=script.id, tag=tag))
        self.db.commit()
        return self._to_read(script)

    def get(self, script_id: str) -> Optional[ScriptRead]:
        script = self.db.query(Script).filter(Script.id == script_id).first()
        if not script:
            return None
        return self._to_read(script)

    def list(
        self,
        search: Optional[str] = None,
        tag: Optional[str] = None,
        enabled: Optional[bool] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[ScriptRead], int]:
        q = self.db.query(Script)
        if search:
            q = q.filter(Script.name.ilike(f"%{search}%"))
        if tag:
            q = q.join(ScriptTag).filter(ScriptTag.tag == tag)
        if enabled is not None:
            q = q.filter(Script.enabled == enabled)
        total = q.count()
        items = q.offset((page - 1) * page_size).limit(page_size).all()
        return [self._to_read(s) for s in items], total

    def update(self, script_id: str, payload: ScriptUpdate, updated_by: uuid.UUID) -> Optional[ScriptRead]:
        script = self.db.query(Script).filter(Script.id == script_id).first()
        if not script:
            return None
        update_data = payload.dict(exclude_unset=True)
        env = update_data.pop("env", None)
        tags = update_data.pop("tags", None)
        for k, v in update_data.items():
            setattr(script, k, v)
        script.updated_by = updated_by
        script.updated_at = datetime.utcnow()
        if env is not None:
            self.db.query(ScriptEnv).filter(ScriptEnv.script_id == script.id).delete()
            for e in env:
                self.db.add(
                    ScriptEnv(
                        script_id=script.id,
                        key=e.key,
                        value=e.value,
                        is_secret=e.is_secret,
                    )
                )
        if tags is not None:
            self.db.query(ScriptTag).filter(ScriptTag.script_id == script.id).delete()
            for t in tags:
                self.db.add(ScriptTag(script_id=script.id, tag=t))
        self.db.commit()
        return self._to_read(script)

    def delete(self, script_id: str) -> Optional[ScriptRead]:
        script = self.db.query(Script).filter(Script.id == script_id).first()
        if not script:
            return None
        self.db.delete(script)
        self.db.commit()
        return self._to_read(script)

    def _to_read(self, script: Script) -> ScriptRead:
        env_reads = [
            ScriptEnvRead(key=e.key, value=e.value if not e.is_secret else "***", is_secret=e.is_secret)
            for e in script.envs
        ]
        tag_reads = [ScriptTagRead(tag=t.tag) for t in script.tags]
        return ScriptRead(
            id=str(script.id),
            name=script.name,
            description=script.description,
            repo_url=script.repo_url,
            branch=script.branch,
            entrypoint=script.entrypoint,
            cron_schedule=script.cron_schedule,
            timeout_seconds=script.timeout_seconds,
            container_image=script.container_image,
            enabled=script.enabled,
            env=env_reads,
            tags=tag_reads,
            created_at=script.created_at,
            updated_at=script.updated_at,
        )
