from fastapi import Depends, FastAPI, Header, HTTPException
from sqlalchemy.orm import Session
from app.config import settings
from app.db import get_db, init_db
from app.models import OutboxEvent, PptTask
from app.schemas import CreateTaskRequest, TaskOut
from app.styles import STYLES
from app.storage import get_storage

app = FastAPI(title="muse-ppt-tool", version="0.1.0")


@app.on_event("startup")
def _startup():
    init_db()


@app.get("/health")
def health():
    return {"status": "ok", "llm_mock": settings.llm_mock, "execution_mode": settings.execution_mode}


@app.get("/styles")
def list_styles():
    return [s.to_dict() for s in STYLES.values()]


@app.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(req: CreateTaskRequest, db: Session = Depends(get_db),
                idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    if idempotency_key:
        existing = db.query(PptTask).filter_by(idempotency_key=idempotency_key).first()
        if existing:
            return existing
    task = PptTask(
        user_id=req.user_id, status="pending", current_step="create",
        style_id=req.style_id, page_count=req.page_count,
        title=req.topic or req.title, material_text=req.material_text,
        source_keys=[], idempotency_key=idempotency_key,
    )
    db.add(task)
    db.flush()  # get task.id within same transaction
    db.add(OutboxEvent(task_id=task.id, event_type="pipeline.requested"))
    db.commit()
    db.refresh(task)
    # 分发（inline 模式同步跑完，响应即终态；celery 模式异步）
    from app.tasks import dispatch
    try:
        dispatch(task.id)
    except Exception:
        # inline 管线已在内部把失败写入 DB；不要让接口 500 掩盖任务状态
        pass
    db.refresh(task)
    return task


@app.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: str, db: Session = Depends(get_db)):
    task = db.get(PptTask, task_id)
    if not task:
        raise HTTPException(404, "task not found")
    return task


@app.get("/tasks/{task_id}/download")
def download(task_id: str, db: Session = Depends(get_db)):
    task = db.get(PptTask, task_id)
    if not task:
        raise HTTPException(404, "task not found")
    if task.status != "succeeded" or not task.file_key:
        raise HTTPException(409, f"task not succeeded (status={task.status})")
    url = get_storage().presigned_url(task.file_key, expires_in=3600)
    return {"url": url, "expires_in": 3600, "file_key": task.file_key}


@app.post("/tasks/{task_id}/retry", response_model=TaskOut)
def retry_task(task_id: str, db: Session = Depends(get_db)):
    task = db.get(PptTask, task_id)
    if not task:
        raise HTTPException(404, "task not found")
    if task.status != "failed":
        raise HTTPException(409, f"only failed tasks can retry (status={task.status})")
    task.retry_count = (task.retry_count or 0) + 1
    task.status = "pending"; task.error_step = None; task.error_msg = None
    db.add(OutboxEvent(task_id=task.id, event_type="pipeline.retry"))
    db.commit(); db.refresh(task)
    from app.tasks import dispatch
    try:
        dispatch(task.id)
    except Exception:
        pass
    db.refresh(task)
    return task
