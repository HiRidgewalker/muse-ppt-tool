import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas import CreateTaskRequest, LayoutType, SlideContent
from app.skeleton import build_skeleton
from app.render import count_slides, render_deck
from app.styles import get_style
from app.storage import get_storage

client = TestClient(app)


def test_page_count_validation():
    with pytest.raises(ValidationError):
        CreateTaskRequest(page_count=2, style_id="business", title="x")
    with pytest.raises(ValidationError):
        CreateTaskRequest(page_count=31, style_id="business", title="x")
    assert CreateTaskRequest(page_count=3, style_id="business", title="x").page_count == 3
    assert CreateTaskRequest(page_count=30, style_id="business", title="x").page_count == 30
    # API level also rejects
    r = client.post("/tasks", json={"page_count": 2, "style_id": "business", "title": "x"})
    assert r.status_code == 422


def test_skeleton_all_n():
    for n in range(3, 31):
        sk = build_skeleton(n)
        assert len(sk) == n
        assert sk[0] == LayoutType.COVER
        assert sk[-1] == LayoutType.CLOSING


def test_slide_validators():
    with pytest.raises(ValidationError):
        SlideContent(index=1, layout=LayoutType.TABLE, title="t")  # no table
    with pytest.raises(ValidationError):
        SlideContent(index=1, layout=LayoutType.BULLETS, title="t",
                     bullets=["a", "b", "c", "d", "e", "f"])
    with pytest.raises(ValidationError):
        SlideContent(index=1, layout=LayoutType.BULLETS, title="t", bullets=["x" * 41])
    with pytest.raises(ValidationError):
        SlideContent(index=1, layout=LayoutType.BULLETS, title="t", table=[["a"]])
    ok = SlideContent(index=1, layout=LayoutType.TABLE, title="t", table=[["a", "b"]])
    assert ok.table == [["a", "b"]]


def test_renderer_exact_slides():
    from app.llm import _mock_outline, _mock_slide
    sk = build_skeleton(5)
    outline = _mock_outline(sk, "测试主题", "材料内容")
    slides = [_mock_slide(it, "材料内容") for it in outline]
    data = render_deck(slides, get_style("business"))
    assert count_slides(data) == 5


def test_styles_endpoint():
    r = client.get("/styles")
    assert r.status_code == 200
    assert len(r.json()) >= 3


def test_e2e_pipeline():
    r = client.post("/tasks", json={
        "page_count": 5, "style_id": "tech", "title": "季度复盘",
        "material_text": "本季度收入增长，重点项目按期交付，下季度计划扩大市场覆盖。",
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "succeeded", body
    assert body["file_key"] == f"tasks/{body['id']}/deck.pptx"
    assert body["checksum"]
    assert get_storage().exists(body["file_key"])
    # poll + download
    g = client.get(f"/tasks/{body['id']}")
    assert g.json()["status"] == "succeeded"
    d = client.get(f"/tasks/{body['id']}/download")
    assert d.status_code == 200 and d.json()["url"]


def test_idempotency():
    headers = {"Idempotency-Key": "test-key-001"}
    payload = {"page_count": 3, "style_id": "minimal", "title": "幂等测试", "material_text": "abc"}
    r1 = client.post("/tasks", json=payload, headers=headers)
    r2 = client.post("/tasks", json=payload, headers=headers)
    assert r1.json()["id"] == r2.json()["id"]
