"""骨架配额：页数由代码决定，不靠模型数数。"""
from app.schemas import LayoutType

_CONTENT_CYCLE = [
    LayoutType.BULLETS, LayoutType.TWO_COLUMN, LayoutType.BULLETS,
    LayoutType.IMAGE_TEXT, LayoutType.BULLETS, LayoutType.TABLE,
    LayoutType.BULLETS, LayoutType.CHART, LayoutType.QUOTE,
]


def build_skeleton(n: int) -> list[LayoutType]:
    if not (3 <= n <= 30):
        raise ValueError("page_count must be 3..30")
    middle = n - 2  # excluding cover + closing
    agenda = 1 if n >= 5 else 0
    if n >= 12:
        sections = 3
    elif n >= 8:
        sections = 2
    elif n >= 5:
        sections = 1
    else:
        sections = 0
    content_count = middle - agenda - sections
    if content_count < 1:  # safety for small N
        sections = 0
        content_count = middle - agenda

    layouts: list[LayoutType] = [LayoutType.COVER]
    if agenda:
        layouts.append(LayoutType.AGENDA)

    contents = [_CONTENT_CYCLE[i % len(_CONTENT_CYCLE)] for i in range(content_count)]
    if sections == 0:
        layouts.extend(contents)
    else:
        # distribute content pages as evenly as possible after each section divider
        base, rem = divmod(len(contents), sections)
        idx = 0
        for s in range(sections):
            layouts.append(LayoutType.SECTION)
            take = base + (1 if s < rem else 0)
            layouts.extend(contents[idx:idx + take])
            idx += take
    layouts.append(LayoutType.CLOSING)
    assert len(layouts) == n, f"skeleton {len(layouts)} != {n}"
    return layouts
