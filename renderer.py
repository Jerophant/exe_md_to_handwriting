from pathlib import Path
import random
import sys
import re
import unicodedata
import math
import markdown
from bs4 import BeautifulSoup, NavigableString
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4

BASE_DIR = Path(__file__).resolve().parent
FONT_DIR = BASE_DIR / "fonts"

LETTER_FONTS = [
    FONT_DIR / "letters_1.ttf",
    FONT_DIR / "letters_2.ttf",
    FONT_DIR / "letters_3.ttf",
]

NUMBER_FONT = FONT_DIR / "numbers.ttf"
SYMBOL_FONT = FONT_DIR / "simboli.ttf"

PAGE_W, PAGE_H = 1240, 1754
MARGIN_X = 115
MARGIN_Y = 115
MAX_TEXT_WIDTH = PAGE_W - MARGIN_X * 2

FONT_SIZE = 34
TITLE_SIZE = 45
CODE_SIZE = 28

LINE_HEIGHT = 58
PARAGRAPH_SPACE = 16

INK_BASE = (18, 18, 18)
BLUR_AMOUNT = 0.18

LETTER_SPACING_MIN = -3.1
LETTER_SPACING_MAX = -1.8
WORD_SPACING_EXTRA_MIN = 0.0
WORD_SPACING_EXTRA_MAX = 1.5


def check_fonts():
    for font in LETTER_FONTS:
        if not font.exists():
            raise FileNotFoundError(f"Font lettere mancante: {font}")

    if not NUMBER_FONT.exists():
        raise FileNotFoundError(f"Font numeri mancante: {NUMBER_FONT}")

    if not SYMBOL_FONT.exists():
        raise FileNotFoundError(f"Font simboli mancante: {SYMBOL_FONT}")


def clean_text(text):
    text = unicodedata.normalize("NFKC", text)

    replacements = {
        "→": "->",
        "←": "<-",
        "⇒": "=>",
        "⇐": "<=",
        "✓": "[x]",
        "✔": "[x]",
        "☑": "[x]",
        "☐": "[ - ]",
        "🐧": " * ",
        "⚠️": " !!! ",
        "⚠": " !!! ",
        "•": "-",
        "·": "-",
        "–": "-",
        "—": "-",
        "“": '"',
        "”": '"',
        "„": '"',
        "’": "'",
        "‘": "'",
        "`": "'",
        "…": "...",
        "\t": " ",
        "\r": " ",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    allowed = set(
        "abcdefghijklmnopqrstuvwxyz"
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        "0123456789"
        "àèéìòùÀÈÉÌÒÙ"
        " .,;:!?()[]{}<>+-=*/\\|_#@%&$€'\""
    )

    text = "".join(c for c in text if c in allowed or c == "\n")
    text = re.sub(r"[ ]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def parse_plain_text(path):
    content = path.read_text(encoding="utf-8", errors="ignore")
    content = clean_text(content)

    blocks = []

    for line in content.splitlines():
        line = line.strip()

        if not line:
            blocks.append({"type": "space"})
            continue

        if line.startswith("#"):
            blocks.append({
                "type": "title",
                "text": line.lstrip("#").strip()
            })

        elif line.startswith("- "):
            blocks.append({
                "type": "list",
                "text": line[2:].strip(),
                "level": 0
            })

        else:
            blocks.append({
                "type": "paragraph",
                "text": line
            })

    return blocks


def parse_list(el, level=0):
    blocks = []

    for li in el.find_all("li", recursive=False):
        nested_lists = li.find_all(["ul", "ol"], recursive=False)

        for nested in nested_lists:
            nested.extract()

        text = clean_text(li.get_text(" ", strip=True))

        if text:
            blocks.append({
                "type": "list",
                "text": text,
                "level": level
            })

        for nested in nested_lists:
            blocks.extend(parse_list(nested, level + 1))

    return blocks


def md_to_blocks(path):
    path = Path(path)

    if path.suffix.lower() == ".txt":
        return parse_plain_text(path)

    content = path.read_text(encoding="utf-8", errors="ignore")
    content = clean_text(content)

    html = markdown.markdown(
        content,
        extensions=["extra", "sane_lists", "nl2br"]
    )

    soup = BeautifulSoup(html, "html.parser")
    blocks = []

    for el in soup.children:
        if isinstance(el, NavigableString):
            continue

        if el.name in ["h1", "h2", "h3", "h4"]:
            text = clean_text(el.get_text(" ", strip=True))
            if text:
                blocks.append({"type": "title", "text": text})

        elif el.name == "p":
            text = clean_text(el.get_text(" ", strip=True))
            if text:
                blocks.append({"type": "paragraph", "text": text})

        elif el.name in ["ul", "ol"]:
            blocks.extend(parse_list(el))

        elif el.name == "pre":
            text = clean_text(el.get_text("\n", strip=True))
            if text:
                blocks.append({"type": "code", "text": text})

        elif el.name == "blockquote":
            text = clean_text(el.get_text(" ", strip=True))
            if text:
                blocks.append({"type": "paragraph", "text": "> " + text})

        elif el.name == "hr":
            blocks.append({"type": "space"})

    return blocks


def make_page():
    return Image.new("RGB", (PAGE_W, PAGE_H), "white")


def is_symbol(ch):
    return ch in ".:,;!?()[]{}<>+-=*/\\|_#@%&$€'\""


def choose_font(ch, word_font):
    if ch.isdigit():
        return NUMBER_FONT

    if is_symbol(ch):
        return SYMBOL_FONT

    return word_font


def get_measure_font(size):
    return ImageFont.truetype(str(LETTER_FONTS[0]), size)


def wrap(draw, text, font, max_width):
    words = text.split()
    lines = []
    current = ""

    for word in words:
        test = current + (" " if current else "") + word

        if draw.textlength(test, font=font) <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


def split_words_keep_spaces(text):
    return re.findall(r"\S+|\s+", text)


def draw_word(layer, word, x, y, size, word_font, line_phase):
    draw = ImageDraw.Draw(layer)
    cx = x

    word_alpha = random.randint(218, 245)
    word_slant = random.uniform(-0.18, 0.18)

    for ch in word:
        font_path = choose_font(ch, word_font)

        if font_path in [NUMBER_FONT, SYMBOL_FONT]:
            font_size = size
            rotation = random.uniform(-0.04, 0.04)
            alpha = random.randint(220, 245)
        else:
            font_size = size + random.choice([-1, 0, 0, 0, 1])
            rotation = random.uniform(-0.22, 0.22) + word_slant
            alpha = max(185, min(250, word_alpha + random.randint(-10, 8)))

        font = ImageFont.truetype(str(font_path), font_size)

        char_w = int(draw.textlength(ch, font=font)) + 38
        char_h = font_size + 52

        char_layer = Image.new("RGBA", (char_w, char_h), (0, 0, 0, 0))
        char_draw = ImageDraw.Draw(char_layer)

        darkness = random.randint(-5, 7)
        ink = (
            max(0, min(255, INK_BASE[0] + darkness)),
            max(0, min(255, INK_BASE[1] + darkness)),
            max(0, min(255, INK_BASE[2] + darkness)),
            alpha
        )

        char_draw.text((9, 9), ch, font=font, fill=ink)

        if random.random() < 0.08 and font_path not in [NUMBER_FONT, SYMBOL_FONT]:
            char_draw.text(
                (10, 9),
                ch,
                font=font,
                fill=(ink[0], ink[1], ink[2], 45)
            )

        char_layer = char_layer.rotate(
            rotation,
            expand=True,
            resample=Image.Resampling.BICUBIC
        )

        baseline_wave = math.sin((cx / 90.3) + line_phase) * random.uniform(0.4, 2.1)
        vertical_jitter = random.uniform(-1.3, 1.8)

        layer.alpha_composite(
            char_layer,
            (
                int(cx),
                int(y + baseline_wave + vertical_jitter)
            )
        )

        spacing = random.uniform(LETTER_SPACING_MIN, LETTER_SPACING_MAX)

        if font_path in [NUMBER_FONT, SYMBOL_FONT]:
            spacing = random.uniform(-0.8, 0.2)

        if ch in "ijlrtf":
            spacing -= random.uniform(0.2, 0.7)

        cx += draw.textlength(ch, font=font) + spacing

    return cx


def draw_line(page, text, x, y, size):
    layer_height = size + 64
    layer = Image.new("RGBA", (PAGE_W, layer_height), (0, 0, 0, 0))

    chunks = split_words_keep_spaces(text)

    cx = x
    line_phase = random.uniform(0, math.pi * 2)

    for chunk in chunks:
        if chunk.isspace():
            space_font = ImageFont.truetype(str(random.choice(LETTER_FONTS)), size)
            normal_space = ImageDraw.Draw(layer).textlength(" ", font=space_font)
            space_count = len(chunk)

            cx += (normal_space * space_count) + random.uniform(
                WORD_SPACING_EXTRA_MIN,
                WORD_SPACING_EXTRA_MAX
            )
            continue

        current_word_font = random.choice(LETTER_FONTS)

        cx = draw_word(
            layer,
            chunk,
            cx,
            6,
            size,
            current_word_font,
            line_phase
        )

    line_angle = random.uniform(-0.12, 0.12)

    layer = layer.rotate(
        line_angle,
        expand=False,
        resample=Image.Resampling.BICUBIC
    )

    if random.random() < 0.35:
        layer = layer.filter(ImageFilter.GaussianBlur(random.uniform(0.05, 0.12)))

    page.paste(layer.convert("RGB"), (0, y), layer)


def finalize_page(page):
    if BLUR_AMOUNT > 0:
        return page.filter(ImageFilter.GaussianBlur(BLUR_AMOUNT))

    return page


def render(blocks):
    page = make_page()
    draw = ImageDraw.Draw(page)

    pages = []
    y = MARGIN_Y + random.randint(-3, 5)

    def new_page():
        nonlocal page, draw, y
        pages.append(finalize_page(page))
        page = make_page()
        draw = ImageDraw.Draw(page)
        y = MARGIN_Y + random.randint(-6, 8)

    for block in blocks:
        block_type = block.get("type")

        if block_type == "space":
            y += random.randint(22, 34)
            continue

        text = block.get("text", "")
        if not text:
            continue

        if y > PAGE_H - 140:
            new_page()

        if block_type == "title":
            font = get_measure_font(TITLE_SIZE)
            lines = wrap(draw, text.upper(), font, MAX_TEXT_WIDTH)

            y += random.randint(8, 15)

            for line in lines:
                if y > PAGE_H - 140:
                    new_page()

                line_x = MARGIN_X + random.randint(-5, 8)
                draw_line(page, line, line_x, y, TITLE_SIZE)

                y += TITLE_SIZE + random.randint(18, 23)

            y += random.randint(14, 22)

        elif block_type == "paragraph":
            font = get_measure_font(FONT_SIZE)
            lines = wrap(draw, text, font, MAX_TEXT_WIDTH)

            paragraph_shift = random.randint(-4, 6)

            for line in lines:
                if y > PAGE_H - 140:
                    new_page()

                line_x = MARGIN_X + paragraph_shift + random.randint(-3, 5)
                draw_line(page, line, line_x, y, FONT_SIZE)

                y += LINE_HEIGHT + random.randint(-4, 5)

            y += PARAGRAPH_SPACE + random.randint(-4, 6)

        elif block_type == "list":
            font = get_measure_font(FONT_SIZE)
            indent = block.get("level", 0) * 45
            list_text = "- " + text
            lines = wrap(draw, list_text, font, MAX_TEXT_WIDTH - indent)

            list_shift = random.randint(-4, 7)

            for i, line in enumerate(lines):
                if y > PAGE_H - 140:
                    new_page()

                line_x = MARGIN_X + indent + list_shift + random.randint(-3, 5)
                if i > 0:
                    line_x += 25

                draw_line(page, line, line_x, y, FONT_SIZE)
                y += LINE_HEIGHT + random.randint(-4, 5)

            y += random.randint(4, 10)

        elif block_type == "code":
            for code_line in text.splitlines():
                if y > PAGE_H - 140:
                    new_page()

                line_x = MARGIN_X + 20 + random.randint(-3, 4)
                draw_line(page, code_line, line_x, y, CODE_SIZE)
                y += CODE_SIZE + random.randint(20, 25)

            y += random.randint(10, 18)

    pages.append(finalize_page(page))
    return pages


def save_pdf(pages, folder, output_name):
    temp_files = []

    for i, img in enumerate(pages, 1):
        temp_file = folder / f"_tmp_{output_name}_{i:02d}.jpg"
        img.convert("RGB").save(temp_file, quality=95)
        temp_files.append(temp_file)

    output_pdf = folder / f"{output_name}.pdf"

    pdf = canvas.Canvas(str(output_pdf), pagesize=A4)
    w, h = A4

    for temp_file in temp_files:
        pdf.drawImage(str(temp_file), 0, 0, width=w, height=h)
        pdf.showPage()

    pdf.save()

    for temp_file in temp_files:
        temp_file.unlink(missing_ok=True)


def convert_file_to_pdf(input_file, output_folder):
    check_fonts()

    input_file = Path(input_file)
    output_folder = Path(output_folder)

    if input_file.suffix.lower() not in [".txt", ".md"]:
        raise ValueError("Il file deve essere .txt oppure .md")

    blocks = md_to_blocks(input_file)

    if not blocks:
        raise ValueError(f"Nessun testo valido trovato in {input_file.name}")

    pages = render(blocks)
    save_pdf(pages, output_folder, input_file.stem)