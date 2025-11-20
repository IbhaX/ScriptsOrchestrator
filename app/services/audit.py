from sqlalchemy.orm import Session
import uuid
import json
from app.db.models.audit_log import AuditLog


class AuditService:
    @staticmethod
    def log(
        db: Session,
        actor_user_id: uuid.UUID,
        action: str,
        resource_type: str,
        resource_id: uuid.UUID,
        metadata: dict = None,
    ):
        entry = AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata=json.dumps(metadata) if metadata else None,
        )
        db.add(entry)
        db.commit()
