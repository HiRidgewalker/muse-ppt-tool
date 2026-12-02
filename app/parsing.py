import io
from app.config import settings


def parse_file(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith((".txt", ".md")):
        return data.decode("utf-8", errors="ignore")
    if name.endswith(".pdf"):
        import fitz  # PyMuPDF
        doc = fitz.open(stream=data, filetype="pdf")
        return "\n".join(page.get_text() for page in doc)
    if name.endswith(".docx"):
        import docx
        d = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in d.paragraphs)
    raise ValueError(f"unsupported file type: {filename} (supported: .txt/.md/.pdf/.docx)")


def chunk_text(text: str, size: int = 2000, overlap: int = 200) -> list[str]:
    chunks, i = [], 0
    while i < len(text):
        chunks.append(text[i:i + size])
        i += max(1, size - overlap)
    return chunks or [""]


def make_brief(material: str) -> str:
    """超阈值才 Map-Reduce 摘要，否则原文即简报。"""
    if not material:
        return ""
    if len(material) <= settings.material_brief_threshold:
        return material
    from app.llm import summarize_text
    chunks = chunk_text(material)
    summaries = [summarize_text(c) for c in chunks]
    brief = "\n".join(summaries)
    if len(brief) > settings.material_brief_threshold:
        brief = summarize_text(brief)
    return brief
