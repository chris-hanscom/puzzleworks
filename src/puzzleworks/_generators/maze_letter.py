import json
import re
from pathlib import Path
from typing import List, Tuple, Set
from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_rng, output_directory

# =========================
# SETTINGS
# =========================
SETTINGS = {
    # ---------- Output ----------
    "output_type": "HTML",                # "HTML", "PNG" or "PDF"
    "output_basename": "path_phrase_puzzle",
    "dpi": 300,

    # ---------- Grid ----------
    "grid_size": 20,
    "cell_size": 48,
    "cell_gap": 0,

    # ---------- Titles ----------
    "title_text": "",
    "key_title_text": "",

    # ---------- Fonts ----------
    "font_path": None,

    # ---------- Letter Fit (grid letters) ----------
    "letter_fill_ratio": 0.50,
    "letter_fit_chars": "MWQEZ",

    # ---------- Colors ----------
    "background_color": "#FFFFFF",
    "grid_line_color": (0, 0, 0),
    "letter_color": (0, 0, 0),

    # ---------- Solution Key Fill ----------
    "solution_cell_fill": (235, 235, 235),

    # ---------- Marker Symbols ----------
    "show_start_marker": True,
    "show_end_marker": True,
    "marker_color": (0, 0, 0),
    "marker_stroke": 3,
    "marker_inset_ratio": 0.06,           # smaller = closer to border (bigger symbol)

    # ---------- Sentence Blocks (page + key section) ----------
    "blocks_box_size": 42,
    "blocks_box_gap": 10,
    "blocks_word_gap": 34,
    "blocks_line_gap": 40,

    # ---------- Prefill letters in blocks puzzle page ----------
    "prefill_letter_qty": 8,              # set 0 for none

    # ---------- Layout Margins ----------
    "outer_margin_x": 80,
    "top_margin": 50,                     # since titles are blank
    "below_legend_margin": 35,            # minimal bottom whitespace
    "gap_between_key_grid_and_blocks": 10,

    # ---------- Optional reproducibility ----------
    "seed": None,
}

DIRS = [(0, 1), (1, 0), (0, -1), (-1, 0)]


# =========================
# HELPERS
# =========================
def get_output_dir(settings) -> Path:
    return output_directory(settings)


def in_bounds(r, c, n):
    return 0 <= r < n and 0 <= c < n


def neighbors(r, c, n):
    for dr, dc in DIRS:
        nr, nc = r + dr, c + dc
        if in_bounds(nr, nc, n):
            yield nr, nc


def clean_phrase_letters(phrase: str) -> List[str]:
    return [c for c in phrase.upper() if c.isalpha()]


def tokenize_words(phrase: str) -> List[str]:
    token_re = re.compile(r"[A-Za-z]+(?:[’'][A-Za-z]+)*|[.,!?;:…]|[—–-]")
    return token_re.findall(phrase)


def choose_prefill_indices(total_letters: int, qty: int) -> Set[int]:
    if total_letters <= 0 or qty <= 0:
        return set()
    qty = min(qty, total_letters)

    picks = set()
    for i in range(qty):
        start = (i * total_letters) // qty
        end = ((i + 1) * total_letters) // qty - 1
        if end < start:
            end = start
        picks.add(current_rng().randint(start, end))
    return picks


def normalize_color(color) -> Tuple[int, int, int]:
    if isinstance(color, str):
        color = color.strip()
        if color.startswith("#"):
            hex_color = color[1:]
            if len(hex_color) == 3:
                hex_color = "".join(ch * 2 for ch in hex_color)
            if len(hex_color) != 6:
                raise ValueError(f"Invalid hex color: {color}")
            return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
        raise ValueError(f"Unsupported color string: {color}")

    if isinstance(color, (tuple, list)) and len(color) >= 3:
        return tuple(int(max(0, min(255, v))) for v in color[:3])

    raise ValueError(f"Unsupported color format: {color}")


def color_to_hex(color) -> str:
    r, g, b = normalize_color(color)
    return f"#{r:02X}{g:02X}{b:02X}"


# =========================
# PATH GENERATION
# =========================
def generate_path(n: int, length: int) -> List[Tuple[int, int]]:
    while True:
        path = []
        used = set()

        r = current_rng().randint(0, n - 1)
        c = current_rng().randint(0, n - 1)
        path.append((r, c))
        used.add((r, c))

        for _ in range(length - 1):
            options = []
            for nr, nc in neighbors(r, c, n):
                if (nr, nc) not in used:
                    if sum((nn in used) for nn in neighbors(nr, nc, n)) <= 1:
                        options.append((nr, nc))

            if not options:
                break

            r, c = current_rng().choice(options)
            path.append((r, c))
            used.add((r, c))

        if len(path) == length:
            return path


# =========================
# GRID GENERATION
# =========================
def build_grid(phrase: str, settings):
    n = settings["grid_size"]
    letters = clean_phrase_letters(phrase)
    path = generate_path(n, len(letters))

    grid = [["" for _ in range(n)] for _ in range(n)]
    for (r, c), ch in zip(path, letters):
        grid[r][c] = ch

    for r in range(n):
        for c in range(n):
            if grid[r][c] == "":
                grid[r][c] = current_rng().choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ")

    return grid, path


# =========================
# FONT HELPERS
# =========================
def load_font(path, size):
    if path:
        return ImageFont.truetype(path, size)
    for name in ("DejaVuSans-Bold.ttf", "DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def fit_letter_font(cell_size, font_path, fill_ratio, fit_chars):
    target = int(cell_size * float(fill_ratio))
    lo, hi = 1, cell_size * 6
    best = load_font(font_path, 10)

    tmp = Image.new("RGB", (20, 20), "white")
    md = ImageDraw.Draw(tmp)

    while lo <= hi:
        mid = (lo + hi) // 2
        font = load_font(font_path, mid)

        worst_w = worst_h = 0
        for ch in fit_chars:
            bb = md.textbbox((0, 0), ch, font=font)
            w = bb[2] - bb[0]
            h = bb[3] - bb[1]
            worst_w = max(worst_w, w)
            worst_h = max(worst_h, h)

        if worst_w <= target and worst_h <= target:
            best = font
            lo = mid + 1
        else:
            hi = mid - 1

    return best


# =========================
# MARKERS
# =========================
def draw_inset_circle(d: ImageDraw.ImageDraw, x: int, y: int, cs: int, inset: int, color, stroke: int):
    d.ellipse([x + inset, y + inset, x + cs - inset, y + cs - inset], outline=color, width=stroke)


def draw_inset_octagon(d: ImageDraw.ImageDraw, x: int, y: int, cs: int, inset: int, color, stroke: int):
    left = x + inset
    top = y + inset
    right = x + cs - inset
    bottom = y + cs - inset
    w = right - left
    h = bottom - top
    cut = max(1, int(min(w, h) * 0.28))
    pts = [
        (left + cut, top),
        (right - cut, top),
        (right, top + cut),
        (right, bottom - cut),
        (right - cut, bottom),
        (left + cut, bottom),
        (left, bottom - cut),
        (left, top + cut),
    ]
    d.polygon(pts, outline=color, width=stroke)


# =========================
# LEGEND (CENTERED)
# =========================
def draw_centered_legend(d: ImageDraw.ImageDraw, settings, x_center: int, y_top: int, cs: int, legend_font):
    items = []
    if settings.get("show_start_marker", True):
        items.append(("Start", "circle"))
    if settings.get("show_end_marker", True):
        items.append(("End", "octagon"))
    if not items:
        return 0

    marker_color = normalize_color(settings.get("marker_color", (0, 0, 0)))
    stroke = int(settings.get("marker_stroke", 3))

    sym_size = int(cs * 0.90)
    sym_inset = max(1, int(sym_size * float(settings.get("marker_inset_ratio", 0.06))))

    text_gap = max(10, int(cs * 0.25))
    item_gap = max(30, int(cs * 0.90))

    def item_width(label: str) -> int:
        tw = int(d.textlength(label, font=legend_font))
        return sym_size + text_gap + tw

    total_w = 0
    for i, (label, _) in enumerate(items):
        total_w += item_width(label)
        if i != len(items) - 1:
            total_w += item_gap

    x = int(x_center - total_w / 2)
    max_bottom = y_top

    for i, (label, shape) in enumerate(items):
        sx, sy = x, y_top

        if shape == "circle":
            draw_inset_circle(d, sx, sy, sym_size, sym_inset, marker_color, stroke)
        else:
            draw_inset_octagon(d, sx, sy, sym_size, sym_inset, marker_color, stroke)

        bb = d.textbbox((0, 0), label, font=legend_font)
        th = bb[3] - bb[1]
        tx = sx + sym_size + text_gap
        ty = sy + (sym_size - th) / 2 - bb[1]
        d.text((tx, ty), label, font=legend_font, fill=normalize_color(settings["letter_color"]))
        max_bottom = max(max_bottom, ty + th, sy + sym_size)

        x += item_width(label)
        if i != len(items) - 1:
            x += item_gap

    return max_bottom - y_top


# =========================
# GRID PAGE (puzzle or key)
# =========================
def draw_grid_page(grid, path, settings, is_key=False):
    n = settings["grid_size"]
    cs = settings["cell_size"]
    mx = int(settings.get("outer_margin_x", 80))
    top = int(settings.get("top_margin", 50))
    bottom_pad = int(settings.get("below_legend_margin", 35))

    bg_color = normalize_color(settings["background_color"])
    grid_line_color = normalize_color(settings["grid_line_color"])
    letter_color = normalize_color(settings["letter_color"])
    solution_fill = normalize_color(settings.get("solution_cell_fill", (235, 235, 235)))
    marker_color = normalize_color(settings.get("marker_color", (0, 0, 0)))

    W = mx * 2 + n * cs
    gx, gy = mx, top

    legend_font = load_font(settings["font_path"], max(12, int(cs * 0.38)))
    legend_pad_top = int(cs * 0.35)

    tmp = Image.new("RGB", (W, 200), bg_color)
    md = ImageDraw.Draw(tmp)
    legend_h = draw_centered_legend(md, settings, W // 2, 0, cs, legend_font)

    H = gy + n * cs + legend_pad_top + legend_h + bottom_pad
    img = Image.new("RGB", (W, H), bg_color)
    d = ImageDraw.Draw(img)

    letter_font = fit_letter_font(cs, settings["font_path"], settings["letter_fill_ratio"], settings["letter_fit_chars"])

    path_set = set(path)

    for r in range(n):
        for c in range(n):
            x = gx + c * cs
            y = gy + r * cs
            fill = solution_fill if (is_key and (r, c) in path_set) else None

            d.rectangle([x, y, x + cs, y + cs], outline=grid_line_color, width=2, fill=fill)

            ch = grid[r][c]
            bb = d.textbbox((0, 0), ch, font=letter_font)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            tx = x + (cs - tw) / 2 - bb[0]
            ty = y + (cs - th) / 2 - bb[1]
            d.text((tx, ty), ch, font=letter_font, fill=letter_color)

    sr, sc = path[0]
    er, ec = path[-1]

    stroke = int(settings.get("marker_stroke", 3))
    inset = max(1, int(cs * float(settings.get("marker_inset_ratio", 0.06))))

    def cell_xy(rr, cc):
        return gx + cc * cs, gy + rr * cs

    if settings.get("show_start_marker", True):
        x, y = cell_xy(sr, sc)
        draw_inset_circle(d, x, y, cs, inset, marker_color, stroke)

    if settings.get("show_end_marker", True):
        x, y = cell_xy(er, ec)
        draw_inset_octagon(d, x, y, cs, inset, marker_color, stroke)

    legend_y = gy + n * cs + legend_pad_top
    draw_centered_legend(d, settings, W // 2, legend_y, cs, legend_font)

    return img


# =========================
# SENTENCE BLOCKS PAGE (empty/prefilled or filled)
# =========================
def draw_sentence_blocks_page(phrase: str, settings, filled: bool):
    tokens = tokenize_words(phrase)

    mx = int(settings.get("outer_margin_x", 80))
    top = int(settings.get("top_margin", 50))

    W = mx * 2 + settings["grid_size"] * settings["cell_size"]

    box = int(settings.get("blocks_box_size", 52))
    gap = int(settings.get("blocks_box_gap", 10))
    word_gap = int(settings.get("blocks_word_gap", 34))
    line_gap = int(settings.get("blocks_line_gap", 70))
    bottom = int(settings.get("below_legend_margin", 35))

    bg_color = normalize_color(settings["background_color"])
    grid_line_color = normalize_color(settings["grid_line_color"])
    letter_color = normalize_color(settings["letter_color"])
    solution_fill = normalize_color(settings.get("solution_cell_fill", (235, 235, 235)))

    max_line_w = W - (mx * 2)

    punct_font = load_font(settings["font_path"], max(10, int(box * 0.70)))

    def is_word(tok: str) -> bool:
        return bool(re.fullmatch(r"[A-Za-z]+(?:[’'][A-Za-z]+)*", tok))

    def word_w(w: str) -> int:
        letters = [ch for ch in w if ch.isalpha()]
        count = len(letters)
        if count <= 0:
            return 0
        return count * box + (count - 1) * gap

    tmp = Image.new("RGB", (W, 200), bg_color)
    md = ImageDraw.Draw(tmp)

    def punct_w(p: str) -> int:
        tw = int(md.textlength(p, font=punct_font))
        return tw + max(2, int(box * 0.10))

    lines: List[List[str]] = []
    cur: List[str] = []
    cur_w = 0

    def tok_w(tok: str) -> int:
        return word_w(tok) if is_word(tok) else punct_w(tok)

    def tok_gap(prev_tok: str, next_tok: str) -> int:
        if not is_word(next_tok):
            return 0
        if not is_word(prev_tok):
            if prev_tok == ",":
                return max(10, int(box * 0.28))
            return max(6, int(box * 0.18))
        return word_gap

    for tok in tokens:
        if not cur:
            cur = [tok]
            cur_w = tok_w(tok)
            continue

        add = tok_gap(cur[-1], tok) + tok_w(tok)
        if cur_w + add > max_line_w:
            lines.append(cur)
            cur = [tok]
            cur_w = tok_w(tok)
        else:
            cur.append(tok)
            cur_w += add

    if cur:
        lines.append(cur)

    H = top + len(lines) * box + (len(lines) - 1) * line_gap + bottom
    img = Image.new("RGB", (W, H), bg_color)
    d = ImageDraw.Draw(img)

    total_letters = 0
    for tok in tokens:
        if is_word(tok):
            total_letters += sum(1 for ch in tok if ch.isalpha())

    prefill_qty = int(settings.get("prefill_letter_qty", 0))
    prefill_set = set()

    if (not filled) and prefill_qty > 0:
        prefill_set = choose_prefill_indices(total_letters, prefill_qty)

    block_letter_font = None
    if filled or prefill_set:
        block_letter_font = fit_letter_font(box, settings["font_path"], 0.70, "MWQEZ")

    global_idx = 0
    y = top

    for line in lines:
        lw = 0
        for i, tok in enumerate(line):
            if i == 0:
                lw += tok_w(tok)
            else:
                lw += tok_gap(line[i - 1], tok) + tok_w(tok)

        x = mx + (max_line_w - lw) // 2

        for ti, tok in enumerate(line):
            if ti != 0:
                x += tok_gap(line[ti - 1], tok)

            if is_word(tok):
                letters = [(j, ch) for j, ch in enumerate(tok) if ch.isalpha()]
                li = 0

                for j, ch in enumerate(tok):
                    if ch.isalpha():
                        fill_color = solution_fill if (not filled and global_idx in prefill_set) else None
                        d.rectangle([x, y, x + box, y + box], outline=grid_line_color, width=2, fill=fill_color)

                        draw_this = filled or (global_idx in prefill_set)
                        if draw_this and block_letter_font is not None:
                            bb = d.textbbox((0, 0), ch.upper(), font=block_letter_font)
                            tw, th = bb[2] - bb[0], bb[3] - bb[1]
                            tx = x + (box - tw) / 2 - bb[0]
                            ty = y + (box - th) / 2 - bb[1]
                            d.text((tx, ty), ch.upper(), font=block_letter_font, fill=letter_color)

                        global_idx += 1
                        x += box

                        li += 1
                        if li != len(letters):
                            x += gap

                    elif ch in ("'", "’"):
                        bb = d.textbbox((0, 0), ch, font=punct_font)
                        tw, th = bb[2] - bb[0], bb[3] - bb[1]
                        ax = x - (gap / 2) - (tw / 2) - bb[0]
                        ay = y + (box * 0.35) - (th / 2) - bb[1]
                        d.text((ax, ay), ch, font=punct_font, fill=letter_color)

            else:
                bb = d.textbbox((0, 0), tok, font=punct_font)
                tw, th = bb[2] - bb[0], bb[3] - bb[1]

                bottom_inset = max(1, int(box * 0.10))
                px = x - bb[0]
                py = y + box - th - bottom_inset - bb[1]

                d.text((px, py), tok, font=punct_font, fill=letter_color)
                x += punct_w(tok)

        y += box + line_gap

    return img


# =========================
# COMBINE KEY: grid key on top + filled blocks below
# =========================
def combine_key_with_filled_blocks(key_grid_img: Image.Image, filled_blocks_img: Image.Image, settings) -> Image.Image:
    gap = int(settings.get("gap_between_key_grid_and_blocks", 50))
    bg = normalize_color(settings["background_color"])

    W = max(key_grid_img.width, filled_blocks_img.width)
    H = key_grid_img.height + gap + filled_blocks_img.height

    out = Image.new("RGB", (W, H), bg)
    out.paste(key_grid_img, ((W - key_grid_img.width) // 2, 0))
    out.paste(filled_blocks_img, ((W - filled_blocks_img.width) // 2, key_grid_img.height + gap))
    return out


# =========================
# HTML HELPERS
# =========================
def build_html_answer_layout(phrase: str, settings) -> List[List[str]]:
    words = re.findall(r"[A-Za-z]+", phrase.upper())
    if not words:
        return []

    grid_size = max(1, int(settings["grid_size"]))
    approx_cell = 34
    approx_gap_between_words = 20
    approx_outer_width = min(1400, max(320, grid_size * 56))
    max_line_width = max(220, approx_outer_width - 24)

    lines = []
    current_line = []
    current_width = 0

    for word in words:
        word_width = len(word) * approx_cell + max(0, len(word) - 1) * 5
        extra = 0 if not current_line else approx_gap_between_words

        if current_line and current_width + extra + word_width > max_line_width:
            lines.append(current_line)
            current_line = [word]
            current_width = word_width
        else:
            current_line.append(word)
            current_width += extra + word_width

    if current_line:
        lines.append(current_line)

    return lines


def generate_html_puzzle(grid, path, phrase: str, settings) -> str:
    n = int(settings["grid_size"])
    if len(grid) != n or any(len(row) != n for row in grid):
        raise ValueError("Grid dimensions do not match grid_size")

    grid_data = ["".join(row) for row in grid]
    answer_layout = build_html_answer_layout(phrase, settings)
    phrase_letters = "".join(clean_phrase_letters(phrase))

    prefill_indices = sorted(choose_prefill_indices(len(phrase_letters), int(settings.get("prefill_letter_qty", 0))))
    prefill_path = [[path[i][0], path[i][1]] for i in prefill_indices]

    locked_prefix_len = 0
    while locked_prefix_len < len(phrase_letters) and locked_prefix_len in prefill_indices:
        locked_prefix_len += 1
    locked_prefix_path = [[path[i][0], path[i][1]] for i in range(locked_prefix_len)]

    background_color = color_to_hex(settings["background_color"])
    grid_line_color = color_to_hex(settings["grid_line_color"])
    letter_color = color_to_hex(settings["letter_color"])
    marker_color = color_to_hex(settings.get("marker_color", settings["grid_line_color"]))
    solution_fill = color_to_hex(settings.get("solution_cell_fill", (235, 235, 235)))

    show_start = "true" if settings.get("show_start_marker", True) else "false"
    show_end = "true" if settings.get("show_end_marker", True) else "false"

    start_r, start_c = path[0]
    end_r, end_c = path[-1]
    solution_path = [[r, c] for r, c in path]

    legend_parts = []
    if settings.get("show_start_marker", True):
        legend_parts.append(
            '<div class="wm-legend-item"><span class="wm-legend-shape start"></span><span>Start</span></div>'
        )
    if settings.get("show_end_marker", True):
        legend_parts.append(
            '<div class="wm-legend-item"><span class="wm-legend-shape end"></span><span>End</span></div>'
        )
    legend_html = "\n      ".join(legend_parts)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Interactive Word Maze</title>
</head>
<body>

<!-- puzzle -->
<style>
  .wm-wrap {{
    --line: {grid_line_color};
    --text: {letter_color};
    --cell: 40px;
    --cell-border: 1px;
    --selected: {solution_fill};
    --focus: #eef5ff;
    --board-max-w: 1400px;
    --answer-cell: 34px;
    --legend-shape: 22px;

    width: 100%;
    min-height: 100dvh;
    padding: 8px 10px 14px;
    background: {background_color};
    color: var(--text);
    font-family: Arial, Helvetica, sans-serif;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    align-items: center;
  }}

  .wm-wrap,
  .wm-wrap * {{
    box-sizing: border-box;
  }}

  .wm-toolbar {{
    width: min(var(--board-max-w), 100%);
    min-height: 40px;
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    align-items: center;
    gap: 8px 12px;
    margin-bottom: 8px;
  }}

  .wm-toolbar button {{
    border: 1px solid var(--line);
    background: #fff;
    color: var(--text);
    padding: 6px 10px;
    font-size: 12px;
    line-height: 1.2;
    cursor: pointer;
  }}

  .wm-toolbar button:hover,
  .wm-toolbar button:focus-visible {{
    background: #f5f5f5;
  }}

  .wm-board-area {{
    width: min(var(--board-max-w), 100%);
    flex: 1 1 auto;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 10px;
  }}

  .wm-grid-wrap {{
    width: 100%;
    display: flex;
    justify-content: center;
  }}

  .wm-grid {{
    display: grid;
    grid-template-columns: repeat({n}, var(--cell));
    grid-template-rows: repeat({n}, var(--cell));
    gap: 0;
    background: transparent;
    touch-action: manipulation;
    user-select: none;
  }}

  .wm-cell {{
    width: var(--cell);
    height: var(--cell);
    border: var(--cell-border) solid var(--line);
    margin: 0;
    margin-right: -1px;
    margin-bottom: -1px;
    padding: 0;
    background: #fff;
    color: var(--text);
    font: 400 clamp(14px, calc(var(--cell) * 0.48), 28px) / 1 Arial, Helvetica, sans-serif;
    display: flex;
    align-items: center;
    justify-content: center;
    position: relative;
    cursor: pointer;
  }}

  .wm-cell:hover,
  .wm-cell:focus-visible {{
    z-index: 2;
    outline: 2px solid #8fb4ff;
    outline-offset: -2px;
  }}

  .wm-cell.selected {{
    background: var(--selected);
  }}

  .wm-cell.locked {{
    background: var(--selected);
  }}

  .wm-cell.start::after,
  .wm-cell.end::after {{
    content: "";
    position: absolute;
    inset: max(2px, calc(var(--cell) * 0.08));
    border: 2px solid {marker_color};
    pointer-events: none;
  }}

  .wm-cell.start::after {{
    border-radius: 999px;
  }}

  .wm-cell.end::after {{
    clip-path: polygon(
      30% 0%, 70% 0%,
      100% 30%, 100% 70%,
      70% 100%, 30% 100%,
      0% 70%, 0% 30%
    );
  }}

  .wm-legend {{
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 14px 18px;
    font-size: 12px;
    line-height: 1.1;
    color: var(--text);
  }}

  .wm-legend-item {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
  }}

  .wm-legend-shape {{
    width: var(--legend-shape);
    height: var(--legend-shape);
    border: 2px solid {marker_color};
    background: #fff;
    flex: 0 0 auto;
  }}

  .wm-legend-shape.start {{
    border-radius: 999px;
  }}

  .wm-legend-shape.end {{
    clip-path: polygon(
      30% 0%, 70% 0%,
      100% 30%, 100% 70%,
      70% 100%, 30% 100%,
      0% 70%, 0% 30%
    );
  }}

  .wm-answer {{
    width: min(var(--board-max-w), 100%);
    margin-top: 2px;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 10px;
  }}

  .wm-answer-line {{
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 10px 20px;
    width: 100%;
  }}

  .wm-word {{
    display: flex;
    gap: 5px;
  }}

  .wm-letter {{
    width: var(--answer-cell);
    height: var(--answer-cell);
    border: 1px solid var(--line);
    background: transparent;
    color: var(--text);
    text-align: center;
    text-transform: uppercase;
    font-size: clamp(15px, calc(var(--answer-cell) * 0.62), 24px);
    line-height: 1;
    padding: 0;
    outline: none;
    border-radius: 0;
    cursor: default;
  }}

  .wm-letter:focus {{
    outline: none;
    background: transparent;
  }}

  .wm-letter.locked {{
    cursor: default;
  }}

  @media (max-width: 820px) {{
    .wm-wrap {{
      padding-left: 6px;
      padding-right: 6px;
    }}

    .wm-toolbar {{
      justify-content: center;
      gap: 8px 10px;
    }}

    .wm-answer-line {{
      gap: 8px 14px;
    }}

    .wm-word {{
      gap: 4px;
    }}
  }}
</style>

<div class="wm-wrap" id="wm-wrap">
  <div class="wm-toolbar">
    <button type="button" id="wm-show-solution">Show Solution</button>
    <button type="button" id="wm-clear">Clear</button>
  </div>

  <div class="wm-board-area">
    <div class="wm-grid-wrap">
      <div class="wm-grid" id="wm-grid" aria-label="Interactive word maze"></div>
    </div>

    <div class="wm-legend" aria-hidden="true">
      {legend_html}
    </div>

    <div class="wm-answer" id="wm-answer" aria-label="Answer entry area"></div>
  </div>
</div>

<script>
  (() => {{
    const gridData = {json.dumps(grid_data, ensure_ascii=False)};
    const answerLayout = {json.dumps(answer_layout, ensure_ascii=False)};
    const phrase = {json.dumps(phrase_letters, ensure_ascii=False)};

    const prefillIndexes = new Set({json.dumps(prefill_indices, ensure_ascii=False)});
    const prefillPath = {json.dumps(prefill_path, ensure_ascii=False)};
    const lockedPrefixPath = {json.dumps(locked_prefix_path, ensure_ascii=False)};

    const startCell = {{ r: {start_r}, c: {start_c} }};
    const endCell = {{ r: {end_r}, c: {end_c} }};
    const solutionPath = {json.dumps(solution_path, ensure_ascii=False)};
    const showStartMarker = {show_start};
    const showEndMarker = {show_end};

    const wrapEl = document.getElementById("wm-wrap");
    const gridEl = document.getElementById("wm-grid");
    const answerEl = document.getElementById("wm-answer");
    const showSolutionBtn = document.getElementById("wm-show-solution");
    const clearBtn = document.getElementById("wm-clear");

    const cellButtons = new Map();
    const answerInputs = [];
    const lockedGridKeys = new Set(prefillPath.map(([r, c]) => `${{r}},${{c}}`));

    let selectedPath = lockedPrefixPath.map(([r, c]) => ({{ r, c }}));
    let solutionShowing = false;

    function key(r, c) {{
      return `${{r}},${{c}}`;
    }}

    function isStart(r, c) {{
      return showStartMarker && r === startCell.r && c === startCell.c;
    }}

    function isEnd(r, c) {{
      return showEndMarker && r === endCell.r && c === endCell.c;
    }}

    function isOrthAdjacent(a, b) {{
      return Math.abs(a.r - b.r) + Math.abs(a.c - b.c) === 1;
    }}

    function currentAnchor() {{
      return selectedPath.length ? selectedPath[selectedPath.length - 1] : startCell;
    }}

    function isLockedGridCell(r, c) {{
      return lockedGridKeys.has(key(r, c));
    }}

    function syncSelectedUI() {{
      cellButtons.forEach((btn) => {{
        btn.classList.remove("selected");
        btn.classList.remove("locked");
      }});

      selectedPath.forEach((pos) => {{
        const btn = cellButtons.get(key(pos.r, pos.c));
        if (btn) btn.classList.add("selected");
      }});

      lockedGridKeys.forEach((k) => {{
        const btn = cellButtons.get(k);
        if (btn) btn.classList.add("locked");
      }});
    }}

    function clearAnswerInputs() {{
      answerInputs.forEach((input, index) => {{
        input.readOnly = true;
        input.classList.add("locked");

        if (prefillIndexes.has(index)) {{
          input.value = phrase[index] || "";
          delete input.dataset.autoFill;
        }} else {{
          input.value = "";
          delete input.dataset.autoFill;
        }}
      }});
    }}

    function rebuildAutoFill() {{
      answerInputs.forEach((input, index) => {{
        if (prefillIndexes.has(index)) {{
          input.value = phrase[index] || "";
          input.readOnly = true;
          input.classList.add("locked");
          delete input.dataset.autoFill;
          return;
        }}

        if (index >= selectedPath.length && input.dataset.autoFill === "1") {{
          input.value = "";
          delete input.dataset.autoFill;
        }}
      }});

      selectedPath.forEach((pos, index) => {{
        if (answerInputs[index]) {{
          inputLetter(answerInputs[index], gridData[pos.r][pos.c], true, true);
        }}
      }});
    }}

    function inputLetter(input, value, auto = false, locked = true) {{
      input.value = value;
      if (auto) {{
        input.dataset.autoFill = "1";
      }} else {{
        delete input.dataset.autoFill;
      }}

      input.readOnly = true;
      if (locked) {{
        input.classList.add("locked");
      }}
    }}

    function resetPuzzle() {{
      solutionShowing = false;
      selectedPath = lockedPrefixPath.map(([r, c]) => ({{ r, c }}));
      syncSelectedUI();
      clearAnswerInputs();
      rebuildAutoFill();
    }}

    function showSolution() {{
      solutionShowing = true;
      selectedPath = solutionPath.map(([r, c]) => ({{ r, c }}));
      syncSelectedUI();

      let phraseIndex = 0;
      answerInputs.forEach((input) => {{
        inputLetter(input, phrase[phraseIndex] || "", true, true);
        phraseIndex += 1;
      }});
    }}

    function handleCellClick(r, c) {{
      if (solutionShowing) return;

      const clicked = {{ r, c }};
      const alreadyIndex = selectedPath.findIndex((p) => p.r === r && p.c === c);

      if (selectedPath.length === 0) {{
        if (!(r === startCell.r && c === startCell.c)) return;
        selectedPath.push(clicked);
        syncSelectedUI();
        rebuildAutoFill();
        return;
      }}

      if (alreadyIndex === selectedPath.length - 1) {{
        if (isLockedGridCell(r, c)) return;
        selectedPath.pop();
        syncSelectedUI();
        rebuildAutoFill();
        return;
      }}

      if (alreadyIndex !== -1) return;

      const anchor = currentAnchor();
      if (!isOrthAdjacent(anchor, clicked)) return;

      selectedPath.push(clicked);
      syncSelectedUI();
      rebuildAutoFill();
    }}

    function buildGrid() {{
      gridData.forEach((row, r) => {{
        [...row].forEach((letter, c) => {{
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "wm-cell";
          btn.textContent = letter;
          btn.setAttribute("aria-label", `Row ${{r + 1}} column ${{c + 1}}: ${{letter}}`);

          if (isStart(r, c)) btn.classList.add("start");
          if (isEnd(r, c)) btn.classList.add("end");
          if (isLockedGridCell(r, c)) btn.classList.add("locked");

          btn.addEventListener("click", () => handleCellClick(r, c));

          gridEl.appendChild(btn);
          cellButtons.set(key(r, c), btn);
        }});
      }});
    }}

    function buildAnswerArea() {{
      let globalIndex = 0;

      answerLayout.forEach((line) => {{
        const lineEl = document.createElement("div");
        lineEl.className = "wm-answer-line";

        line.forEach((word) => {{
          const wordEl = document.createElement("div");
          wordEl.className = "wm-word";

          [...word].forEach(() => {{
            const input = document.createElement("input");
            input.type = "text";
            input.className = "wm-letter";
            input.maxLength = 1;
            input.autocomplete = "off";
            input.spellcheck = false;
            input.inputMode = "none";
            input.dataset.index = String(globalIndex);
            input.readOnly = true;
            input.classList.add("locked");

            if (prefillIndexes.has(globalIndex)) {{
              input.value = phrase[globalIndex] || "";
            }}

            answerInputs.push(input);
            wordEl.appendChild(input);
            globalIndex += 1;
          }});

          lineEl.appendChild(wordEl);
        }});

        answerEl.appendChild(lineEl);
      }});
    }}

    function fitPuzzleToWindow() {{
      const vh = window.innerHeight || 900;
      const vw = wrapEl.clientWidth || 1200;

      const wrapStyles = getComputedStyle(wrapEl);
      const wrapPadY = parseFloat(wrapStyles.paddingTop) + parseFloat(wrapStyles.paddingBottom);

      const toolbar = wrapEl.querySelector(".wm-toolbar");
      const legend = wrapEl.querySelector(".wm-legend");
      const answer = wrapEl.querySelector(".wm-answer");

      const toolbarH = toolbar ? toolbar.offsetHeight : 0;
      const legendH = legend ? legend.offsetHeight : 0;
      const answerH = answer ? answer.offsetHeight : 0;

      const availableH = Math.max(320, vh - wrapPadY - toolbarH - legendH - answerH - 20);
      const availableW = Math.max(320, Math.min(vw, 1400) - 4);

      const sizeByWidth = Math.floor(availableW / {n});
      const sizeByHeight = Math.floor(availableH / {n});

      const cellSize = Math.max(22, Math.min(56, sizeByWidth, sizeByHeight));
      wrapEl.style.setProperty("--cell", `${{cellSize}}px`);

      const answerCell = Math.max(20, Math.min(38, Math.round(cellSize * 0.78)));
      wrapEl.style.setProperty("--answer-cell", `${{answerCell}}px`);

      const legendShape = Math.max(16, Math.min(24, Math.round(cellSize * 0.5)));
      wrapEl.style.setProperty("--legend-shape", `${{legendShape}}px`);
    }}

    showSolutionBtn.addEventListener("click", () => {{
      showSolution();
    }});

    clearBtn.addEventListener("click", () => {{
      resetPuzzle();
    }});

    buildGrid();
    buildAnswerArea();
    syncSelectedUI();
    clearAnswerInputs();
    rebuildAutoFill();
    fitPuzzleToWindow();
    window.addEventListener("resize", fitPuzzleToWindow);
  }})();
</script>
<!-- /puzzle -->

</body>
</html>
"""


# =========================
# SAVE
# =========================
def save_outputs(
    puzzle_img: Image.Image,
    key_combined_img: Image.Image,
    blocks_img: Image.Image,
    settings,
    html_text: str = None
):
    dpi = int(settings["dpi"])
    base = settings["output_basename"]
    out_dir = get_output_dir(settings)
    out_dir.mkdir(parents=True, exist_ok=True)

    out_type = str(settings["output_type"]).strip().upper()

    if out_type == "HTML":
        if html_text is None:
            raise ValueError("html_text is required when output_type is HTML")

        html_path = out_dir / f"{base}.html"
        html_path.write_text(html_text, encoding="utf-8")
        print("Saved:", html_path)
        return

    if out_type == "PNG":
        puzzle_img.save(out_dir / f"{base}.png", dpi=(dpi, dpi))
        key_combined_img.save(out_dir / f"{base}_key.png", dpi=(dpi, dpi))
        blocks_img.save(out_dir / f"{base}_blocks.png", dpi=(dpi, dpi))
        print(
            "Saved:",
            out_dir / f"{base}.png",
            out_dir / f"{base}_key.png",
            out_dir / f"{base}_blocks.png"
        )
        return

    if out_type == "PDF":
        pdf = out_dir / f"{base}.pdf"
        p0 = puzzle_img.convert("RGB")
        p1 = key_combined_img.convert("RGB")
        p0.save(pdf, save_all=True, append_images=[p1], resolution=dpi)

        blocks_img.save(out_dir / f"{base}_blocks.png", dpi=(dpi, dpi))
        print("Saved:", pdf, "and", out_dir / f"{base}_blocks.png")
        return

    raise ValueError('output_type must be "HTML", "PNG" or "PDF"')


# =========================
# MAIN
# =========================
def generate(phrase: str, settings=SETTINGS, **overrides):
    local_settings = dict(settings)
    local_settings.update(overrides)

    if local_settings.get("seed") is not None:
        current_rng().seed(local_settings["seed"])

    grid, path = build_grid(phrase, local_settings)

    html_text = None
    out_type = str(local_settings["output_type"]).strip().upper()

    if out_type == "HTML":
        html_text = generate_html_puzzle(grid, path, phrase, local_settings)
        save_outputs(None, None, None, local_settings, html_text=html_text)
        return

    puzzle = draw_grid_page(grid, path, local_settings, is_key=False)
    key_grid = draw_grid_page(grid, path, local_settings, is_key=True)

    blocks_prefilled = draw_sentence_blocks_page(phrase, local_settings, filled=False)
    blocks_filled = draw_sentence_blocks_page(phrase, local_settings, filled=True)
    key_combined = combine_key_with_filled_blocks(key_grid, blocks_filled, local_settings)

    save_outputs(puzzle, key_combined, blocks_prefilled, local_settings)
