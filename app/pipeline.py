"""固定管线：步骤顺序由代码保证，LLM 只做内容生成。失败记录 step+error，可从失败步重跑。"""
import hashlib
from datetime import datetime, timezone
from app.db import SessionLocal
from app.models import PptTask
from app.schemas import OutlineItem, SlideContent
from app.skeleton import build_skeleton
from app.styles import get_style
from app import llm
from app.parsing import make_brief
from app.render import count_slides, render_deck
from app.storage import get_storage
from app.config import settings

PPTX_CT = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def _set(db, task, status, step):
    task.status = status; task.current_step = step
    db.commit()


def _fail(db, task, step, exc):
    task.status = "failed"; task.current_step = step
    task.error_step = step; task.error_msg = str(exc)[:2000]
    db.commit()


def run_pipeline(task_id: str):
    db = SessionLocal()
    try:
        task = db.get(PptTask, task_id)
        if task is None:
            return
        start_step = task.current_step if task.status == "failed" else None
        # 简化重入：失败后重跑整条管线（每步幂等：大纲/内容覆盖写、上传覆盖同一 key）
        try:
            # 1 parsing
            _set(db, task, "parsing", "parsing")
            task.brief = make_brief(task.material_text or task.title)
            db.commit()

            # 2 outlining
            _set(db, task, "outlining", "outlining")
            skeleton = build_skeleton(task.page_count)
            outline = llm.generate_outline(skeleton, task.title, task.brief or "")
            # 程序化补/裁，保证 len == N
            if len(outline) > task.page_count:
                outline = outline[:task.page_count]
            while len(outline) < task.page_count:
                i = len(outline) + 1
                outline.append(OutlineItem(index=i, layout=skeleton[i - 1], title=f"补充页{i}", intent="补充内容"))
            for i, it in enumerate(outline, start=1):
                it.index = i; it.layout = skeleton[i - 1]
            task.outline = [it.model_dump(mode="json") for it in outline]
            db.commit()

            # 3 generating：计数由 range(N) 保证
            _set(db, task, "generating", "generating")
            slides: list[SlideContent] = []
            for item in outline:
                slides.append(llm.generate_slide(item, task.brief or ""))
            task.slides = [s.model_dump(mode="json") for s in slides]
            db.commit()

            # 4 rendering + verify
            _set(db, task, "rendering", "rendering")
            data = render_deck(slides, get_style(task.style_id))
            n = count_slides(data)
            if n != task.page_count:
                raise RuntimeError(f"rendered slide count {n} != {task.page_count}")

            # 5 uploading + finalize（顺序保证：先上传校验，最后才落库 succeeded）
            _set(db, task, "uploading", "uploading")
            key = f"tasks/{task.id}/deck.pptx"
            storage = get_storage()
            storage.put_object(key, data, PPTX_CT)
            head = storage.head_object(key)
            if head["size"] != len(data):
                raise RuntimeError("uploaded size mismatch")
            checksum = hashlib.sha256(data).hexdigest()
            task.file_key = key; task.bucket = settings.minio_bucket
            task.file_size = len(data); task.checksum = checksum
            task.status = "succeeded"; task.current_step = "finalize"
            task.error_step = None; task.error_msg = None
            task.finished_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as e:
            step = task.current_step or "parsing"
            _fail(db, task, step, e)
            raise
    finally:
        db.close()
