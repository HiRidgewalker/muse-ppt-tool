"""LLM 层：只走 OpenAI Chat Completion 协议（openai SDK + base_url 可配）。

结构化输出策略：json_object 模式 -> Pydantic 校验 -> 错误回喂重试<=2 -> 失败抛出。
LLM_MOCK=true 时用确定性假生成器，不发网络请求。
"""
import json
from app.config import settings
from app.schemas import LayoutType, OutlineItem, SlideContent


def _client():
    from openai import OpenAI
    return OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key or "sk-mock")


def _chat_json(system: str, user: str, schema_hint: str) -> dict:
    """Call chat.completions and parse JSON, with validation-error feedback handled by caller via retry wrapper."""
    client = _client()
    messages = [
        {"role": "system", "content": system + "\n只输出 JSON，不要输出其它文字。JSON 结构：" + schema_hint},
        {"role": "user", "content": user},
    ]
    last_err = None
    for attempt in range(3):
        try:
            resp = client.chat.completions.create(
                model=settings.llm_model,
                messages=messages,
                response_format={"type": "json_object"},
            )
            return json.loads(resp.choices[0].message.content or "{}")
        except Exception as e:  # parse / api error -> feed back once style
            last_err = e
            messages.append({"role": "user", "content": f"上次输出有误：{e}。请重新只输出合法 JSON。"})
    raise RuntimeError(f"LLM call failed after retries: {last_err}")


def _validate_with_retry(kind: str, raw_fn, validate_fn):
    """raw_fn(feedback:str|None) -> dict ; validate_fn(dict) -> model. Retry <=2 with error feedback."""
    feedback = None
    last_err = None
    for _ in range(3):
        raw = raw_fn(feedback)
        try:
            return validate_fn(raw)
        except Exception as e:
            last_err = e
            feedback = str(e)
    raise RuntimeError(f"{kind} validation failed after retries: {last_err}")


# ---------- mock generators (deterministic) ----------

def _mock_outline(skeleton, title, brief):
    items = []
    for i, layout in enumerate(skeleton, start=1):
        if layout == LayoutType.COVER:
            t = title[:30]
        elif layout == LayoutType.AGENDA:
            t = "目录"
        elif layout == LayoutType.SECTION:
            t = f"第{(i // 3) + 1}部分"
        elif layout == LayoutType.CLOSING:
            t = "总结与展望"
        else:
            t = f"{title[:12]}要点{i}"
        items.append(OutlineItem(index=i, layout=layout, title=t[:30], intent=f"围绕{t}展开", source_chunk_ids=[0]))
    return items


def _mock_slide(item: OutlineItem, brief: str) -> SlideContent:
    snippet = (brief or item.intent or item.title).strip().replace("\n", " ")
    base = {
        "index": item.index, "layout": item.layout, "title": item.title[:30],
        "speaker_notes": f"讲解要点：{item.intent}"[:200],
    }
    if item.layout == LayoutType.TABLE:
        base["table"] = [["指标", "数值"], ["覆盖率", "92%"], ["增长率", "18%"]]
    elif item.layout == LayoutType.CHART:
        base["chart_series"] = {"categories": ["一季度", "二季度", "三季度"], "values": [12, 19, 15], "name": "示例数据"}
    elif item.layout == LayoutType.TWO_COLUMN:
        base["bullets"] = ["左侧：现状与问题"]
        base["body"] = "右侧：方案与收益"
    elif item.layout in (LayoutType.COVER, LayoutType.CLOSING, LayoutType.SECTION, LayoutType.AGENDA, LayoutType.QUOTE):
        base["body"] = snippet[:120] or item.title
    elif item.layout == LayoutType.IMAGE_TEXT:
        base["bullets"] = [f"{item.title}关键点一", f"{item.title}关键点二"]
        base["image_prompt"] = f"illustration for {item.title}"
    else:
        base["bullets"] = [f"{item.title}要点一", f"{item.title}要点二", f"{item.title}要点三"]
    return SlideContent(**base)


def _mock_summarize(text: str) -> str:
    return text[:500]


# ---------- public API ----------

def summarize_text(text: str) -> str:
    if settings.llm_mock:
        return _mock_summarize(text)
    data = _chat_json("你是文档摘要助手。", f"请摘要以下内容，保留关键数字与结论：\n{text[:4000]}", '{"summary": "..."}')
    return str(data.get("summary") or text[:500])


def generate_outline(skeleton, title: str, brief: str) -> list[OutlineItem]:
    if settings.llm_mock:
        return _mock_outline(skeleton, title, brief)
    slots = [{"index": i + 1, "layout": l.value} for i, l in enumerate(skeleton)]

    def raw_fn(feedback):
        user = f"标题：{title}\n材料简报：{brief[:4000]}\n版式骨架（不可增减页）：{json.dumps(slots, ensure_ascii=False)}"
        if feedback:
            user += f"\n上次校验错误：{feedback}，请修正。"
        return _chat_json("你是PPT大纲助手，为每个骨架槽位填标题与意图。", user,
                          '{"items":[{"index":1,"layout":"cover","title":"<=30字","intent":"<=100字","source_chunk_ids":[]}]}')

    def validate(raw):
        items_raw = raw.get("items", raw if isinstance(raw, list) else [])
        items = [OutlineItem(**it) for it in items_raw]
        # enforce skeleton layouts/order programmatically
        fixed = []
        for it, layout in zip(items, skeleton):
            fixed.append(OutlineItem(index=it.index, layout=layout, title=it.title[:30], intent=it.intent[:100], source_chunk_ids=it.source_chunk_ids))
        if len(fixed) != len(skeleton):
            raise ValueError(f"outline len {len(fixed)} != {len(skeleton)}")
        return fixed

    return _validate_with_retry("outline", raw_fn, validate)


def generate_slide(item: OutlineItem, brief: str) -> SlideContent:
    if settings.llm_mock:
        return _mock_slide(item, brief)

    def raw_fn(feedback):
        user = (f"页序号{ item.index}，版式{item.layout.value}，标题{item.title}，意图{item.intent}\n"
                f"材料简报：{brief[:3000]}\n生成这一页的详细内容。bullets<=5条每条<=40字；"
                f"table版式必须给table；chart版式必须给chart_series(categories/values)；其它版式不要给table/chart_series。")
        if feedback:
            user += f"\n上次校验错误：{feedback}，请修正。"
        return _chat_json("你是PPT内容助手，只生成一页。", user,
                          '{"index":1,"layout":"bullets","title":"","bullets":[],"body":null,"table":null,"chart_series":null,"speaker_notes":""}')

    def validate(raw):
        raw["index"] = item.index
        raw["layout"] = item.layout.value
        if "title" in raw:
            raw["title"] = str(raw["title"])[:30]
        return SlideContent(**raw)

    return _validate_with_retry("slide", raw_fn, validate)
