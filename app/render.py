"""python-pptx 渲染：16:9，空白版式 + 形状/文本框绘制，一版式一函数。"""
import io
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE
from pptx.chart.data import ChartData
from pptx.enum.chart import XL_CHART_TYPE
from app.schemas import LayoutType, SlideContent
from app.styles import Style

W, H = 13.333, 7.5


def _blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def _bg(slide, style: Style):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = style.rgb("background")


def _rect(slide, x, y, w, h, color_attr, style: Style):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid(); shp.fill.fore_color.rgb = style.rgb(color_attr)
    shp.line.fill.background()
    return shp


def _text(slide, x, y, w, h, text, size, style: Style, color="text", bold=False, align=PP_ALIGN.LEFT):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame; tf.word_wrap = True
    p = tf.paragraphs[0]; p.text = text or ""; p.font.size = Pt(size); p.font.bold = bold
    p.font.name = style.font_body; p.font.color.rgb = style.rgb(color); p.alignment = align
    return box


def _multi(slide, x, y, w, h, lines, size, style: Style, color="text"):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame; tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = f"• {line}"; p.font.size = Pt(size); p.font.name = style.font_body
        p.font.color.rgb = style.rgb(color); p.space_after = Pt(10)
    return box


def _title_bar(slide, s: SlideContent, style: Style):
    _rect(slide, 0, 0, W, 1.0, "primary", style)
    _text(slide, 0.6, 0.22, 12, 0.6, s.title, 28, style, color="background" if style.id == "tech" or True else "text", bold=True)
    # title bar text: use white on primary for business/tech, white also ok on minimal dark grey
    # (primary backgrounds are dark in all styles)


def _notes(slide, s: SlideContent):
    if s.speaker_notes:
        slide.notes_slide.notes_text_frame.text = s.speaker_notes


def r_cover(prs, s, style):
    sl = _blank(prs); _bg(sl, style); _rect(sl, 0, 0, W, H, "primary", style)
    _text(sl, 1, 2.6, 11.3, 1.2, s.title, 44, style, color="background", bold=True, align=PP_ALIGN.CENTER)
    _text(sl, 1, 4.0, 11.3, 0.8, s.body or "", 20, style, color="background", align=PP_ALIGN.CENTER)
    return sl


def r_agenda(prs, s, style):
    sl = _blank(prs); _bg(sl, style); _title_bar(sl, s, style)
    _multi(sl, 0.8, 1.5, 11, 5, s.bullets or ["第一部分", "第二部分", "第三部分"], 22, style)
    return sl


def r_section(prs, s, style):
    sl = _blank(prs); _bg(sl, style); _rect(sl, 0, 0, W, H, "accent", style)
    _text(sl, 1, 3.0, 11.3, 1, s.title, 40, style, color="background", bold=True, align=PP_ALIGN.CENTER)
    return sl


def r_bullets(prs, s, style):
    sl = _blank(prs); _bg(sl, style); _title_bar(sl, s, style)
    _multi(sl, 0.8, 1.5, 11.5, 5, s.bullets, 20, style)
    if s.body:
        _text(sl, 0.8, 5.8, 11.5, 1, s.body, 16, style, color="muted")
    return sl


def r_two_column(prs, s, style):
    sl = _blank(prs); _bg(sl, style); _title_bar(sl, s, style)
    _multi(sl, 0.6, 1.5, 5.8, 5, s.bullets, 18, style)
    _rect(sl, 6.9, 1.5, 0.05, 5, "accent", style)
    _text(sl, 7.2, 1.5, 5.5, 5, s.body or "", 18, style)
    return sl


def r_image_text(prs, s, style):
    sl = _blank(prs); _bg(sl, style); _title_bar(sl, s, style)
    shp = _rect(sl, 0.6, 1.5, 5.5, 4.8, "accent", style)
    tf = shp.text_frame; tf.word_wrap = True
    tf.paragraphs[0].text = s.image_prompt or "图片占位"
    tf.paragraphs[0].font.size = Pt(14); tf.paragraphs[0].font.color.rgb = style.rgb("background")
    _multi(sl, 6.6, 1.5, 6, 5, s.bullets, 18, style)
    return sl


def r_table(prs, s, style):
    sl = _blank(prs); _bg(sl, style); _title_bar(sl, s, style)
    rows_data = s.table or [["", ""]]
    rows, cols = len(rows_data), max(len(r) for r in rows_data)
    gframe = sl.shapes.add_table(rows, cols, Inches(0.6), Inches(1.5), Inches(12), Inches(0.5 * rows))
    table = gframe.table
    for ri, row in enumerate(rows_data):
        for ci in range(cols):
            cell = table.cell(ri, ci)
            cell.text = str(row[ci]) if ci < len(row) else ""
            for par in cell.text_frame.paragraphs:
                par.font.size = Pt(14); par.font.name = style.font_body
                if ri == 0:
                    par.font.bold = True
    return sl


def r_chart(prs, s, style):
    sl = _blank(prs); _bg(sl, style); _title_bar(sl, s, style)
    data = s.chart_series or {"categories": ["A", "B"], "values": [1, 2]}
    cd = ChartData(); cd.categories = list(data.get("categories", []))
    cd.add_series(str(data.get("name", "系列")), tuple(data.get("values", [])))
    sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.8), Inches(1.4), Inches(11.5), Inches(5.2), cd)
    return sl


def r_quote(prs, s, style):
    sl = _blank(prs); _bg(sl, style)
    _text(sl, 1.5, 2.8, 10.3, 1.5, s.body or s.title, 32, style, color="primary", bold=True, align=PP_ALIGN.CENTER)
    return sl


def r_closing(prs, s, style):
    sl = _blank(prs); _bg(sl, style); _rect(sl, 0, 0, W, H, "primary", style)
    _text(sl, 1, 3.0, 11.3, 1, s.title, 40, style, color="background", bold=True, align=PP_ALIGN.CENTER)
    _text(sl, 1, 4.2, 11.3, 0.8, s.body or "谢谢观看", 20, style, color="background", align=PP_ALIGN.CENTER)
    return sl


RENDERERS = {
    LayoutType.COVER: r_cover, LayoutType.AGENDA: r_agenda, LayoutType.SECTION: r_section,
    LayoutType.BULLETS: r_bullets, LayoutType.TWO_COLUMN: r_two_column,
    LayoutType.IMAGE_TEXT: r_image_text, LayoutType.TABLE: r_table,
    LayoutType.CHART: r_chart, LayoutType.QUOTE: r_quote, LayoutType.CLOSING: r_closing,
}


def render_deck(slides: list[SlideContent], style: Style) -> bytes:
    prs = Presentation()
    prs.slide_width = Inches(W); prs.slide_height = Inches(H)
    for s in slides:
        slide = RENDERERS[s.layout](prs, s, style)
        _notes(slide, s)
    buf = io.BytesIO(); prs.save(buf); return buf.getvalue()


def count_slides(data: bytes) -> int:
    prs = Presentation(io.BytesIO(data))
    return len(prs.slides._sldIdLst)
