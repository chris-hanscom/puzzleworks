from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from PIL import Image, ImageDraw, ImageFont

from .._runtime import output_directory

Pos = Tuple[int, int]      # (row, col)
Edge = Tuple[str, str]     # (from_word, to_word) canonical (no trailing *)


# =========================
# SETTINGS (grouped)
# =========================
SETTINGS = {
    # ---------- Output ----------
    "output": {
        "basename": "compound_grid",
        "dpi": 300,
    },

    # ---------- Grid geometry ----------
    "grid": {
        "rows": 4,
        "cols": 4,
        "cell_size": 300,
        "cell_gap": 58,          # treated as minimum; multiplied by gap_multiplier
        "gap_multiplier": 1.45,  # more space between cells
        "outer_margin": 120,

        # Rectangular cell shape (no separate setting requested)
        "cell_w_scale": 1.55,
        "cell_h_scale": 0.85,
    },

    # ---------- Cell style ----------
    "cells": {
        "corner_radius_ratio": 0.18,
        "border_width": 12,          # final (pre-AA) thickness; internally scaled by aa_scale
        "given_fill": "#1F3F6B",     # DARKER given fill for strong contrast
        "normal_fill": "#bcbcbc",
    },

    # ---------- Colors ----------
    "colors": {
        "background": "#ececec",
        "gold_border": "#C9A227",
        "arrow": "#1f2937",
        "text_normal": "#0F172A",    # black text for NORMAL cells
        "text_given": "#FFFFFF",     # white text for GIVEN cells
    },

    # ---------- Text ----------
    "text": {
        "font_path": None,
        "font_scale": 0.26,          # relative to cell height
        "bold": True,
        "padding_ratio": 0.10,
    },

    # ---------- Arrows ----------
    "arrows": {
        "line_width": 12,        # base shaft width (pre-AA)
        "tail_extra": 3,         # extra thickness for the shaft (pre-AA)
        "head_length": 72,       # head size (pre-AA)
        "head_half": 36,         # head width/2 (pre-AA)
        "end_overlap": 18,       # tip overlaps into destination cell (pre-AA)
        "start_offset": 0,       # 0 => tail touches the source border
    },
}

AA_SCALE = 3  # supersampling AA (internal only)


# =========================
# Helpers: colors/fonts/output
# =========================
def _hex_to_rgb(h: str) -> Tuple[int, int, int]:
    s = h.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def _rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _darken(hex_color: str, factor: float = 0.72) -> str:
    r, g, b = _hex_to_rgb(hex_color)
    return _rgb_to_hex((int(r * factor), int(g * factor), int(b * factor)))


def _load_font(font_path: Optional[str], size: int, bold_prefer: bool):
    candidates: List[str] = []
    if font_path:
        candidates.append(font_path)
    if bold_prefer:
        candidates += ["arialbd.ttf", "DejaVuSans-Bold.ttf"]
    candidates += ["arial.ttf", "DejaVuSans.ttf"]

    for fp in candidates:
        try:
            return ImageFont.truetype(fp, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def _fit_font(draw: ImageDraw.ImageDraw, text: str, font_path: Optional[str],
              max_size: int, box_w: int, box_h: int, bold_prefer: bool):
    lo, hi = 6, max_size
    best = _load_font(font_path, lo, bold_prefer)
    while lo <= hi:
        mid = (lo + hi) // 2
        font = _load_font(font_path, mid, bold_prefer)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        if tw <= box_w and th <= box_h:
            best = font
            lo = mid + 1
        else:
            hi = mid - 1
    return best


# =========================
# Path parsing + auto-starring
# =========================
def _strip_star(s: str) -> str:
    s = s.strip()
    return s[:-1] if s.endswith("*") else s


def parse_paths_with_stars(lines: List[str]) -> Tuple[List[List[str]], Set[str]]:
    """
    Returns:
      paths_canon: list of paths, each list of canonical words (no trailing *)
      starred: set of canonical words that should be starred (NORMAL cells)

    Starred rules:
      - If user includes WORD* anywhere -> WORD becomes starred
      - Any word in the middle of any path becomes starred
      - Once starred, always starred
    """
    raw_paths: List[List[str]] = []
    starred: Set[str] = set()

    for line in lines:
        items = [x.strip() for x in line.split(",") if x.strip()]
        if len(items) < 2:
            continue
        raw_paths.append(items)
        for it in items:
            if it.endswith("*"):
                starred.add(_strip_star(it))

    for items in raw_paths:
        if len(items) >= 3:
            for mid_item in items[1:-1]:
                starred.add(_strip_star(mid_item))

    paths_canon = [[_strip_star(it) for it in items] for items in raw_paths]
    return paths_canon, starred


def build_edges(paths_canon: List[List[str]]) -> Set[Edge]:
    edges: Set[Edge] = set()
    for p in paths_canon:
        for a, b in zip(p, p[1:]):
            edges.add((a, b))
    return edges


# =========================
# Solver (backtracking)
# =========================
def solve_layout(rows: int, cols: int, edges: Set[Edge]) -> Optional[Dict[str, Pos]]:
    words: Set[str] = {w for a, b in edges for w in (a, b)}

    out_map: Dict[str, Set[str]] = {}
    in_map: Dict[str, Set[str]] = {}
    for a, b in edges:
        out_map.setdefault(a, set()).add(b)
        in_map.setdefault(b, set()).add(a)

    all_cells = [(r, c) for r in range(rows) for c in range(cols)]
    word_to_pos: Dict[str, Pos] = {}
    pos_to_word: Dict[Pos, str] = {}

    def in_bounds(p: Pos) -> bool:
        return 0 <= p[0] < rows and 0 <= p[1] < cols

    def empty(p: Pos) -> bool:
        return p not in pos_to_word

    def candidates(word: str) -> List[Pos]:
        if word in word_to_pos:
            return [word_to_pos[word]]

        cand = {p for p in all_cells if empty(p)}

        for u in in_map.get(word, set()):
            if u in word_to_pos:
                r, c = word_to_pos[u]
                opts = {(r, c + 1), (r + 1, c)}
                cand &= {p for p in opts if in_bounds(p) and empty(p)}

        for v in out_map.get(word, set()):
            if v in word_to_pos:
                r, c = word_to_pos[v]
                opts = {(r, c - 1), (r - 1, c)}
                cand &= {p for p in opts if in_bounds(p) and empty(p)}

        return sorted(cand, key=lambda p: (p[0], p[1]))

    def edge_ok(a: str, b: str) -> bool:
        if a in word_to_pos and b in word_to_pos:
            ar, ac = word_to_pos[a]
            br, bc = word_to_pos[b]
            return (br == ar and bc == ac + 1) or (br == ar + 1 and bc == ac)
        return True

    def pick_next_word() -> str:
        unassigned = [w for w in words if w not in word_to_pos]
        return min(unassigned, key=lambda w: len(candidates(w)))

    def backtrack() -> bool:
        if len(word_to_pos) == len(words):
            return True

        w = pick_next_word()
        cands = candidates(w)
        if not cands:
            return False

        for p in cands:
            word_to_pos[w] = p
            pos_to_word[p] = w
            if all(edge_ok(a, b) for a, b in edges) and backtrack():
                return True
            del word_to_pos[w]
            del pos_to_word[p]
        return False

    return word_to_pos if backtrack() else None


# =========================
# Arrow drawing
# =========================
def _draw_arrow_right(
    draw: ImageDraw.ImageDraw,
    x0: int, y: int, x_tip: int,
    shaft_w: int,
    head_len: int, head_half: int,
    color: str
) -> None:
    x_line_end = x_tip - head_len
    if x_line_end < x0:
        x_line_end = x0
    draw.line((x0, y, x_line_end, y), fill=color, width=shaft_w)
    head = [(x_tip, y), (x_line_end, y - head_half), (x_line_end, y + head_half)]
    draw.polygon(head, fill=color)


def _draw_arrow_down(
    draw: ImageDraw.ImageDraw,
    x: int, y0: int, y_tip: int,
    shaft_w: int,
    head_len: int, head_half: int,
    color: str
) -> None:
    y_line_end = y_tip - head_len
    if y_line_end < y0:
        y_line_end = y0
    draw.line((x, y0, x, y_line_end), fill=color, width=shaft_w)
    head = [(x, y_tip), (x - head_half, y_line_end), (x + head_half, y_line_end)]
    draw.polygon(head, fill=color)


# =========================
# Render (two modes)
# =========================
def render_image(
    settings: dict,
    placement: Dict[str, Pos],
    edges: Set[Edge],
    starred: Set[str],
    show_all_words: bool,
    out_suffix: str
) -> Path:
    out_s = settings["output"]
    grid_s = settings["grid"]
    cell_s = settings["cells"]
    col_s = settings["colors"]
    txt_s = settings["text"]
    arr_s = settings["arrows"]

    rows, cols = int(grid_s["rows"]), int(grid_s["cols"])

    # Scale everything for AA
    base = int(grid_s["cell_size"]) * AA_SCALE
    gap = int(grid_s["cell_gap"]) * AA_SCALE
    gap = int(gap * float(grid_s["gap_multiplier"]))
    margin = int(grid_s["outer_margin"]) * AA_SCALE

    cell_w = int(base * float(grid_s["cell_w_scale"]))
    cell_h = int(base * float(grid_s["cell_h_scale"]))

    grid_w = cols * cell_w + (cols - 1) * gap
    grid_h = rows * cell_h + (rows - 1) * gap

    img_w = margin * 2 + grid_w
    img_h = margin * 2 + grid_h

    img = Image.new("RGB", (img_w, img_h), col_s["background"])
    draw = ImageDraw.Draw(img)

    radius = int(min(cell_w, cell_h) * float(cell_s["corner_radius_ratio"]))
    border_w = int(cell_s["border_width"]) * AA_SCALE

    # Arrows (AA-scaled)
    shaft_w = (int(arr_s["line_width"]) + int(arr_s["tail_extra"])) * AA_SCALE
    head_len = int(arr_s["head_length"]) * AA_SCALE
    head_half = int(arr_s["head_half"]) * AA_SCALE
    end_overlap = int(arr_s["end_overlap"]) * AA_SCALE
    start_offset = int(arr_s["start_offset"]) * AA_SCALE

    pad = int(min(cell_w, cell_h) * float(txt_s["padding_ratio"]))
    max_font = int(cell_h * float(txt_s["font_scale"]))
    font_path = txt_s["font_path"]
    bold_prefer = bool(txt_s["bold"])

    gold_border = col_s["gold_border"]
    arrow_color = col_s["arrow"]

    # pos -> word
    pos_to_word: Dict[Pos, str] = {pos: w for w, pos in placement.items()}

    def cell_rect(r: int, c: int) -> Tuple[int, int, int, int]:
        x = margin + c * (cell_w + gap)
        y = margin + r * (cell_h + gap)
        return (x, y, x + cell_w, y + cell_h)

    # Cells + text (skip blanks entirely)
    for r in range(rows):
        for c in range(cols):
            if (r, c) not in pos_to_word:
                continue

            w = pos_to_word[(r, c)]
            is_normal = (w in starred)  # STAR => NORMAL cell

            fill = cell_s["normal_fill"] if is_normal else cell_s["given_fill"]
            border = gold_border if is_normal else _darken(cell_s["given_fill"])
            rect = cell_rect(r, c)

            draw.rounded_rectangle(rect, radius=radius, fill=fill, outline=border, width=border_w)

            # PUZZLE MODE: hide words in NORMAL cells
            if (not show_all_words) and is_normal:
                continue

            # Text color per cell type
            text_color = col_s["text_normal"] if is_normal else col_s["text_given"]

            # Draw word
            box_w = cell_w - 2 * pad
            box_h = cell_h - 2 * pad
            font = _fit_font(draw, w, font_path, max_font, box_w, box_h, bold_prefer)
            bbox = draw.textbbox((0, 0), w, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            x0, y0, x1, y1 = rect
            draw.text((x0 + (cell_w - tw) // 2, y0 + (cell_h - th) // 2), w, font=font, fill=text_color)

    # Arrows
    for a, b in edges:
        ar, ac = placement[a]
        br, bc = placement[b]

        ax0, ay0, ax1, ay1 = cell_rect(ar, ac)
        bx0, by0, bx1, by1 = cell_rect(br, bc)

        if br == ar and bc == ac + 1:
            # RIGHT
            y = (ay0 + ay1) // 2
            start_x = ax1 + start_offset
            tip_x = bx0 + end_overlap
            _draw_arrow_right(draw, start_x, y, tip_x, shaft_w, head_len, head_half, arrow_color)

        elif br == ar + 1 and bc == ac:
            # DOWN
            x = (ax0 + ax1) // 2
            start_y = ay1 + start_offset
            tip_y = by0 + end_overlap
            _draw_arrow_down(draw, x, start_y, tip_y, shaft_w, head_len, head_half, arrow_color)

    # Downsample AA
    final_img = img.resize((img_w // AA_SCALE, img_h // AA_SCALE), resample=Image.LANCZOS)

    out_dir = output_directory(out_s)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f'{out_s["basename"]}{out_suffix}.png'
    final_img.save(out_path, dpi=(int(out_s["dpi"]), int(out_s["dpi"])))
    return out_path


def generate(path_lines, settings):
    paths, hidden_words = parse_paths_with_stars(path_lines)
    edges = build_edges(paths)
    grid = settings["grid"]
    placement = solve_layout(grid["rows"], grid["cols"], edges)
    if placement is None:
        raise RuntimeError("No valid layout. Try increasing the grid's rows or columns.")

    puzzle_path = render_image(settings, placement, edges, hidden_words, False, "_puzzle")
    key_path = render_image(settings, placement, edges, hidden_words, True, "_key")
    print("Saved:", puzzle_path, key_path)
