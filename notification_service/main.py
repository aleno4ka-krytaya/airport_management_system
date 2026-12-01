from fastapi import FastAPI
from pydantic import BaseModel, Field
from datetime import datetime, timezone

app = FastAPI(title="Airport Notification Service")
queue = []

class Notification(BaseModel):
    recipient: str = Field(min_length=3, max_length=160)
    subject: str = Field(min_length=2, max_length=160)
    message: str = Field(min_length=2, max_length=2000)

@app.get("/health")
def health():
    return {"status": "ok", "queued": len(queue)}

@app.post("/notifications", status_code=202)
def enqueue(item: Notification):
    record = item.model_dump()
    record["created_at"] = datetime.now(timezone.utc).isoformat()
    record["status"] = "QUEUED"
    queue.append(record)
    return {"status": "QUEUED", "queue_id": len(queue)}
