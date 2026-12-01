from sqlalchemy.orm import Session
from app.models import AuditLog

def record(db: Session, user_id: int | None, action: str, entity: str, record_id: int | None = None, details: str | None = None):
    db.add(AuditLog(user_id=user_id, action=action, entity=entity, record_id=record_id, details=details))
