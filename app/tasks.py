from celery import Celery
from app.config import settings

celery_app = Celery("muse_ppt_tool", broker=settings.broker_url, backend=settings.redis_url)
celery_app.conf.update(task_acks_late=True, task_reject_on_worker_lost=True, worker_prefetch_multiplier=1)


@celery_app.task(name="run_pipeline")
def run_pipeline_task(task_id: str):
    from app.pipeline import run_pipeline
    run_pipeline(task_id)


def dispatch(task_id: str):
    """按 EXECUTION_MODE 分发：inline 同步执行 / celery 异步投递，并标记 outbox 已分发。"""
    from app.db import SessionLocal
    from app.models import OutboxEvent
    if settings.execution_mode == "celery":
        run_pipeline_task.delay(task_id)
    else:
        from app.pipeline import run_pipeline
        run_pipeline(task_id)
    db = SessionLocal()
    try:
        rows = db.query(OutboxEvent).filter_by(task_id=task_id, dispatched=False).all()
        for r in rows:
            r.dispatched = True
        db.commit()
    finally:
        db.close()
