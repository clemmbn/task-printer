"""
Lightweight task ticket image renderer — pure Pillow, no browser.

Renders a Figma-prototyped task layout (breadcrumb, title, priority/date
line, note) directly with ImageDraw, following the same pattern as
context/flashcard_image.py: no Playwright, no browser binary, just Pillow.
This is the renderer to use on memory-constrained devices like a Raspberry
Pi Zero 2W.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

CARD_WIDTH = 576
SCALE = CARD_WIDTH / 1080  # Figma mockup was designed at 1080px wide

PADDING = round(40 * SCALE)
GAP = round(10 * SCALE)

BREADCRUMB_FONT_SIZE = round(48 * SCALE)
TITLE_FONT_SIZE = round(96 * SCALE)
META_FONT_SIZE = round(48 * SCALE)
NOTE_FONT_SIZE = round(40 * SCALE)

DIVIDER_WIDTH = 1
LINE_SPACING = 1.4  # breadcrumb, meta, note
TITLE_LINE_SPACING = 0.85  # title only, tunable independently of LINE_SPACING
# Tightening TITLE_LINE_SPACING also shrinks the trailing space after the
# title's last line, so scale the post-title gap up by how much tighter it
# is than the shared LINE_SPACING to keep the same visual breathing room.
TITLE_GAP = round(GAP * LINE_SPACING / TITLE_LINE_SPACING)

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)

_FONTS_DIR = Path(__file__).parent / "fonts" / "JetBrainsMono"
_BREADCRUMB_META_FONT_FILE = "JetBrainsMonoNL-Medium.ttf"
_TITLE_FONT_FILE = "JetBrainsMonoNL-ExtraBold.ttf"
_NOTE_FONT_FILE = "JetBrainsMonoNL-Regular.ttf"

_font_cache = {}


def _load_font(filename, size):
    """
    Load a TrueType font from the bundled JetBrains Mono directory, caching
    by (filename, size).

    Args:
        filename (str): Font file name within fonts/JetBrainsMono/
        size (int): Font size in pixels

    Returns:
        PIL.ImageFont.FreeTypeFont: Loaded font
    """
    cache_key = (filename, size)
    if cache_key in _font_cache:
        return _font_cache[cache_key]

    font = ImageFont.truetype(str(_FONTS_DIR / filename), size)
    _font_cache[cache_key] = font
    return font


def _wrap_text(draw, text, font, max_width):
    """
    Greedily wrap text into lines that each fit within max_width.

    Args:
        draw (ImageDraw.ImageDraw): Draw context used to measure text width
        text (str): Text to wrap
        font (ImageFont.FreeTypeFont): Font the text will be rendered with
        max_width (int): Maximum line width in pixels

    Returns:
        list[str]: Wrapped lines
    """
    words = text.split()
    if not words:
        return [""]

    lines = []
    current_line = words[0]
    for word in words[1:]:
        candidate = f"{current_line} {word}"
        if draw.textlength(candidate, font=font) <= max_width:
            current_line = candidate
        else:
            lines.append(current_line)
            current_line = word
    lines.append(current_line)
    return lines


def _line_height(font, line_spacing=LINE_SPACING):
    """Pixel height of a single text line, including CSS-equivalent line spacing."""
    ascent, descent = font.getmetrics()
    return int((ascent + descent) * line_spacing)


def _draw_left_lines(
    draw, lines, font, color, left_x, top_y, line_spacing=LINE_SPACING
):
    """
    Draw left-aligned lines of text starting at top_y.

    Args:
        draw (ImageDraw.ImageDraw): Draw context
        lines (list[str]): Lines to draw, one below the other
        font (ImageFont.FreeTypeFont): Font to draw with
        color (tuple[int, int, int]): RGB fill color
        left_x (int): X coordinate of the left edge of each line
        top_y (int): Y coordinate of the first line's top
        line_spacing (float): Multiplier on the font's ascent+descent, applied
            between lines. Defaults to the shared LINE_SPACING.

    Returns:
        int: Y coordinate immediately below the last drawn line
    """
    line_h = _line_height(font, line_spacing)
    y = top_y
    for line in lines:
        draw.text((left_x, y), line, font=font, fill=color)
        y += line_h
    return y


def _build_breadcrumb(task):
    parts = [
        task.get(key, "") for key in ("grand_grand_parent", "grand_parent", "parent")
    ]
    return " › ".join(part for part in parts if part)


def _build_meta_line(task):
    priority = task.get("priority", 0) or 0
    date = task.get("date", "")
    bangs = "!" * priority
    if bangs and date:
        return f"{bangs}  ·  {date}"
    return bangs or date


def render_task_ticket(task):
    """
    Render a task ticket image from a task dict.

    Args:
        task (dict): Task with keys grand_grand_parent, grand_parent, parent,
            title, priority, date, note (see module docstring for shape)

    Returns:
        PIL.Image: Generated task ticket image, 576px wide with variable height
    """
    content_width = CARD_WIDTH - 2 * PADDING

    measuring_image = Image.new("RGB", (1, 1))
    measuring_draw = ImageDraw.Draw(measuring_image)

    breadcrumb_font = _load_font(_BREADCRUMB_META_FONT_FILE, BREADCRUMB_FONT_SIZE)
    title_font = _load_font(_TITLE_FONT_FILE, TITLE_FONT_SIZE)
    meta_font = _load_font(_BREADCRUMB_META_FONT_FILE, META_FONT_SIZE)
    note_font = _load_font(_NOTE_FONT_FILE, NOTE_FONT_SIZE)

    breadcrumb_text = _build_breadcrumb(task)
    title_text = task["title"]
    meta_text = _build_meta_line(task)
    note_text = task.get("note", "")

    breadcrumb_lines = (
        _wrap_text(measuring_draw, breadcrumb_text, breadcrumb_font, content_width)
        if breadcrumb_text
        else []
    )
    title_lines = _wrap_text(measuring_draw, title_text, title_font, content_width)
    note_lines = (
        _wrap_text(measuring_draw, note_text, note_font, content_width)
        if note_text
        else []
    )

    y = PADDING
    y += len(breadcrumb_lines) * _line_height(breadcrumb_font)
    y += DIVIDER_WIDTH + GAP
    y += len(title_lines) * _line_height(title_font, TITLE_LINE_SPACING)
    if meta_text or note_text:
        y += TITLE_GAP
    if meta_text:
        y += GAP + _line_height(meta_font)
    if note_text:
        y += GAP + DIVIDER_WIDTH + GAP
        y += len(note_lines) * _line_height(note_font)
    y += PADDING

    total_height = y

    image = Image.new("RGB", (CARD_WIDTH, total_height), WHITE)
    draw = ImageDraw.Draw(image)

    y = PADDING
    if breadcrumb_lines:
        y = _draw_left_lines(draw, breadcrumb_lines, breadcrumb_font, BLACK, PADDING, y)

    draw.line(
        [(PADDING, y), (CARD_WIDTH - PADDING, y)], fill=BLACK, width=DIVIDER_WIDTH
    )
    y += DIVIDER_WIDTH + GAP

    y = _draw_left_lines(
        draw, title_lines, title_font, BLACK, PADDING, y, TITLE_LINE_SPACING
    )

    if meta_text or note_text:
        y += TITLE_GAP

    if meta_text:
        y += GAP
        y = _draw_left_lines(draw, [meta_text], meta_font, BLACK, PADDING, y)

    if note_text:
        y += GAP
        draw.line(
            [(PADDING, y), (CARD_WIDTH - PADDING, y)], fill=BLACK, width=DIVIDER_WIDTH
        )
        y += DIVIDER_WIDTH + GAP
        y = _draw_left_lines(draw, note_lines, note_font, BLACK, PADDING, y)

    return image


def create_task_ticket_image_sync(task):
    """
    Create a task ticket image. Synchronous — no event loop needed since
    Pillow drawing has no async I/O.

    Args:
        task (dict): Task dict (see module docstring for shape)

    Returns:
        PIL.Image: Generated task ticket image
    """
    return render_task_ticket(task)


def create_task_ticket_images_sync(tasks):
    """
    Create multiple task ticket images. Convenience loop, provided for API
    parity with other renderers' batch functions.

    Args:
        tasks (list[dict]): Task dicts

    Returns:
        list[PIL.Image]: Generated task ticket images, in the same order as `tasks`
    """
    return [render_task_ticket(task) for task in tasks]


if __name__ == "__main__":
    task = {
        "grand_grand_parent": "Clean the house",
        "grand_parent": "Kitchen",
        "parent": "Sink",
        "title": "Wash the dishes",
        "priority": 3,
        "date": "23 JUN 14:00",
        "note": "Make sure to dry every plate before putting in the drawer",
    }

    image = create_task_ticket_image_sync(task)
    image.save("test_task_ticket.png")
    print("Test task ticket saved as test_task_ticket.png")
