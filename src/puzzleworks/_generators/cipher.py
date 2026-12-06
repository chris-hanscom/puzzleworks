import html
import json
import random
import re
from pathlib import Path
from typing import Dict, List, Tuple, Union

from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_rng, output_directory

# =========================
# SETTINGS
# =========================
SETTINGS = {
    # ---------- Output ----------
    "output_type": "html",               # "HTML", "PNG", or "PDF"
    "output_basename": "cipher_puzzle",  # File name without extension
    "dpi": 300,                          # Resolution (also used for a sensible wrapping target width)

    # ---------- Text ----------
    "title_text": "",                    # Title shown on puzzle page
    "key_title_text": "",                # Title shown on key page (PNG/PDF only)

    # ---------- Cipher ----------
    "cipher_type": "substitution",       # "substitution", "caesar", "atbash", or "random"
    "caesar_shift": None,                # Caesar shift (None = random)
    "seed": None,                        # Random seed (None = new puzzle each run)

    # ---------- Prefill ----------
    "prefill_letter_qty": 0,             # Number of CODED letters to reveal (0 = none). Reveals all boxes matching those coded letters.

    # ---------- Box Geometry ----------
    "box_size": 60,                      # PNG/PDF only. HTML uses the default size from 21 cipher.html
    "box_gap": 10,                       # PNG/PDF layout gap
    "space_width": 40,                   # PNG/PDF layout word spacing

    # Reserve horizontal space after a word for trailing punctuation (comma/period)
    "punct_width": 18,                   # PNG/PDF punctuation reserve

    # ---------- Vertical Layout ----------
    "cipher_to_box_gap": 10,             # PNG/PDF gap between cipher letter and its box
    "line_gap": 42,                      # PNG/PDF base gap between lines (internally scaled +50%)

    # ---------- Fonts ----------
    "font_path": None,                   # Font file path or None for system default (PNG/PDF only)
    "title_font_size": 92,               # Puzzle title font size
    "cipher_font_size": 44,              # Cipher letter font size
    "answer_font_size": 44,              # Answer/input font size
    "hint_font_size": 32,                # Footer/meta font size (key only / optional HTML hint block)

    # ---------- Colors ----------
    "background_color": "#ffffff",       # "#RRGGBB" or "transparent" (PNG only)
    "text_color": (0, 0, 0),             # All text color
    "box_outline": (0, 0, 0),            # Letter box border color
    "box_outline_width": 2,              # Thickness of box borders

    # ---------- Answer Key Footer ----------
    "show_hints": True,                  # PNG/PDF key footer only
}

# Internal auto-layout padding (not a setting; tweak in code if you ever want)
OUTER_MARGIN = 80

# ✅ Hard-forced punctuation raise (no setting)
# Bigger number => punctuation is higher.
EXTRA_PUNCT_RAISE_PX = 20

# HTML defaults copied from the final interactive cipher
HTML_DEFAULT_CELL_SIZE = 48
HTML_DEFAULT_CELL_GAP = 8
HTML_DEFAULT_WORD_GAP = 24
HTML_DEFAULT_MIN_CELL = 20
HTML_DEFAULT_MAX_CELL = 42


# =========================
# OUTPUT PATH HELPERS
# =========================

def get_output_dir(settings) -> Path:
    return output_directory(settings)

def out_path(settings, filename: str) -> Path:
    p = Path(filename)
    if p.is_absolute():
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
    d = get_output_dir(settings)
    d.mkdir(parents=True, exist_ok=True)
    return d / p


# =========================
# FONT HELPERS
# =========================
def load_font(font_path: str, size: int) -> ImageFont.FreeTypeFont:
    if font_path:
        return ImageFont.truetype(font_path, size)
    for name in (
        "arial.ttf",
        "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()

def load_fonts(settings):
    fp = settings.get("font_path")
    return {
        "title":  load_font(fp, int(settings["title_font_size"])),
        "cipher": load_font(fp, int(settings["cipher_font_size"])),
        "answer": load_font(fp, int(settings["answer_font_size"])),
        "hint":   load_font(fp, int(settings["hint_font_size"])),
    }


# =========================
# COLOR / BACKGROUND HELPERS
# =========================
def _parse_hex_color(s: str) -> Tuple[int, int, int]:
    s = s.strip()
    if s.startswith("#"):
        s = s[1:]
    if len(s) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        raise ValueError('Hex color must be "#RRGGBB" (e.g., "#ffffff").')
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))

def resolve_background(settings, out_type: str) -> Tuple[str, Union[Tuple[int, int, int], Tuple[int, int, int, int]]]:
    """
    background_color can be:
      - "#RRGGBB"
      - "transparent" (PNG only)
      - (R,G,B)
    """
    bg = settings.get("background_color", "#ffffff")
    out_type = str(out_type).strip().upper()

    if isinstance(bg, str) and bg.strip().lower() == "transparent":
        if out_type != "PNG":
            return ("RGB", (255, 255, 255))  # PDF/HTML can't use PIL transparency behavior
        return ("RGBA", (0, 0, 0, 0))

    if isinstance(bg, str):
        return ("RGB", _parse_hex_color(bg))

    if isinstance(bg, (tuple, list)) and len(bg) == 3:
        return ("RGB", (int(bg[0]), int(bg[1]), int(bg[2])))

    raise ValueError('background_color must be "#RRGGBB", "transparent" (PNG only), or (R,G,B).')

def color_to_css(value) -> str:
    if isinstance(value, str):
        if value.strip().lower() == "transparent":
            return "transparent"
        return value.strip()
    if isinstance(value, (tuple, list)) and len(value) >= 3:
        r, g, b = int(value[0]), int(value[1]), int(value[2])
        return f"rgb({r}, {g}, {b})"
    return "#000000"


# =========================
# CIPHER IMPLEMENTATIONS
# =========================
ALPH = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

def make_substitution_mapping(rng: random.Random) -> Dict[str, str]:
    letters = list(ALPH)
    shuffled = letters[:]
    for _ in range(50):
        rng.shuffle(shuffled)
        if all(a != b for a, b in zip(letters, shuffled)):
            break
    return dict(zip(letters, shuffled))

def make_caesar_mapping(shift: int) -> Dict[str, str]:
    shift = shift % 26
    return {ALPH[i]: ALPH[(i + shift) % 26] for i in range(26)}

def make_atbash_mapping() -> Dict[str, str]:
    return {ALPH[i]: ALPH[25 - i] for i in range(26)}

def build_cipher_mapping(settings) -> Tuple[str, Dict[str, str], str]:
    rng = random.Random(settings.get("seed", None))

    ctype = str(settings.get("cipher_type", "substitution")).strip().lower()
    if ctype == "random":
        ctype = rng.choice(["substitution", "caesar", "atbash"])

    if ctype == "substitution":
        mapping = make_substitution_mapping(rng)
        return ctype, mapping, "Substitution (random)"

    if ctype == "caesar":
        shift = settings.get("caesar_shift", None)
        if shift is None:
            shift = rng.randint(1, 25)
        mapping = make_caesar_mapping(int(shift))
        return ctype, mapping, f"Caesar shift (+{int(shift)})"

    if ctype == "atbash":
        mapping = make_atbash_mapping()
        return ctype, mapping, "Atbash"

    raise ValueError('cipher_type must be "substitution", "caesar", "atbash", or "random".')

def enc_char(ch: str, mapping: Dict[str, str]) -> str:
    ch = ch.upper()
    return mapping.get(ch, ch)


# =========================
# PHRASE PARSING + WRAPPING
# =========================
def normalize_phrase(phrase: str) -> str:
    phrase = phrase.strip()
    phrase = re.sub(r"\s+", " ", phrase)
    return phrase.upper()

def tokenize_words(phrase: str) -> List[str]:
    """
    Tokens like ["THE", "BODY", "PAUSES,", "ADAPTS.", ...]
    Keeps trailing commas/periods attached to the token.
    """
    phrase = normalize_phrase(phrase)
    return re.findall(r"[A-Z]+[,.]?|[0-9]+[,.]?|[A-Z0-9]+[,.]?", phrase)

def trailing_punct(token: str) -> str:
    return token[-1] if token and token[-1] in {",", "."} else ""

def word_visual_width(word: str, settings) -> int:
    box = int(settings["box_size"])
    gap = int(settings["box_gap"])
    punct_w = int(settings["punct_width"])

    letters = re.sub(r"[^A-Z0-9]", "", word)
    n = len(letters)
    if n == 0:
        return 0

    w = n * box + (n - 1) * gap
    if trailing_punct(word):
        w += punct_w
    return w

def wrap_words(words: List[str], settings, max_line_w: int) -> List[List[str]]:
    space_w = int(settings["space_width"])
    lines: List[List[str]] = []
    cur: List[str] = []
    cur_w = 0

    for w in words:
        ww = word_visual_width(w, settings)
        add = ww if not cur else (space_w + ww)
        if cur and (cur_w + add > max_line_w):
            lines.append(cur)
            cur = [w]
            cur_w = ww
        else:
            cur.append(w)
            cur_w += add

    if cur:
        lines.append(cur)
    return lines


# =========================
# DRAW HELPERS
# =========================
def draw_centered_text(d: ImageDraw.ImageDraw, xy: Tuple[int, int], text: str, font, fill):
    x, y = xy
    bbox = d.textbbox((0, 0), text, font=font)
    cx = (bbox[0] + bbox[2]) / 2
    cy = (bbox[1] + bbox[3]) / 2
    d.text((x - cx, y - cy), text, font=font, fill=fill)

def draw_letter_box(d: ImageDraw.ImageDraw, x: int, y: int, box: int, outline, outline_w: int, fill=None):
    d.rectangle([x, y, x + box, y + box], outline=outline, width=outline_w, fill=fill)

def draw_trailing_punct_forced_higher(
    d: ImageDraw.ImageDraw,
    x: int,
    by: int,
    box: int,
    punct: str,
    punct_area_w: int,
    font,
    fill,
):
    """
    Punctuation is bottom-referenced to the neighbor box, then forced upward
    by EXTRA_PUNCT_RAISE_PX (hardcoded).
    """
    if not punct:
        return

    bb = d.textbbox((0, 0), punct, font=font)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]

    tx = x + (punct_area_w - tw) // 2
    base_inset = max(4, box // 10)
    ty = (by + box) - th - base_inset - EXTRA_PUNCT_RAISE_PX

    d.text((tx, ty), punct, font=font, fill=fill)

def _measure_title_height(md: ImageDraw.ImageDraw, title: str, title_font) -> int:
    if not title:
        return 0
    bb = md.textbbox((0, 0), title, font=title_font)
    return (bb[3] - bb[1])

def _center_text_line(d: ImageDraw.ImageDraw, W: int, y: int, text: str, font, fill):
    bb = d.textbbox((0, 0), text, font=font)
    tw = bb[2] - bb[0]
    d.text(((W - tw) // 2, y), text, font=font, fill=fill)

def _build_mapping_lines(md: ImageDraw.ImageDraw, mapping: Dict[str, str], max_w: int, font) -> List[str]:
    pairs = "  ".join([f"{k}→{mapping[k]}" for k in ALPH])
    if md.textlength(pairs, font=font) <= max_w:
        return [pairs]
    half = 13
    p1 = "  ".join([f"{k}→{mapping[k]}" for k in ALPH[:half]])
    p2 = "  ".join([f"{k}→{mapping[k]}" for k in ALPH[half:]])
    if md.textlength(p1, font=font) <= max_w and md.textlength(p2, font=font) <= max_w:
        return [p1, p2]
    thirds = [ALPH[:9], ALPH[9:18], ALPH[18:]]
    return ["  ".join([f"{k}→{mapping[k]}" for k in chunk]) for chunk in thirds]


# =========================
# PAGE BUILDER (AUTO-SIZING)
# =========================
def build_page(
    phrase: str,
    settings,
    mapping: Dict[str, str],
    cipher_label: str,
    is_key: bool
) -> Image.Image:
    fonts = load_fonts(settings)
    out_type = str(settings.get("output_type", "PNG")).strip().upper()
    mode, bg = resolve_background(settings, out_type)

    show_hints = bool(settings.get("show_hints", True))

    temp = Image.new("RGB", (10, 10), (255, 255, 255))
    md = ImageDraw.Draw(temp)

    target_wrap_w = int(settings.get("dpi", 300) * 8.5)
    max_line_w = max(300, target_wrap_w - (OUTER_MARGIN * 2))

    words = tokenize_words(phrase)
    lines = wrap_words(words, settings, max_line_w)

    box = int(settings["box_size"])
    gap = int(settings["box_gap"])
    space_w = int(settings["space_width"])
    punct_w = int(settings["punct_width"])
    cipher_to_box_gap = int(settings["cipher_to_box_gap"])
    line_gap = int(round(int(settings["line_gap"]) * 1.5))

    def line_visual_width(line_words: List[str]) -> int:
        w = 0
        for i, token in enumerate(line_words):
            w += word_visual_width(token, settings)
            if i != len(line_words) - 1:
                w += space_w
        return w

    content_w = 0
    for lw in lines:
        content_w = max(content_w, line_visual_width(lw))

    title = (settings["key_title_text"] if is_key else settings["title_text"]).strip()
    title_h = _measure_title_height(md, title, fonts["title"])
    title_block_h = (title_h + 30) if title else 0

    line_height = int(fonts["cipher"].size) + cipher_to_box_gap + box + line_gap
    puzzle_h = len(lines) * line_height

    footer_lines: List[str] = []
    footer_h = 0
    footer_gap_above = 30
    footer_line_gap = 8

    if is_key and show_hints:
        footer_lines = [cipher_label]
        mapping_lines = _build_mapping_lines(md, mapping, max_w=content_w, font=fonts["hint"])
        footer_lines.extend(mapping_lines)

        bb = md.textbbox((0, 0), "Ag", font=fonts["hint"])
        hint_line_h = (bb[3] - bb[1])
        footer_h = footer_gap_above + (len(footer_lines) * hint_line_h) + ((len(footer_lines) - 1) * footer_line_gap)

        for t in footer_lines:
            footer_w = md.textlength(t, font=fonts["hint"])
            if footer_w > content_w:
                content_w = int(footer_w)

    W = content_w + OUTER_MARGIN * 2
    H = OUTER_MARGIN + title_block_h + puzzle_h + (footer_h if (is_key and show_hints) else 0) + OUTER_MARGIN

    img = Image.new(mode, (W, H), bg)
    d = ImageDraw.Draw(img)

    prefill_cipher_letters = settings.get("__prefill_cipher_letters", set())
    if not isinstance(prefill_cipher_letters, set):
        try:
            prefill_cipher_letters = set(prefill_cipher_letters)
        except Exception:
            prefill_cipher_letters = set()

    y = OUTER_MARGIN
    if title:
        d.text((OUTER_MARGIN, y), title, font=fonts["title"], fill=settings["text_color"])
        bb = d.textbbox((OUTER_MARGIN, y), title, font=fonts["title"])
        y = bb[3] + 30

    for line_words in lines:
        total_w = 0
        for i, token in enumerate(line_words):
            total_w += word_visual_width(token, settings)
            if i != len(line_words) - 1:
                total_w += space_w

        x = OUTER_MARGIN + (content_w - total_w) // 2

        for wi, token in enumerate(line_words):
            punct = trailing_punct(token)
            letters = re.sub(r"[^A-Z0-9]", "", token)

            for li, plain_ch in enumerate(letters):
                cipher_ch = enc_char(plain_ch, mapping)

                draw_centered_text(
                    d,
                    (x + box // 2, y),
                    cipher_ch,
                    fonts["cipher"],
                    settings["text_color"],
                )

                by = y + (fonts["cipher"].size + cipher_to_box_gap)
                draw_letter_box(
                    d, x, by, box,
                    outline=settings["box_outline"],
                    outline_w=int(settings["box_outline_width"])
                )

                if is_key:
                    draw_centered_text(
                        d,
                        (x + box // 2, by + box // 2),
                        plain_ch,
                        fonts["answer"],
                        settings["text_color"]
                    )
                else:
                    if cipher_ch in prefill_cipher_letters:
                        draw_centered_text(
                            d,
                            (x + box // 2, by + box // 2),
                            plain_ch,
                            fonts["answer"],
                            settings["text_color"]
                        )

                x += box
                if li != len(letters) - 1:
                    x += gap

            if punct:
                by = y + (fonts["cipher"].size + cipher_to_box_gap)
                draw_trailing_punct_forced_higher(
                    d=d,
                    x=x,
                    by=by,
                    box=box,
                    punct=punct,
                    punct_area_w=punct_w,
                    font=fonts["answer"],
                    fill=settings["text_color"],
                )
                x += punct_w

            if wi != len(line_words) - 1:
                x += space_w

        y += line_height

    if is_key and show_hints:
        y += footer_gap_above
        bb = d.textbbox((0, 0), "Ag", font=fonts["hint"])
        hint_line_h = (bb[3] - bb[1])
        for i, t in enumerate(footer_lines):
            _center_text_line(d, W, y + i * (hint_line_h + footer_line_gap), t, fonts["hint"], settings["text_color"])

    return img


# =========================
# HTML BUILDER
# =========================
def make_html_wrap_settings(settings) -> dict:
    """
    HTML ignores user size settings and uses the final interactive cipher defaults.
    Other settings still drive content, colors, titles, and output path.
    """
    html_settings = dict(settings)
    html_settings["box_size"] = HTML_DEFAULT_CELL_SIZE
    html_settings["box_gap"] = HTML_DEFAULT_CELL_GAP
    html_settings["space_width"] = HTML_DEFAULT_WORD_GAP
    html_settings["punct_width"] = int(settings.get("punct_width", 18))
    return html_settings

def build_html_lines(phrase: str, settings, mapping: Dict[str, str]) -> List[List[dict]]:
    html_wrap_settings = make_html_wrap_settings(settings)
    target_wrap_w = int(settings.get("dpi", 300) * 8.5)
    max_line_w = max(300, target_wrap_w - (OUTER_MARGIN * 2))

    words = tokenize_words(phrase)
    lines = wrap_words(words, html_wrap_settings, max_line_w)

    out_lines: List[List[dict]] = []
    for line_words in lines:
        row = []
        for token in line_words:
            punct = trailing_punct(token)
            letters = re.sub(r"[^A-Z0-9]", "", token)
            cipher_word = "".join(enc_char(ch, mapping) for ch in letters)
            row.append({
                "cipher": cipher_word,
                "punct": punct,
            })
        out_lines.append(row)
    return out_lines

def build_solution_map_for_phrase(phrase: str, mapping: Dict[str, str]) -> Dict[str, str]:
    solution_map: Dict[str, str] = {}
    for tok in tokenize_words(phrase):
        letters = re.sub(r"[^A-Z0-9]", "", tok)
        for plain_ch in letters:
            if plain_ch in ALPH:
                cipher_ch = enc_char(plain_ch, mapping)
                solution_map[cipher_ch] = plain_ch
    return dict(sorted(solution_map.items()))

def build_prefill_values_map(phrase: str, mapping: Dict[str, str], settings) -> Dict[str, str]:
    prefill_cipher_letters = settings.get("__prefill_cipher_letters", set()) or set()
    prefill_values: Dict[str, str] = {}
    for tok in tokenize_words(phrase):
        letters = re.sub(r"[^A-Z0-9]", "", tok)
        for plain_ch in letters:
            if plain_ch in ALPH:
                cipher_ch = enc_char(plain_ch, mapping)
                if cipher_ch in prefill_cipher_letters:
                    prefill_values[cipher_ch] = plain_ch
    return dict(sorted(prefill_values.items()))

def build_html_document(phrase: str, settings, mapping: Dict[str, str], cipher_label: str) -> str:
    puzzle_lines = build_html_lines(phrase, settings, mapping)
    solution_map = build_solution_map_for_phrase(phrase, mapping)
    prefill_values = build_prefill_values_map(phrase, mapping, settings)

    title_text = str(settings.get("title_text", "")).strip()
    page_title = title_text if title_text else "Interactive Cipher Puzzle"

    background_css = color_to_css(settings.get("background_color", "#ffffff"))
    text_css = color_to_css(settings.get("text_color", (0, 0, 0)))
    line_css = color_to_css(settings.get("box_outline", (0, 0, 0)))
    line_width = max(1, int(settings.get("box_outline_width", 2)))

    title_font_size = max(18, int(settings.get("title_font_size", 92)))
    cipher_font_size = max(18, int(settings.get("cipher_font_size", 44)))
    answer_font_size = max(18, int(settings.get("answer_font_size", 44)))

    title_block = ""
    if title_text:
        title_block = f'\n  <div class="cipher-title">{html.escape(title_text)}</div>\n'

    # JSON payloads
    puzzle_lines_json = json.dumps(puzzle_lines, ensure_ascii=False)
    solution_map_json = json.dumps(solution_map, ensure_ascii=False)
    prefill_values_json = json.dumps(prefill_values, ensure_ascii=False)

    # Keep the same size behavior as the final interactive HTML
    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(page_title)}</title>
</head>
<body>

<!-- puzzle -->
<style>
  .cipher-wrap {{
    --line: {line_css};
    --text: {text_css};
    --cell-size: {HTML_DEFAULT_CELL_SIZE}px;
    --cipher-size: clamp(18px, calc(var(--cell-size) * 0.42), {cipher_font_size}px);
    --entry-size: clamp(20px, calc(var(--cell-size) * 0.56), {answer_font_size}px);
    --title-size: {title_font_size}px;
    --box-outline-width: {line_width}px;

    width: 100%;
    min-height: auto;
    padding: 10px 14px 20px;
    background: {background_css};
    color: var(--text);
    font-family: Arial, Helvetica, sans-serif;
    display: flex;
    flex-direction: column;
    align-items: center;
    box-sizing: border-box;
  }}

  .cipher-wrap,
  .cipher-wrap * {{
    box-sizing: border-box;
  }}

  .cipher-title {{
    width: min(1800px, 100%);
    text-align: center;
    font-size: clamp(24px, 4vw, var(--title-size));
    line-height: 1.1;
    font-weight: 600;
    margin: 0 0 14px;
  }}

  .cipher-toolbar {{
    width: min(1800px, 100%);
    display: flex;
    justify-content: flex-end;
    align-items: center;
    gap: 8px;
    margin-bottom: 12px;
  }}

  .cipher-toolbar button {{
    border: 1px solid var(--line);
    background: #fff;
    color: var(--text);
    padding: 6px 12px;
    font-size: 12px;
    line-height: 1.2;
    cursor: pointer;
  }}

  .cipher-toolbar button:hover,
  .cipher-toolbar button:focus-visible {{
    background: #f6f6f6;
  }}

  .cipher-board {{
    width: min(1800px, 100%);
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 28px;
  }}

  .cipher-line {{
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: {HTML_DEFAULT_WORD_GAP}px;
    width: 100%;
  }}

  .cipher-word-wrap {{
    display: flex;
    align-items: flex-start;
    gap: 6px;
  }}

  .cipher-word {{
    display: flex;
    gap: {HTML_DEFAULT_CELL_GAP}px;
    align-items: flex-start;
  }}

  .cipher-cell {{
    width: var(--cell-size);
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8px;
  }}

  .cipher-letter {{
    width: 100%;
    text-align: center;
    font-size: var(--cipher-size);
    line-height: 1;
    font-weight: 400;
    letter-spacing: 0.02em;
    color: var(--text);
    user-select: none;
  }}

  .cipher-input {{
    width: 100%;
    height: var(--cell-size);
    border: var(--box-outline-width) solid var(--line);
    background: transparent;
    color: var(--text);
    text-align: center;
    text-transform: uppercase;
    font-size: var(--entry-size);
    line-height: 1;
    padding: 0;
    outline: none;
    border-radius: 0;
  }}

  .cipher-input:focus {{
    background: rgba(242, 247, 255, 0.85);
  }}

  .cipher-input.same-letter {{
    background: rgba(240, 240, 240, 0.7);
  }}

  .cipher-input.solution-showing {{
    background: rgba(245, 245, 245, 0.95);
  }}

  .cipher-punct {{
    font-size: var(--entry-size);
    line-height: 1;
    align-self: flex-end;
    padding-bottom: max(4px, calc(var(--cell-size) * 0.16));
    user-select: none;
  }}

  @media (max-width: 1100px) {{
    .cipher-line {{
      gap: 18px;
    }}

    .cipher-word {{
      gap: 6px;
    }}
  }}

  @media (max-width: 700px) {{
    .cipher-wrap {{
      padding-left: 8px;
      padding-right: 8px;
    }}

    .cipher-toolbar {{
      margin-bottom: 10px;
    }}

    .cipher-line {{
      gap: 14px;
    }}

    .cipher-word {{
      gap: 5px;
    }}

    .cipher-cell {{
      gap: 6px;
    }}
  }}
</style>

<div class="cipher-wrap">{title_block}  <div class="cipher-toolbar">
    <button type="button" id="cipher-show-solution">Show Solution</button>
    <button type="button" id="cipher-clear">Clear</button>
  </div>

  <div class="cipher-board" id="cipher-board" aria-label="Interactive cipher puzzle"></div>
</div>

<script>
  (() => {{
    const puzzleLines = {puzzle_lines_json};
    const solutionMap = {solution_map_json};
    const initialValues = {prefill_values_json};

    const board = document.getElementById("cipher-board");
    const wrap = document.querySelector(".cipher-wrap");
    const clearBtn = document.getElementById("cipher-clear");
    const showSolutionBtn = document.getElementById("cipher-show-solution");

    const allInputs = [];
    const inputByIndex = new Map();
    const inputsByCipherLetter = new Map();

    let cellCounter = 0;
    let solutionShowing = false;

    function registerInput(cipherLetter, input) {{
      if (!inputsByCipherLetter.has(cipherLetter)) {{
        inputsByCipherLetter.set(cipherLetter, []);
      }}
      inputsByCipherLetter.get(cipherLetter).push(input);
    }}

    function cleanValue(value) {{
      return value.toUpperCase().replace(/[^A-Z]/g, "").slice(0, 1);
    }}

    function focusByIndex(index) {{
      const el = inputByIndex.get(index);
      if (el) {{
        el.focus();
        el.select();
      }}
    }}

    function setGroupValue(cipherLetter, value, sourceInput = null) {{
      const cleaned = cleanValue(value);
      const group = inputsByCipherLetter.get(cipherLetter) || [];

      group.forEach((input) => {{
        input.value = cleaned;
        if (cleaned && sourceInput && input !== sourceInput) {{
          input.classList.add("same-letter");
          window.clearTimeout(input._sameLetterTimer);
          input._sameLetterTimer = window.setTimeout(() => {{
            input.classList.remove("same-letter");
          }}, 220);
        }}
      }});
    }}

    function setInputsDisabled(disabled) {{
      allInputs.forEach((input) => {{
        input.disabled = disabled;
        input.classList.toggle("solution-showing", disabled);
      }});
    }}

    function applyInitialValues() {{
      allInputs.forEach((input) => {{
        const cipherLetter = input.dataset.cipher;
        input.value = initialValues[cipherLetter] || "";
        input.classList.remove("same-letter");
      }});
    }}

    function hideSolution() {{
      solutionShowing = false;
      showSolutionBtn.textContent = "Show Solution";
      setInputsDisabled(false);
      applyInitialValues();
    }}

    function showSolution() {{
      solutionShowing = true;
      showSolutionBtn.textContent = "Hide Solution";

      allInputs.forEach((input) => {{
        const cipherLetter = input.dataset.cipher;
        input.value = solutionMap[cipherLetter] || "";
        input.classList.remove("same-letter");
      }});

      setInputsDisabled(true);
    }}

    function updateCellSize() {{
      const toolbar = document.querySelector(".cipher-toolbar");
      const wrapStyle = getComputedStyle(wrap);
      const padX = parseFloat(wrapStyle.paddingLeft) + parseFloat(wrapStyle.paddingRight);
      const padY = parseFloat(wrapStyle.paddingTop) + parseFloat(wrapStyle.paddingBottom);
      const toolbarHeight = toolbar ? toolbar.offsetHeight : 0;
      const title = document.querySelector(".cipher-title");
      const titleHeight = title ? title.offsetHeight : 0;
      const availableWidth = Math.max(260, wrap.clientWidth - padX);

      const longestLineCells = Math.max(
        ...puzzleLines.map(line => line.reduce((sum, word) => sum + word.cipher.length, 0))
      );

      const maxWordsInLine = Math.max(...puzzleLines.map(line => line.length));
      const wordGapEstimate = {HTML_DEFAULT_WORD_GAP} * Math.max(0, maxWordsInLine - 1);
      const perCell = Math.floor((availableWidth - wordGapEstimate) / Math.max(1, longestLineCells));

      const availableHeight = Math.max(220, window.innerHeight - toolbarHeight - titleHeight - padY - 50);
      const heightBased = Math.floor(availableHeight / 6.5);

      const cellSize = Math.max({HTML_DEFAULT_MIN_CELL}, Math.min({HTML_DEFAULT_MAX_CELL}, perCell, heightBased));
      wrap.style.setProperty("--cell-size", `${{cellSize}}px`);
    }}

    puzzleLines.forEach((lineWords, lineIndex) => {{
      const lineEl = document.createElement("div");
      lineEl.className = "cipher-line";
      lineEl.dataset.line = lineIndex;

      lineWords.forEach((wordObj) => {{
        const wordWrapEl = document.createElement("div");
        wordWrapEl.className = "cipher-word-wrap";

        const wordEl = document.createElement("div");
        wordEl.className = "cipher-word";

        [...wordObj.cipher].forEach((cipherLetter) => {{
          const cellEl = document.createElement("div");
          cellEl.className = "cipher-cell";

          const topLetter = document.createElement("div");
          topLetter.className = "cipher-letter";
          topLetter.textContent = cipherLetter;

          const input = document.createElement("input");
          input.className = "cipher-input";
          input.type = "text";
          input.inputMode = "text";
          input.autocomplete = "off";
          input.spellcheck = false;
          input.maxLength = 1;
          input.dataset.cipher = cipherLetter;
          input.dataset.index = String(cellCounter);
          input.setAttribute("aria-label", `Cipher letter ${{cipherLetter}}`);

          input.addEventListener("input", (e) => {{
            if (solutionShowing) return;

            const value = cleanValue(e.target.value);
            setGroupValue(cipherLetter, value, e.target);

            if (value) {{
              focusByIndex(Number(e.target.dataset.index) + 1);
            }}
          }});

          input.addEventListener("keydown", (e) => {{
            if (solutionShowing) {{
              e.preventDefault();
              return;
            }}

            const currentIndex = Number(e.target.dataset.index);
            const currentCipher = e.target.dataset.cipher;

            if (e.key === "ArrowLeft") {{
              e.preventDefault();
              focusByIndex(currentIndex - 1);
              return;
            }}

            if (e.key === "ArrowRight") {{
              e.preventDefault();
              focusByIndex(currentIndex + 1);
              return;
            }}

            if (e.key === "ArrowUp" || e.key === "ArrowDown") {{
              e.preventDefault();
              return;
            }}

            if (e.key === "Backspace") {{
              if (e.target.value) {{
                e.preventDefault();
                setGroupValue(currentCipher, "", e.target);
              }} else {{
                e.preventDefault();
                const prev = inputByIndex.get(currentIndex - 1);
                if (prev) {{
                  const prevCipher = prev.dataset.cipher;
                  if (!initialValues[prevCipher]) {{
                    setGroupValue(prevCipher, "", prev);
                  }}
                  prev.focus();
                }}
              }}
              return;
            }}

            if (e.key === "Delete") {{
              e.preventDefault();
              if (!initialValues[currentCipher]) {{
                setGroupValue(currentCipher, "", e.target);
              }}
              return;
            }}

            if (e.key === " " || e.key === "Spacebar") {{
              e.preventDefault();
            }}
          }});

          input.addEventListener("focus", (e) => {{
            if (!solutionShowing) {{
              e.target.select();
            }}
          }});

          cellEl.appendChild(topLetter);
          cellEl.appendChild(input);
          wordEl.appendChild(cellEl);

          allInputs.push(input);
          inputByIndex.set(cellCounter, input);
          registerInput(cipherLetter, input);
          cellCounter += 1;
        }});

        wordWrapEl.appendChild(wordEl);

        if (wordObj.punct) {{
          const punctEl = document.createElement("div");
          punctEl.className = "cipher-punct";
          punctEl.textContent = wordObj.punct;
          wordWrapEl.appendChild(punctEl);
        }}

        lineEl.appendChild(wordWrapEl);
      }});

      board.appendChild(lineEl);
    }});

    clearBtn.addEventListener("click", () => {{
      hideSolution();
      if (allInputs[0]) {{
        allInputs[0].focus();
      }}
    }});

    showSolutionBtn.addEventListener("click", () => {{
      if (solutionShowing) {{
        hideSolution();
        if (allInputs[0]) {{
          allInputs[0].focus();
        }}
      }} else {{
        showSolution();
      }}
    }});

    applyInitialValues();
    updateCellSize();
    window.addEventListener("resize", updateCellSize);

    if (allInputs[0]) {{
      allInputs[0].focus();
    }}
  }})();
</script>
<!-- /puzzle -->

</body>
</html>
"""
    return html_doc


# =========================
# SAVE
# =========================
def save_outputs(puzzle_img: Image.Image, key_img: Image.Image, settings):
    dpi = int(settings["dpi"])
    base = settings["output_basename"]
    out_type = str(settings["output_type"]).strip().upper()

    if out_type == "PNG":
        puzzle_file = out_path(settings, f"{base}.png")
        key_file = out_path(settings, f"{base}_key.png")
        puzzle_img.save(puzzle_file.as_posix(), dpi=(dpi, dpi))
        key_img.save(key_file.as_posix(), dpi=(dpi, dpi))
        print("Saved:", puzzle_file, key_file)
        return

    if out_type == "PDF":
        pdf_file = out_path(settings, f"{base}.pdf")
        p0 = puzzle_img.convert("RGB")
        p1 = key_img.convert("RGB")
        p0.save(pdf_file.as_posix(), save_all=True, append_images=[p1], resolution=dpi)
        print("Saved:", pdf_file)
        return

    raise ValueError('output_type must be "HTML", "PNG", or "PDF"')

def save_html_output(html_text: str, settings):
    base = settings["output_basename"]
    html_file = out_path(settings, f"{base}.html")
    html_file.write_text(html_text, encoding="utf-8")
    print("Saved:", html_file)


# =========================
# MAIN
# =========================
def generate(phrase: str, settings=SETTINGS):
    phrase = normalize_phrase(phrase)
    settings = dict(settings)

    if settings.get("seed", None) is not None:
        current_rng().seed(settings["seed"])

    out_type = str(settings.get("output_type", "HTML")).strip().upper()

    _, mapping, label = build_cipher_mapping(settings)

    qty = settings.get("prefill_letter_qty", 0)
    try:
        qty = int(qty)
    except Exception:
        qty = 0
    qty = max(0, qty)

    if qty > 0:
        tokens = tokenize_words(phrase)
        used_cipher_letters = []
        seen = set()
        for tok in tokens:
            letters = re.sub(r"[^A-Z0-9]", "", tok)
            for plain_ch in letters:
                if plain_ch in ALPH:
                    cipher_ch = enc_char(plain_ch, mapping)
                    if cipher_ch in ALPH and cipher_ch not in seen:
                        seen.add(cipher_ch)
                        used_cipher_letters.append(cipher_ch)

        if used_cipher_letters:
            k = min(qty, len(used_cipher_letters))
            rng = random.Random(settings.get("seed", None))
            settings["__prefill_cipher_letters"] = set(rng.sample(used_cipher_letters, k))
        else:
            settings["__prefill_cipher_letters"] = set()
    else:
        settings["__prefill_cipher_letters"] = set()

    if out_type == "HTML":
        html_doc = build_html_document(phrase, settings, mapping, label)
        save_html_output(html_doc, settings)
        return

    puzzle = build_page(phrase, settings, mapping, label, is_key=False)
    key = build_page(phrase, settings, mapping, label, is_key=True)
    save_outputs(puzzle, key, settings)
