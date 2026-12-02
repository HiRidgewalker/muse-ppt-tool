from dataclasses import dataclass
from pptx.dml.color import RGBColor


@dataclass(frozen=True)
class Style:
    id: str
    name: str
    primary: str
    accent: str
    background: str
    text: str
    muted: str
    font_title: str
    font_body: str

    def rgb(self, attr: str) -> RGBColor:
        return RGBColor.from_string(getattr(self, attr))

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "primary": self.primary,
            "accent": self.accent, "background": self.background,
            "text": self.text, "muted": self.muted,
            "font_title": self.font_title, "font_body": self.font_body,
        }


STYLES: dict[str, Style] = {
    "business": Style("business", "商务蓝", "1F4E79", "2E75B6", "FFFFFF", "262626", "595959", "Microsoft YaHei", "Microsoft YaHei"),
    "tech": Style("tech", "科技深色", "00B0F0", "7030A0", "0F1626", "FFFFFF", "B0B8C5", "Microsoft YaHei", "Microsoft YaHei"),
    "minimal": Style("minimal", "极简灰白", "404040", "A6A6A6", "FFFFFF", "262626", "808080", "Microsoft YaHei", "Microsoft YaHei"),
}


def get_style(style_id: str) -> Style:
    if style_id not in STYLES:
        raise ValueError(f"unknown style_id: {style_id}, allowed: {list(STYLES)}")
    return STYLES[style_id]
