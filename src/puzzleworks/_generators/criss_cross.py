import json
from dataclasses import dataclass
from typing import List, Tuple, Dict, Optional, Set
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_rng, output_directory

# =========================
# SETTINGS
# =========================
SETTINGS = {
    "output_type": "png",              # "PNG", "PDF", or "HTML"
    "output_basename": "crisscross",
    "dpi": 300,

    "title_text": "",
    "key_title_text": "",

    "cell_size": 60,
    "margin": 50,
    "border_width": 2,

    "font_path": None,
    "letter_font_size": 34,
    "title_font_scale": 1.2,
    "number_font_size": 14,

    "background_color": "#ffffff",  # "#RRGGBB" or "transparent" (PNG only)

    "max_attempts": 400,
    "placement_tries_per_word": 10000,

    "trim_empty_border": True,

    "clues_filename": None,  # optional override (just filename or full path)

    # Shape control
    "layout_bias": "square",   # "portrait" | "landscape" | "square" | "none"
    "portrait_ratio": 1.35,    # target height/width
    "landscape_ratio": 0.75,   # target height/width
    "bias_strength": 3.0,      # bigger = stronger effect

    # Output location control

    # Hide numbers in puzzle/key/txt
    "hide_numbers": False,     # True = no numbers anywhere; clues randomized + clue set included

    # Hidden word (also used as Final Word strip)
    "hidden_word": "",

    # Final word strip
    "final_word_box_size": None,
    "final_word_box_gap": 6,
    "final_word_space_width": 0.55,
    "final_word_border_width": None,
    "final_word_padding_top": 90,
    "final_word_padding_bottom": 30,
}

DIRS = [(0, 1), (1, 0)]

# =========================
# DATA STRUCTURES
# =========================
@dataclass(frozen=True)
class Entry:
    word: str
    clue: str


@dataclass
class Placement:
    entry: Entry
    coords: List[Tuple[int, int]]
    dr: int
    dc: int


# =========================
# UTILITIES
# =========================
def clean_word(w: str) -> str:
    return w.strip().replace(" ", "").upper()


def parse_background(bg):
    if isinstance(bg, str):
        if bg.lower() == "transparent":
            return (0, 0, 0, 0), "RGBA"
        if bg.startswith("#") and len(bg) == 7:
            r = int(bg[1:3], 16)
            g = int(bg[3:5], 16)
            b = int(bg[5:7], 16)
            return (r, g, b, 255), "RGBA"
    if isinstance(bg, tuple):
        if len(bg) == 3:
            return (bg[0], bg[1], bg[2], 255), "RGBA"
        if len(bg) == 4:
            return bg, "RGBA"
    return (255, 255, 255, 255), "RGBA"


def load_fonts(settings):
    title_size = int(settings["letter_font_size"] * settings["title_font_scale"])
    try:
        if settings["font_path"]:
            tf = ImageFont.truetype(settings["font_path"], title_size)
            lf = ImageFont.truetype(settings["font_path"], settings["letter_font_size"])
            nf = ImageFont.truetype(settings["font_path"], settings["number_font_size"])
            return tf, lf, nf
        for name in ("arial.ttf", "DejaVuSans.ttf"):
            try:
                tf = ImageFont.truetype(name, title_size)
                lf = ImageFont.truetype(name, settings["letter_font_size"])
                nf = ImageFont.truetype(name, settings["number_font_size"])
                return tf, lf, nf
            except Exception:
                pass
    except Exception:
        pass
    return ImageFont.load_default(), ImageFont.load_default(), ImageFont.load_default()


def get_output_dir(settings) -> Path:
    return output_directory(settings)


def resolve_output_path(settings, filename: str) -> Path:
    p = Path(filename)
    if p.is_absolute():
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
    out_dir = get_output_dir(settings)
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir / p


# =========================
# SPARSE GRID
# =========================
class SparseGrid:
    def __init__(self):
        self.cells: Dict[Tuple[int, int], str] = {}
        self.min_r = 0
        self.max_r = -1
        self.min_c = 0
        self.max_c = -1

    def _update_bounds(self, r, c):
        if self.max_r < self.min_r:
            self.min_r = self.max_r = r
            self.min_c = self.max_c = c
        else:
            self.min_r = min(self.min_r, r)
            self.max_r = max(self.max_r, r)
            self.min_c = min(self.min_c, c)
            self.max_c = max(self.max_c, c)

    def get(self, r, c) -> str:
        return self.cells.get((r, c), "")

    def set(self, r, c, ch: str):
        self.cells[(r, c)] = ch
        self._update_bounds(r, c)

    def is_empty(self):
        return len(self.cells) == 0

    def bounds(self):
        return self.min_r, self.max_r, self.min_c, self.max_c

    def bbox_after(self, coords: List[Tuple[int, int]]) -> Tuple[int, int, int, int]:
        if self.is_empty():
            rs = [r for r, _ in coords]
            cs = [c for _, c in coords]
            return min(rs), max(rs), min(cs), max(cs)
        min_r, max_r, min_c, max_c = self.bounds()
        rs = [r for r, _ in coords]
        cs = [c for _, c in coords]
        return min(min_r, min(rs)), max(max_r, max(rs)), min(min_c, min(cs)), max(max_c, max(cs))

    def bbox_area(self):
        if self.is_empty():
            return 0
        min_r, max_r, min_c, max_c = self.bounds()
        return (max_r - min_r + 1) * (max_c - min_c + 1)


# =========================
# FITTER
# =========================
def can_place_word(
    grid: SparseGrid, word: str, r0: int, c0: int, dr: int, dc: int
) -> Tuple[bool, int, List[Tuple[int, int]]]:
    crossings = 0
    coords = []
    for i, ch in enumerate(word):
        r = r0 + dr * i
        c = c0 + dc * i
        existing = grid.get(r, c)
        if existing and existing != ch:
            return (False, 0, [])
        if existing == ch:
            crossings += 1
        coords.append((r, c))

    perp = [(-1, 0), (1, 0)] if (dr, dc) == (0, 1) else [(0, -1), (0, 1)]
    for (r, c) in coords:
        overlapping = bool(grid.get(r, c))
        for pr, pc in perp:
            nr, nc = r + pr, c + pc
            if grid.get(nr, nc) and not overlapping:
                return (False, 0, [])

    if grid.get(r0 - dr, c0 - dc):
        return (False, 0, [])
    if grid.get(r0 + dr * len(word), c0 + dc * len(word)):
        return (False, 0, [])

    return (True, crossings, coords)


def target_ratio(settings) -> Optional[float]:
    mode = (settings.get("layout_bias") or "none").lower()
    if mode == "portrait":
        return float(settings.get("portrait_ratio", 1.35))
    if mode == "landscape":
        return float(settings.get("landscape_ratio", 0.75))
    if mode == "square":
        return 1.0
    return None


def score_candidate(grid: SparseGrid, coords: List[Tuple[int, int]], crossings: int, settings) -> float:
    old_area = grid.bbox_area()
    min_r, max_r, min_c, max_c = grid.bbox_after(coords)
    new_area = (max_r - min_r + 1) * (max_c - min_c + 1)
    area_growth = new_area - old_area

    w = (max_c - min_c + 1)
    h = (max_r - min_r + 1)
    ratio = (h / w) if w else 1.0

    tr = target_ratio(settings)
    bias = 0.0
    if tr is not None:
        bias_strength = float(settings.get("bias_strength", 3.0))
        bias = -bias_strength * abs(ratio - tr) * 100.0

    return crossings * 10000.0 - area_growth * 50.0 + bias


def place_word(
    grid: SparseGrid,
    entry: Entry,
    anchor_letters: Dict[str, List[Tuple[int, int]]],
    tries: int,
    settings,
) -> Optional[Placement]:
    word = entry.word

    if grid.is_empty():
        dr, dc = 0, 1
        coords = [(0, i) for i in range(len(word))]
        for (r, c), ch in zip(coords, word):
            grid.set(r, c, ch)
            anchor_letters.setdefault(ch, []).append((r, c))
        return Placement(entry=entry, coords=coords, dr=dr, dc=dc)

    best_score = None
    best_place = None

    for _ in range(tries):
        ch = current_rng().choice(word)
        if ch not in anchor_letters:
            continue

        cross_r, cross_c = current_rng().choice(anchor_letters[ch])
        positions = [i for i, cc in enumerate(word) if cc == ch]
        i = current_rng().choice(positions)

        dr, dc = current_rng().choice(DIRS)
        r0 = cross_r - dr * i
        c0 = cross_c - dc * i

        ok, crossings, coords = can_place_word(grid, word, r0, c0, dr, dc)
        if not ok:
            continue

        sc = score_candidate(grid, coords, crossings, settings)
        if best_score is None or sc > best_score:
            best_score = sc
            best_place = (coords, dr, dc)

    if best_place is None:
        return None

    coords, dr, dc = best_place
    for (r, c), ch in zip(coords, word):
        if not grid.get(r, c):
            grid.set(r, c, ch)
            anchor_letters.setdefault(ch, []).append((r, c))

    return Placement(entry=entry, coords=coords, dr=dr, dc=dc)


def generate_layout(entries: List[Entry], settings) -> Tuple[SparseGrid, List[Placement]]:
    entries_sorted = sorted(entries, key=lambda e: len(e.word), reverse=True)

    for _attempt in range(settings["max_attempts"]):
        grid = SparseGrid()
        anchor_letters: Dict[str, List[Tuple[int, int]]] = {}
        placements: List[Placement] = []

        head = entries_sorted[: max(1, len(entries_sorted) // 3)]
        tail = entries_sorted[max(1, len(entries_sorted) // 3):]
        current_rng().shuffle(head)
        current_rng().shuffle(tail)
        order = head + tail

        ok_all = True
        for e in order:
            p = place_word(grid, e, anchor_letters, settings["placement_tries_per_word"], settings)
            if p is None:
                ok_all = False
                break
            placements.append(p)

        if ok_all:
            return grid, placements

    raise RuntimeError("Could not fit all words. Try fewer words or increase max_attempts/placement_tries_per_word.")


# =========================
# MATRIX TRIM
# =========================
def trim_matrix(mat: List[List[str]]) -> Tuple[List[List[str]], int, int]:
    rows, cols = len(mat), len(mat[0])
    used: Set[Tuple[int, int]] = {(r, c) for r in range(rows) for c in range(cols) if mat[r][c]}
    if not used:
        return mat, 0, 0
    min_r = min(r for r, _ in used)
    max_r = max(r for r, _ in used)
    min_c = min(c for _, c in used)
    max_c = max(c for _, c in used)
    trimmed = [row[min_c:max_c + 1] for row in mat[min_r:max_r + 1]]
    return trimmed, min_r, min_c


# =========================
# HIDDEN WORD CIRCLE SELECTION
# =========================
def compute_hidden_circles_trim(
    grid: SparseGrid,
    placements: List[Placement],
    settings,
    r_off: int,
    c_off: int,
) -> Set[Tuple[int, int]]:
    hidden_raw = (settings.get("hidden_word") or "").strip()
    hidden = clean_word(hidden_raw)
    if not hidden or grid.is_empty() or not placements:
        return set()

    min_r0, max_r0, min_c0, max_c0 = grid.bounds()

    def abs_to_trim(rc):
        r, c = rc
        mr = (r - min_r0) - r_off
        mc = (c - min_c0) - c_off
        return mr, mc

    letter_to_candidates: Dict[str, List[Tuple[int, Tuple[int, int]]]] = {}
    for pi, p in enumerate(placements):
        for (abs_rc, ch) in zip(p.coords, p.entry.word):
            trc = abs_to_trim(abs_rc)
            letter_to_candidates.setdefault(ch, []).append((pi, trc))

    chosen: List[Tuple[int, int]] = []
    used_words: Set[int] = set()

    def dist(a, b) -> int:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    for ch in hidden:
        cands = letter_to_candidates.get(ch, [])
        cands = [(pi, rc) for (pi, rc) in cands if pi not in used_words]
        if not cands:
            continue

        current_rng().shuffle(cands)
        best = None
        best_score = None
        for pi, rc in cands:
            if not chosen:
                score = 10**9
            else:
                score = min(dist(rc, existing) for existing in chosen)
            if best_score is None or score > best_score:
                best_score = score
                best = (pi, rc)

        if best is None:
            continue

        pi, rc = best
        used_words.add(pi)
        chosen.append(rc)

    return set(chosen)


# =========================
# NUMBERING (CROSSWORD-STYLE SCAN ORDER)
# =========================
def compute_start_numbers_trim(
    placements: List[Placement],
    grid: SparseGrid,
    r_off: int,
    c_off: int,
) -> Dict[Tuple[int, int], int]:
    if grid.is_empty() or not placements:
        return {}

    min_r0, max_r0, min_c0, max_c0 = grid.bounds()

    def abs_to_trim(rc):
        r, c = rc
        mr = (r - min_r0) - r_off
        mc = (c - min_c0) - c_off
        return (mr, mc)

    starts_trim = sorted({abs_to_trim(p.coords[0]) for p in placements}, key=lambda rc: (rc[0], rc[1]))
    start_to_num: Dict[Tuple[int, int], int] = {}
    n = 1
    for rc in starts_trim:
        start_to_num[rc] = n
        n += 1
    return start_to_num


def group_across_down_by_trim_starts(
    placements: List[Placement],
    grid: SparseGrid,
    r_off: int,
    c_off: int,
    start_nums_trim: Dict[Tuple[int, int], int],
):
    if grid.is_empty():
        return [], []

    min_r0, max_r0, min_c0, max_c0 = grid.bounds()

    def abs_to_trim(rc):
        r, c = rc
        mr = (r - min_r0) - r_off
        mc = (c - min_c0) - c_off
        return (mr, mc)

    across = []
    down = []
    for p in placements:
        st = abs_to_trim(p.coords[0])
        num = start_nums_trim.get(st)
        if num is None:
            continue
        item = {"num": num, "clue": p.entry.clue}
        if (p.dr, p.dc) == (0, 1):
            across.append(item)
        else:
            down.append(item)

    across.sort(key=lambda x: x["num"])
    down.sort(key=lambda x: x["num"])
    return across, down


def write_clues_file(across, down, settings):
    default_name = f"{settings['output_basename']}_clues.txt"
    filename = settings.get("clues_filename") or default_name

    out_path = resolve_output_path(settings, filename)

    hide = bool(settings.get("hide_numbers", False))

    if hide:
        across_out = list(across)
        down_out = list(down)
        current_rng().shuffle(across_out)
        current_rng().shuffle(down_out)
        all_clues_set = sorted({it["clue"] for it in (across_out + down_out)})

        with open(out_path, "w", encoding="utf-8") as f:
            f.write("ACROSS\n")
            for it in across_out:
                f.write(f"{it['clue']}\n")

            f.write("\nDOWN\n")
            for it in down_out:
                f.write(f"{it['clue']}\n")

            f.write("\nCLUE SET\n")
            for clue in all_clues_set:
                f.write(f"{clue}\n")

        return str(out_path)

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("ACROSS\n")
        for it in across:
            f.write(f"{it['num']}. {it['clue']}\n")
        f.write("\nDOWN\n")
        for it in down:
            f.write(f"{it['num']}. {it['clue']}\n")

    return str(out_path)


# =========================
# RENDERING HELPERS (AA CIRCLES)
# =========================
def draw_aa_ellipse_outline(
    base_img: Image.Image,
    bbox: Tuple[float, float, float, float],
    outline=(0, 0, 0, 255),
    width: int = 2,
    aa_scale: int = 4,
):
    x0, y0, x1, y1 = bbox

    pad = max(2, width) + 2
    rx0 = int(max(0, x0 - pad))
    ry0 = int(max(0, y0 - pad))
    rx1 = int(min(base_img.width, x1 + pad))
    ry1 = int(min(base_img.height, y1 + pad))

    rw = max(1, rx1 - rx0)
    rh = max(1, ry1 - ry0)

    big = Image.new("RGBA", (rw * aa_scale, rh * aa_scale), (0, 0, 0, 0))
    bd = ImageDraw.Draw(big)

    bx0 = (x0 - rx0) * aa_scale
    by0 = (y0 - ry0) * aa_scale
    bx1 = (x1 - rx0) * aa_scale
    by1 = (y1 - ry0) * aa_scale

    bd.ellipse([bx0, by0, bx1, by1], outline=outline, width=max(1, int(width * aa_scale)))
    small = big.resize((rw, rh), resample=Image.Resampling.LANCZOS)

    tile = Image.new("RGBA", base_img.size, (0, 0, 0, 0))
    tile.paste(small, (rx0, ry0))
    base_img.alpha_composite(tile)


# =========================
# FINAL WORD STRIP RENDERING (HARD-CODED STYLING)
# =========================
def _final_word_tokens(settings) -> List[str]:
    raw = settings.get("hidden_word") or ""
    return [(" " if ch == " " else ch.upper()) for ch in raw]


def render_final_word_strip(settings, font: ImageFont.ImageFont, show_letters: bool) -> Image.Image:
    bg_rgba, mode = parse_background(settings["background_color"])

    tokens = _final_word_tokens(settings)
    if not tokens or all(t == " " for t in tokens):
        return Image.new(mode, (max(1, settings["cell_size"]), max(1, settings["cell_size"])), bg_rgba)

    box = int(settings["final_word_box_size"] or settings["cell_size"])
    gap = int(settings["final_word_box_gap"])
    space_w = int(box * float(settings["final_word_space_width"]))
    bw = int(settings["final_word_border_width"] or settings.get("border_width", 2))
    col = (0, 0, 0, 255)

    total_w = 0
    for t in tokens:
        total_w += (space_w if t == " " else box)
    for i in range(len(tokens) - 1):
        if tokens[i] != " " and tokens[i + 1] != " ":
            total_w += gap

    H = box
    W = max(1, total_w)

    img = Image.new(mode, (W, H), bg_rgba)
    d = ImageDraw.Draw(img)

    x = 0
    for i, t in enumerate(tokens):
        if t == " ":
            x += space_w
            continue

        d.rectangle([x, 0, x + box, box], outline=col, width=bw)

        if show_letters:
            cx = x + box / 2
            cy = box / 2
            try:
                d.text((cx, cy), t, fill=col, font=font, anchor="mm")
            except TypeError:
                bbox = d.textbbox((0, 0), t, font=font)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                d.text((x + (box - tw) / 2, (box - th) / 2), t, fill=col, font=font)

        x += box
        if i < len(tokens) - 1 and tokens[i + 1] != " ":
            x += gap

    return img


# =========================
# PREPARE GRID/NUMBER/CIRCLE DATA
# =========================
def prepare_puzzle_data(grid: SparseGrid, placements: List[Placement], settings):
    if grid.is_empty():
        mat = [[""]]
    else:
        min_r, max_r, min_c, max_c = grid.bounds()
        rows = max_r - min_r + 1
        cols = max_c - min_c + 1
        mat = [["" for _ in range(cols)] for _ in range(rows)]
        for (r, c), ch in grid.cells.items():
            mat[r - min_r][c - min_c] = ch

    r_off = c_off = 0
    if settings.get("trim_empty_border", True):
        mat, r_off, c_off = trim_matrix(mat)

    start_nums_trim = compute_start_numbers_trim(placements, grid, r_off, c_off)
    across, down = group_across_down_by_trim_starts(placements, grid, r_off, c_off, start_nums_trim)
    hidden_circles_trim = compute_hidden_circles_trim(grid, placements, settings, r_off, c_off)

    return mat, start_nums_trim, across, down, hidden_circles_trim


# =========================
# RENDERING (EDGE-SET, NO DOUBLES)
# =========================
def draw_images_and_clues(grid: SparseGrid, placements: List[Placement], settings):
    tf, lf, nf = load_fonts(settings)
    bg_rgba, mode = parse_background(settings["background_color"])

    mat, start_nums_trim, across, down, hidden_circles_trim = prepare_puzzle_data(grid, placements, settings)
    rows, cols = len(mat), len(mat[0])

    title = (settings.get("title_text") or "").strip()
    key_title = (settings.get("key_title_text") or "").strip()
    header_h = int(settings["cell_size"] * 1.2)

    final_enabled = bool((settings.get("hidden_word") or "").strip())

    final_strip_filled = render_final_word_strip(settings, lf, show_letters=True) if final_enabled else None
    final_strip_empty = render_final_word_strip(settings, lf, show_letters=False) if final_enabled else None

    def make_canvas(title_text: str, extra_bottom_px: int = 0):
        has_title = bool(title_text)
        top_space = header_h if has_title else 0
        W = settings["margin"] * 2 + cols * settings["cell_size"]
        H = settings["margin"] * 2 + rows * settings["cell_size"] + top_space + extra_bottom_px

        img = Image.new(mode, (W, H), bg_rgba)
        d = ImageDraw.Draw(img)

        top = settings["margin"]
        if has_title:
            d.text((settings["margin"], 10), title_text, fill=(0, 0, 0, 255), font=tf)
            top = settings["margin"] + int(settings["cell_size"] * 0.9)
        return img, d, top

    def grid_to_px(gx: int, gy: int, top: int) -> Tuple[int, int]:
        return (
            settings["margin"] + gx * settings["cell_size"],
            top + gy * settings["cell_size"],
        )

    def build_edge_set() -> Set[Tuple[Tuple[int, int], Tuple[int, int]]]:
        edges: Set[Tuple[Tuple[int, int], Tuple[int, int]]] = set()
        for r in range(rows):
            for c in range(cols):
                if mat[r][c] == "":
                    continue
                edges.add(((c, r), (c + 1, r)))
                edges.add(((c, r + 1), (c + 1, r + 1)))
                edges.add(((c, r), (c, r + 1)))
                edges.add(((c + 1, r), (c + 1, r + 1)))
        return edges

    def draw_edges(d: ImageDraw.ImageDraw, top: int):
        bw = int(settings["border_width"])
        col = (0, 0, 0, 255)
        for (a, b) in build_edge_set():
            (x0g, y0g), (x1g, y1g) = a, b
            x0, y0 = grid_to_px(x0g, y0g, top)
            x1, y1 = grid_to_px(x1g, y1g, top)
            d.line([(x0, y0), (x1, y1)], fill=col, width=bw)

    def draw_numbers_and_letters(d: ImageDraw.ImageDraw, top: int, show_letters: bool):
        cs = int(settings["cell_size"])
        for r in range(rows):
            for c in range(cols):
                ch = mat[r][c]
                if ch == "":
                    continue
                x0, y0 = grid_to_px(c, r, top)

                if not settings.get("hide_numbers", False):
                    if (r, c) in start_nums_trim:
                        d.text((x0 + 4, y0 + 2), str(start_nums_trim[(r, c)]),
                               fill=(0, 0, 0, 255), font=nf)

                if show_letters:
                    cx = x0 + cs / 2
                    cy = y0 + cs / 2
                    try:
                        d.text((cx, cy), ch, fill=(0, 0, 0, 255), font=lf, anchor="mm")
                    except TypeError:
                        bbox = d.textbbox((0, 0), ch, font=lf)
                        tw = bbox[2] - bbox[0]
                        th = bbox[3] - bbox[1]
                        d.text((x0 + (cs - tw) / 2, y0 + (cs - th) / 2), ch, fill=(0, 0, 0, 255), font=lf)

    def draw_hidden_circles(base_img: Image.Image, top: int):
        if not hidden_circles_trim:
            return

        cs = int(settings["cell_size"])
        inset = max(1, int(cs * 0.03))
        outline_w = max(2, int(cs * 0.06))

        for (r, c) in hidden_circles_trim:
            x0, y0 = grid_to_px(c, r, top)
            bbox = (x0 + inset, y0 + inset, x0 + cs - inset, y0 + cs - inset)
            draw_aa_ellipse_outline(
                base_img=base_img,
                bbox=bbox,
                outline=(0, 0, 0, 255),
                width=outline_w,
                aa_scale=4,
            )

    # ---- PUZZLE (no letters) ----
    puzzle_img, puzzle_draw, puzzle_top = make_canvas(title, extra_bottom_px=0)
    draw_edges(puzzle_draw, puzzle_top)
    draw_numbers_and_letters(puzzle_draw, puzzle_top, show_letters=False)
    draw_hidden_circles(puzzle_img, puzzle_top)

    # ---- KEY (with letters + final word filled below) ----
    extra_bottom = 0
    if final_enabled and final_strip_filled is not None:
        extra_bottom = settings["final_word_padding_top"] + final_strip_filled.height + settings["final_word_padding_bottom"]

    key_img, key_draw, key_top = make_canvas(key_title, extra_bottom_px=extra_bottom)
    draw_edges(key_draw, key_top)
    draw_numbers_and_letters(key_draw, key_top, show_letters=True)
    draw_hidden_circles(key_img, key_top)

    if final_enabled and final_strip_filled is not None:
        grid_bottom_y = key_top + rows * settings["cell_size"]
        y = grid_bottom_y + settings["final_word_padding_top"]
        x = (key_img.width - final_strip_filled.width) // 2
        key_img.alpha_composite(final_strip_filled.convert("RGBA"), (x, y))

    # ---- FINAL WORD ONLY (empty boxes, spaces preserved) ----
    final_img = None
    if final_enabled and final_strip_empty is not None:
        m = int(settings["margin"])
        W = final_strip_empty.width + 2 * m
        H = final_strip_empty.height + 2 * m
        final_img = Image.new(mode, (W, H), bg_rgba)
        final_img.alpha_composite(final_strip_empty.convert("RGBA"), (m, m))

    return puzzle_img, key_img, final_img, across, down, mat, start_nums_trim, hidden_circles_trim


# =========================
# HTML EXPORT
# =========================
def build_interactive_html(mat, start_nums_trim, hidden_circles_trim):
    rows = len(mat)
    cols = len(mat[0]) if rows else 0

    layout = []
    for r in range(rows):
        row_chars = []
        for c in range(cols):
            row_chars.append("#" if mat[r][c] else ".")
        layout.append("".join(row_chars))

    numbers_obj = {
        f"{r}-{c}": n
        for (r, c), n in sorted(start_nums_trim.items(), key=lambda item: (item[0][0], item[0][1]))
    }

    circled_list = [
        f"{r}-{c}" for (r, c) in sorted(hidden_circles_trim, key=lambda rc: (rc[0], rc[1]))
    ]

    layout_js = json.dumps(layout, ensure_ascii=False, indent=6)
    numbers_js = json.dumps(numbers_obj, ensure_ascii=False, indent=6)
    circled_js = json.dumps(circled_list, ensure_ascii=False, indent=6)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Interactive Crossword</title>
</head>
<body>
<!-- Crossword -->
<style>
  .crossword-wrap {{
    --line: #111;
    --cell-bg: #fff;
    --cell-size: 32px;
    --number-size: clamp(8px, calc(var(--cell-size) * 0.23), 12px);
    --letter-size: clamp(16px, calc(var(--cell-size) * 0.52), 28px);

    width: 100%;
    background: var(--bg);
    font-family: Arial, Helvetica, sans-serif;
    color: #111;
    min-height: 100dvh;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: flex-start;
    padding: 8px 0;
    overflow: hidden;
  }}

  .crossword-wrap,
  .crossword-wrap * {{
    box-sizing: border-box;
  }}

  .crossword-toolbar {{
    width: 100%;
    display: flex;
    justify-content: flex-end;
    align-items: center;
    padding: 0 8px 8px;
    flex: 0 0 auto;
  }}

  .crossword-toolbar button {{
    border: 1px solid #111;
    background: #fff;
    color: #111;
    padding: 5px 10px;
    font-size: 12px;
    line-height: 1.2;
    cursor: pointer;
  }}

  .crossword-toolbar button:hover,
  .crossword-toolbar button:focus-visible {{
    background: #f8f8f8;
  }}

  .crossword-board {{
    display: grid;
    grid-template-columns: repeat({cols}, var(--cell-size));
    grid-template-rows: repeat({rows}, var(--cell-size));
    gap: 0;
    width: calc({cols} * var(--cell-size));
    overflow: hidden;
    padding: 0;
    flex: 0 0 auto;
  }}

  .cw-cell,
  .cw-block {{
    width: var(--cell-size);
    height: var(--cell-size);
    position: relative;
  }}

  .cw-block {{
    background: transparent;
  }}

  .cw-cell {{
    border: 1px solid var(--line);
    background: var(--cell-bg);
  }}

  .cw-cell input {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    border: 0;
    outline: 0;
    background: transparent;
    text-align: center;
    text-transform: uppercase;
    font-size: var(--letter-size);
    font-weight: 600;
    color: #111;
    padding: 0;
    border-radius: 0;
  }}

  .cw-cell input:focus {{
    background: #f2f7ff;
  }}

  .cw-number {{
    position: absolute;
    top: 2px;
    left: 3px;
    font-size: var(--number-size);
    line-height: 1;
    z-index: 2;
    pointer-events: none;
  }}

  .cw-circle {{
    position: absolute;
    inset: 8%;
    border: 1px solid #333;
    border-radius: 50%;
    pointer-events: none;
    z-index: 1;
  }}

  @media (max-width: 700px) {{
    .crossword-wrap {{
      padding-top: 6px;
      padding-bottom: 6px;
    }}

    .crossword-toolbar {{
      padding: 0 6px 6px;
    }}

    .crossword-toolbar button {{
      font-size: 11px;
      padding: 4px 8px;
    }}
  }}
</style>

<div class="crossword-wrap">
  <div class="crossword-toolbar">
    <button type="button" id="cw-clear">Clear</button>
  </div>

  <div id="crossword-board" class="crossword-board" aria-label="Interactive crossword puzzle"></div>
</div>

<script>
  (() => {{
    const layout = {layout_js};

    const numbers = {numbers_js};

    const circled = new Set({circled_js});

    const board = document.getElementById('crossword-board');
    const wrap = document.querySelector('.crossword-wrap');
    const inputs = [];
    const inputMap = new Map();
    const totalRows = layout.length;
    const totalCols = layout[0] ? layout[0].length : 0;

    function keyFor(row, col) {{
      return `${{row}}-${{col}}`;
    }}

    function focusCell(row, col) {{
      const el = inputMap.get(keyFor(row, col));
      if (el) {{
        el.focus();
        el.select();
      }}
    }}

    function updateCellSize() {{
      const toolbar = document.querySelector('.crossword-toolbar');

      const wrapStyle = getComputedStyle(wrap);
      const widthPadding = parseFloat(wrapStyle.paddingLeft) + parseFloat(wrapStyle.paddingRight);
      const heightPadding = parseFloat(wrapStyle.paddingTop) + parseFloat(wrapStyle.paddingBottom);

      const toolbarHeight = toolbar ? toolbar.offsetHeight : 0;
      const availableWidth = Math.max(120, wrap.clientWidth - widthPadding);
      const usedHeight = toolbarHeight + heightPadding + 8;
      const availableHeight = Math.max(120, window.innerHeight - usedHeight);

      const cellSize = Math.floor(Math.min(availableWidth / totalCols, availableHeight / totalRows));
      wrap.style.setProperty('--cell-size', `${{Math.max(12, cellSize)}}px`);
    }}

    updateCellSize();
    window.addEventListener('resize', updateCellSize);

    layout.forEach((rowString, row) => {{
      [...rowString].forEach((cell, col) => {{
        if (cell === '#') {{
          const wrapper = document.createElement('div');
          wrapper.className = 'cw-cell';
          wrapper.dataset.row = row;
          wrapper.dataset.col = col;

          const number = numbers[keyFor(row, col)];
          if (number) {{
            const numberEl = document.createElement('span');
            numberEl.className = 'cw-number';
            numberEl.textContent = number;
            wrapper.appendChild(numberEl);
          }}

          if (circled.has(keyFor(row, col))) {{
            const circle = document.createElement('span');
            circle.className = 'cw-circle';
            wrapper.appendChild(circle);
          }}

          const input = document.createElement('input');
          input.type = 'text';
          input.inputMode = 'text';
          input.maxLength = 1;
          input.autocomplete = 'off';
          input.spellcheck = false;
          input.setAttribute('aria-label', `Row ${{row + 1}}, Column ${{col + 1}}`);
          input.dataset.row = row;
          input.dataset.col = col;

          input.addEventListener('input', (e) => {{
            const cleaned = e.target.value.toUpperCase().replace(/[^A-Z]/g, '');
            e.target.value = cleaned.slice(0, 1);
            if (e.target.value) {{
              focusCell(row, col + 1);
            }}
          }});

          input.addEventListener('keydown', (e) => {{
            const currentRow = Number(e.target.dataset.row);
            const currentCol = Number(e.target.dataset.col);

            if (e.key === 'ArrowLeft') {{
              e.preventDefault();
              focusCell(currentRow, currentCol - 1);
            }} else if (e.key === 'ArrowRight') {{
              e.preventDefault();
              focusCell(currentRow, currentCol + 1);
            }} else if (e.key === 'ArrowUp') {{
              e.preventDefault();
              focusCell(currentRow - 1, currentCol);
            }} else if (e.key === 'ArrowDown') {{
              e.preventDefault();
              focusCell(currentRow + 1, currentCol);
            }} else if (e.key === 'Backspace' && !e.target.value) {{
              e.preventDefault();
              const previous = inputMap.get(keyFor(currentRow, currentCol - 1));
              if (previous) {{
                previous.value = '';
                previous.focus();
              }}
            }} else if (e.key === ' ' || e.key === 'Spacebar') {{
              e.preventDefault();
            }}
          }});

          wrapper.appendChild(input);
          board.appendChild(wrapper);
          inputs.push(input);
          inputMap.set(keyFor(row, col), input);
        }} else {{
          const block = document.createElement('div');
          block.className = 'cw-block';
          block.setAttribute('aria-hidden', 'true');
          board.appendChild(block);
        }}
      }});
    }});

    document.getElementById('cw-clear').addEventListener('click', () => {{
      inputs.forEach((input) => input.value = '');
      if (inputs[0]) {{
        inputs[0].focus();
      }}
    }});

    if (inputs[0]) {{
      inputs[0].focus();
    }}
  }})();
</script>
<!-- /Crossword -->
</body>
</html>
"""


def save_html_output(mat, start_nums_trim, hidden_circles_trim, solved_img: Image.Image, settings):
    dpi = int(settings["dpi"])
    base = settings["output_basename"]

    html_path = resolve_output_path(settings, f"{base}.html")
    solved_path = resolve_output_path(settings, f"{base}_solved.png")

    html_text = build_interactive_html(mat, start_nums_trim, hidden_circles_trim)
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_text)

    solved_img.save(solved_path.as_posix(), dpi=(dpi, dpi))


# =========================
# SAVE OUTPUTS
# =========================
def save_outputs(
    puzzle_img: Image.Image,
    key_img: Image.Image,
    final_img: Optional[Image.Image],
    settings,
    mat=None,
    start_nums_trim=None,
    hidden_circles_trim=None,
):
    dpi = int(settings["dpi"])
    base = settings["output_basename"]
    out_type = settings["output_type"].strip().upper()

    if out_type == "PNG":
        puzzle_path = resolve_output_path(settings, f"{base}.png")
        key_path = resolve_output_path(settings, f"{base}_key.png")
        puzzle_img.save(puzzle_path.as_posix(), dpi=(dpi, dpi))
        key_img.save(key_path.as_posix(), dpi=(dpi, dpi))

        if final_img is not None:
            final_path = resolve_output_path(settings, f"{base}_finalword.png")
            final_img.save(final_path.as_posix(), dpi=(dpi, dpi))
        return

    if out_type == "PDF":
        pdf_path = resolve_output_path(settings, f"{base}.pdf")
        pages = [puzzle_img.convert("RGB"), key_img.convert("RGB")]
        if final_img is not None:
            pages.append(final_img.convert("RGB"))
        pages[0].save(pdf_path.as_posix(), save_all=True, append_images=pages[1:], resolution=dpi)
        return

    if out_type == "HTML":
        if mat is None or start_nums_trim is None or hidden_circles_trim is None:
            raise ValueError("HTML output requires mat, start_nums_trim, and hidden_circles_trim.")
        save_html_output(mat, start_nums_trim, hidden_circles_trim, key_img, settings)
        return

    raise ValueError('output_type must be "PNG", "PDF", or "HTML"')


def create_crisscross(word_clue_pairs: List[Tuple[str, str]], settings=SETTINGS):
    entries = [Entry(clean_word(w), clue.strip()) for (w, clue) in word_clue_pairs if clean_word(w)]
    if not entries:
        raise ValueError("No valid words provided.")

    seen = set()
    uniq: List[Entry] = []
    for e in entries:
        if e.word in seen:
            continue
        seen.add(e.word)
        uniq.append(e)

    grid, placements = generate_layout(uniq, settings)

    puzzle_img, key_img, final_img, across, down, mat, start_nums_trim, hidden_circles_trim = draw_images_and_clues(
        grid, placements, settings
    )
    write_clues_file(across, down, settings)
    save_outputs(
        puzzle_img,
        key_img,
        final_img,
        settings,
        mat=mat,
        start_nums_trim=start_nums_trim,
        hidden_circles_trim=hidden_circles_trim,
    )

    print("-=completed=-")
