import math
from dataclasses import dataclass
from typing import List, Tuple, Optional, Set
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .._runtime import output_directory


# =========================
# MAIN SETTINGS (simplified)
# =========================
SETTINGS = {
    # Output
    "output_type": "PNG",                 # "PNG" or "PDF"
    "output_basename": "cross_shape",
    "dpi": 300,

    # Page
    "canvas_size_px": 2000,
    "margin_px": 90,
    "background_color": "#ffffff",
    "title_text": "",
    "key_title_text": "",

    # Mode
    "shape": "circle",                    # "circle" | "square" | "mask"

    # Font (optional)
    "font_path": None,

    # Numbers / shading
    "hide_numbers": False,
    "number_fill": "#e6e6e6",

    # Circle knobs (only affect circle)
    "circle_inner_ratio": 0.90,
    "circle_start_angle_deg": -90,
    "circle_letter_radius_factor": 0.60,

    # Square knobs
    "square_gap_px": 0,
    "square_pad_px": 20,

    # Mask knobs (mask-only)
    "mask_path": None,                    # REQUIRED if shape="mask"
    "mask_invert": False,
    "mask_threshold": None,               # None = auto (Otsu), else 0-255

    # Final word (only used if descrambled_word is non-empty)
    "descrambled_word": "",
    "center_instruction_text": "(solve by descrambling the letters in the greyed boxes)",
    "center_space_width_factor": 0.5,
    "center_instruction_font_scale": 2,

    # Final strip sizing (only used if descrambled_word is non-empty)
    "final_strip_height_ratio": .8,
    "final_strip_padding_px": 80,

    # ✅ NEW: Final strip instruction font sizing (separate from center)
    "final_strip_instruction_font_scale": 1.1,  # default ~2x-ish, adjust freely
}


# =========================
# DATA STRUCTURES
# =========================
@dataclass(frozen=True)
class Entry:
    word: str
    clue: str


# =========================
# UTILITIES
# =========================
def clean_word(w: str) -> str:
    return w.strip().replace(" ", "").upper()


def hex_to_rgba(hex_color: str) -> Tuple[int, int, int, int]:
    s = (hex_color or "").strip()
    if s.startswith("#") and len(s) == 7:
        r = int(s[1:3], 16)
        g = int(s[3:5], 16)
        b = int(s[5:7], 16)
        return (r, g, b, 255)
    return (0, 0, 0, 255)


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


def load_font(font_path: Optional[str], size: int) -> ImageFont.FreeTypeFont:
    size = max(8, int(size))
    try:
        if font_path:
            return ImageFont.truetype(font_path, size)
        for name in ("arial.ttf", "DejaVuSans.ttf"):
            try:
                return ImageFont.truetype(name, size)
            except Exception:
                pass
    except Exception:
        pass
    return ImageFont.load_default()


def draw_text_centered_exact(d: ImageDraw.ImageDraw, x: float, y: float, text: str, font, fill):
    bb = d.textbbox((0, 0), text, font=font)
    cx = (bb[0] + bb[2]) / 2.0
    cy = (bb[1] + bb[3]) / 2.0
    d.text((x - cx, y - cy), text, fill=fill, font=font)


def validate_circle_chain(entries: List[Entry]):
    if len(entries) < 2:
        raise ValueError("Need at least 2 words for a chain.")
    for i in range(len(entries) - 1):
        a = entries[i].word
        b = entries[i + 1].word
        if a[-1] != b[0]:
            raise ValueError(f"Chain break between {a} -> {b} (needs {a[-1]} == {b[0]}).")
    if entries[-1].word[-1] != entries[0].word[0]:
        raise ValueError(
            f"Circle-back break: {entries[-1].word} -> {entries[0].word[0]} "
            f"(needs {entries[-1].word[-1]} == {entries[0].word[0]})."
        )


def build_ring_letters(entries: List[Entry]) -> Tuple[List[str], List[int]]:
    ring: List[str] = []
    starts: List[int] = []

    idx = 0
    starts.append(0)

    ring.extend(list(entries[0].word))
    idx += len(entries[0].word)

    for e in entries[1:]:
        starts.append(idx - 1)
        ring.extend(list(e.word[1:]))
        idx += (len(e.word) - 1)

    ring.pop()
    return ring, starts


def write_clues_file(entries: List[Entry], settings):
    out_path = resolve_output_path(settings, f"{settings['output_basename']}_clues.txt")
    hide = bool(settings.get("hide_numbers", False))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("WORD CHAIN CLUES\n\n")
        for i, e in enumerate(entries, start=1):
            f.write(f"{e.clue}\n" if hide else f"{i}. {e.clue}\n")
        f.write("\n(Each answer begins with the last letter of the previous answer.)\n")
    return str(out_path)


# =========================
# FONT SIZING
# =========================
def fonts_for_squaremask_cell(font_path: Optional[str], cell_px: float):
    letter_sz = max(10, int(cell_px * 0.46))
    number_sz = max(9, int(cell_px * 0.26))
    return load_font(font_path, letter_sz), load_font(font_path, number_sz)


def fonts_for_circle_thickness(font_path: Optional[str], thickness_px: float):
    letter_sz = max(10, int(thickness_px * 0.48))
    number_sz = max(9, int(thickness_px * 0.26))
    return load_font(font_path, letter_sz), load_font(font_path, number_sz)


def border_for_cell(cell_px: float) -> int:
    return max(2, int(cell_px * 0.06))


# =========================
# MASK HELPERS
# =========================
def otsu_threshold(gray: Image.Image) -> int:
    hist = gray.histogram()
    total = sum(hist)
    if total <= 0:
        return 128

    sum_all = 0.0
    for i, c in enumerate(hist):
        sum_all += i * c

    sumB = 0.0
    wB = 0.0
    varMax = -1.0
    thr = 128

    for t in range(256):
        wB += hist[t]
        if wB == 0:
            continue
        wF = total - wB
        if wF == 0:
            break

        sumB += t * hist[t]
        mB = sumB / wB
        mF = (sum_all - sumB) / wF

        varBetween = wB * wF * (mB - mF) ** 2
        if varBetween > varMax:
            varMax = varBetween
            thr = t

    return int(thr)


def load_mask_binary_fitted(settings, baseS: int, top_space: int) -> Image.Image:
    mask_path = settings.get("mask_path")
    if not mask_path:
        raise ValueError('SETTINGS["mask_path"] is required when shape="mask"')
    p = Path(mask_path)
    if not p.exists():
        raise ValueError(f"Mask file not found: {mask_path}")

    src = Image.open(p).convert("RGBA")
    srcW, srcH = src.size

    margin = int(settings.get("margin_px", 90))
    extra = max(8, int(margin * 0.12))

    x0 = margin + extra
    y0 = margin + extra + top_space
    x1 = baseS - margin - extra
    y1 = baseS - margin - extra
    boxW = max(1, x1 - x0)
    boxH = max(1, y1 - y0)

    scale = min(boxW / srcW, boxH / srcH)
    newW = max(1, int(round(srcW * scale)))
    newH = max(1, int(round(srcH * scale)))
    resized = src.resize((newW, newH), resample=Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (baseS, baseS), (0, 0, 0, 0))
    px = x0 + (boxW - newW) // 2
    py = y0 + (boxH - newH) // 2
    canvas.alpha_composite(resized, (px, py))

    r, g, b, a = canvas.split()
    lum = Image.merge("RGB", (r, g, b)).convert("L")

    white = Image.new("L", (baseS, baseS), 255)
    lum_over_white = Image.composite(lum, white, a)

    t = settings.get("mask_threshold", None)
    if t is None:
        t = otsu_threshold(lum_over_white)
    t = int(t)

    bin_mask = lum_over_white.point(lambda p: 255 if p <= t else 0)  # dark=shape
    if bool(settings.get("mask_invert", False)):
        bin_mask = Image.eval(bin_mask, lambda p: 255 - p)

    return bin_mask


def _erode3x3(bin_img: Image.Image) -> Image.Image:
    W, H = bin_img.size
    src = bin_img.load()
    out = Image.new("L", (W, H), 0)
    dst = out.load()

    for y in range(1, H - 1):
        for x in range(1, W - 1):
            ok = True
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if src[x + dx, y + dy] < 128:
                        ok = False
                        break
                if not ok:
                    break
            dst[x, y] = 255 if ok else 0
    return out


def _edge_map(bin_img: Image.Image) -> Image.Image:
    er = _erode3x3(bin_img)
    W, H = bin_img.size
    a = bin_img.load()
    b = er.load()
    out = Image.new("L", (W, H), 0)
    o = out.load()
    for y in range(H):
        for x in range(W):
            o[x, y] = 255 if (a[x, y] >= 128 and b[x, y] < 128) else 0
    return out


def trace_edge_moore(edge_img: Image.Image) -> List[Tuple[int, int]]:
    W, H = edge_img.size
    px = edge_img.load()

    start = None
    for y in range(H):
        for x in range(W):
            if px[x, y] >= 128:
                start = (x, y)
                break
        if start:
            break
    if start is None:
        raise ValueError("No edge detected from mask (try invert/threshold).")

    dirs = [(-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)]

    def dir_index(from_pt, to_pt):
        dx = to_pt[0] - from_pt[0]
        dy = to_pt[1] - from_pt[1]
        for i, (vx, vy) in enumerate(dirs):
            if vx == dx and vy == dy:
                return i
        return 0

    contour = [start]
    current = start
    back = (start[0] - 1, start[1])

    max_steps = W * H * 2
    steps = 0

    while steps < max_steps:
        steps += 1
        bi = dir_index(current, back)

        found_next = None
        found_back = None

        for k in range(8):
            i = (bi + 1 + k) % 8
            nx = current[0] + dirs[i][0]
            ny = current[1] + dirs[i][1]
            if 0 <= nx < W and 0 <= ny < H and px[nx, ny] >= 128:
                found_next = (nx, ny)
                prev_i = (i - 1) % 8
                found_back = (current[0] + dirs[prev_i][0], current[1] + dirs[prev_i][1])
                break

        if found_next is None:
            break

        current = found_next
        back = found_back

        if current == start:
            break

        contour.append(current)

    if len(contour) < 60:
        raise ValueError("Edge contour too small. Use a higher-res mask or larger canvas_size_px.")

    return contour


def resample_closed_polyline(points: List[Tuple[int, int]], n: int) -> List[Tuple[float, float]]:
    if n <= 1:
        x, y = points[0]
        return [(float(x), float(y))]

    pts = [(float(x), float(y)) for (x, y) in points]
    if pts[0] != pts[-1]:
        pts.append(pts[0])

    cum = [0.0]
    total = 0.0
    for i in range(1, len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        seg = math.hypot(x1 - x0, y1 - y0)
        total += seg
        cum.append(total)

    if total <= 1e-6:
        raise ValueError("Contour perimeter is near zero.")

    out = []
    for k in range(n):
        target = (k * total) / n
        j = 1
        while j < len(cum) and cum[j] < target:
            j += 1
        j = min(j, len(cum) - 1)

        t0 = cum[j - 1]
        t1 = cum[j]
        if t1 - t0 <= 1e-9:
            out.append(pts[j])
            continue

        a = (target - t0) / (t1 - t0)
        x0, y0 = pts[j - 1]
        x1, y1 = pts[j]
        out.append((x0 + a * (x1 - x0), y0 + a * (y1 - y0)))

    return out


def rects_overlap(a, b) -> bool:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return not (ax1 <= bx0 or bx1 <= ax0 or ay1 <= by0 or by1 <= ay0)


def max_cell_size_no_overlap(points: List[Tuple[float, float]], gap_px: float) -> float:
    n = len(points)
    if n < 2:
        return 40.0

    min_adj = float("inf")
    for i in range(n):
        x0, y0 = points[i]
        x1, y1 = points[(i + 1) % n]
        min_adj = min(min_adj, math.hypot(x1 - x0, y1 - y0))
    if not math.isfinite(min_adj):
        min_adj = 80.0

    hi = max(4.0, min_adj - gap_px)
    lo = 2.0

    def ok(size: float) -> bool:
        half = size / 2.0
        pad = gap_px / 2.0
        rects = [(x - half - pad, y - half - pad, x + half + pad, y + half + pad) for (x, y) in points]
        for i in range(n):
            ri = rects[i]
            for j in range(i + 1, n):
                if rects_overlap(ri, rects[j]):
                    return False
        return True

    for _ in range(45):
        mid = (lo + hi) / 2.0
        if ok(mid):
            lo = mid
        else:
            hi = mid

    return max(4.0, lo)


# =========================
# CENTER BOXES (auto-fit; optional scaling hooks)
# =========================
def draw_center_boxes_row(
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    inner_limit_px: int,
    descrambled_word: str,
    font_path: Optional[str],
    aa: int,
    instruction_text: str,
    space_width_factor: float,
    instruction_font_scale: float,
    show_letters: bool,
    letters: Optional[List[str]],
    # optional scaling
    box_scale: float = 1.0,
    letter_scale: float = 1.0,
    instruction_scale: float = 1.0,
):
    raw = (descrambled_word or "").rstrip("\n")
    if not raw.strip():
        return

    pattern = [ch.upper() if ch != " " else " " for ch in raw]
    slots = len(pattern)
    if slots <= 0:
        return

    ink = (0, 0, 0, 255)

    max_row_w = int(inner_limit_px * 2 * 0.94)
    max_row_h = int(inner_limit_px * 2 * 0.88)
    max_row_w = max(160 * aa, max_row_w)
    max_row_h = max(120 * aa, max_row_h)

    box_scale = max(0.40, min(3.50, float(box_scale)))
    letter_scale = max(0.40, min(3.50, float(letter_scale)))
    instruction_scale = max(0.40, min(3.50, float(instruction_scale)))

    bs = max(22 * aa, int(max_row_w / max(6, min(slots, 14)) * 0.92))
    bs = int(bs * box_scale)

    gap = max(6 * aa, int(bs * 0.22))
    border = max(2 * aa, int(bs * 0.06))

    instruction_font_scale = float(instruction_font_scale or 1.0)
    instruction_font_scale = max(0.6, min(2.5, instruction_font_scale))
    instruction_font_scale *= instruction_scale

    space_width_factor = float(space_width_factor or 0.5)
    space_width_factor = max(0.0, min(2.0, space_width_factor))

    def compute_total_width(box_size: int, gap_size: int) -> int:
        widths = [(box_size if ch != " " else int(box_size * space_width_factor)) for ch in pattern]
        return int(sum(widths) + gap_size * (slots - 1))

    for _ in range(90):
        total_w = compute_total_width(bs, gap)

        lf = load_font(font_path, max(10, int(bs * 0.62 * letter_scale)))
        inf = load_font(font_path, max(10, int(bs * 0.30 * instruction_font_scale))) if instruction_text else None

        instr_h = 0
        instr_gap = int(bs * 0.26) if instruction_text else 0
        if instruction_text and inf:
            bb = d.textbbox((0, 0), instruction_text, font=inf)
            instr_h = (bb[3] - bb[1])

        total_h = bs + (instr_gap + instr_h if instruction_text else 0)

        if total_w <= max_row_w and total_h <= max_row_h:
            break

        bs = int(bs * 0.95)
        if bs < 14 * aa:
            bs = 14 * aa
            gap = max(4 * aa, int(bs * 0.22))
            border = max(2 * aa, int(bs * 0.06))
            break

        gap = max(4 * aa, int(bs * 0.22))
        border = max(2 * aa, int(bs * 0.06))

    total_w = compute_total_width(bs, gap)
    lf = load_font(font_path, max(10, int(bs * 0.62 * letter_scale)))
    inf = load_font(font_path, max(10, int(bs * 0.30 * instruction_font_scale))) if instruction_text else None

    widths = [(bs if ch != " " else int(bs * space_width_factor)) for ch in pattern]

    x = cx - total_w / 2
    y0 = cy - (bs / 2)

    for i, ch in enumerate(pattern):
        w = widths[i]
        if ch != " ":
            d.rectangle([x, y0, x + bs, y0 + bs], outline=ink, width=border)
            if show_letters and letters and i < len(letters) and letters[i] != " ":
                draw_text_centered_exact(d, x + bs / 2, y0 + bs / 2, letters[i], lf, ink)
        x += w + (gap if i < slots - 1 else 0)

    if instruction_text and inf:
        y_text = y0 + bs + int(bs * 0.26)
        try:
            d.text((cx, y_text), instruction_text, fill=ink, font=inf, anchor="ma")
        except TypeError:
            bb = d.textbbox((0, 0), instruction_text, font=inf)
            tw = bb[2] - bb[0]
            d.text((cx - tw / 2, y_text), instruction_text, fill=ink, font=inf)


# =========================
# DRAW
# =========================
def draw_puzzle(entries: List[Entry], settings):
    validate_circle_chain(entries)
    ring_letters, word_starts = build_ring_letters(entries)
    n = len(ring_letters)

    aa = 4
    baseS = int(settings.get("canvas_size_px", 2000))
    S = baseS * aa

    margin = int(settings.get("margin_px", 90)) * aa
    bg = hex_to_rgba(settings.get("background_color", "#ffffff"))
    ink = (0, 0, 0, 255)
    fill_rgba = hex_to_rgba(settings.get("number_fill", "#e6e6e6"))
    hide_numbers = bool(settings.get("hide_numbers", False))

    shape = (settings.get("shape") or "circle").strip().lower()
    if shape not in ("circle", "square", "mask"):
        raise ValueError('SETTINGS["shape"] must be "circle", "square", or "mask"')

    title = (settings.get("title_text") or "").strip()
    key_title = (settings.get("key_title_text") or "").strip()

    descrambled = settings.get("descrambled_word", "")
    has_descramble = bool((descrambled or "").strip())
    instr = (settings.get("center_instruction_text") or "").strip()
    instr_scale = float(settings.get("center_instruction_font_scale", 1.15))
    space_factor = float(settings.get("center_space_width_factor", 0.5))

    center_boxes_enabled = has_descramble
    final_strip_enabled = has_descramble

    def make_canvas(title_text: str):
        img = Image.new("RGBA", (S, S), bg)
        d = ImageDraw.Draw(img)
        top_space = 0
        if title_text:
            title_px = max(20 * aa, int(baseS * 0.03) * aa)
            tf = load_font(settings.get("font_path"), title_px)
            d.text((margin, 10 * aa), title_text, fill=ink, font=tf)
            top_space = int(title_px * 1.2)
        return img, d, top_space

    # ---- CIRCLE ----
    def draw_circle(d: ImageDraw.ImageDraw, top_space: int, is_key: bool) -> int:
        cx = S / 2
        cy = margin + top_space + (S - margin * 2 - top_space) / 2

        available_h = S - (margin * 2) - top_space
        available_w = S - (margin * 2)
        diameter = min(available_h, available_w)
        if diameter <= 0:
            raise ValueError("Canvas/margins/title leave no room for the puzzle.")

        outer_R = int(diameter / 2)
        inner_ratio = float(settings.get("circle_inner_ratio", 0.90))
        inner_ratio = max(0.25, min(0.95, inner_ratio))
        inner_R = int(outer_R * inner_ratio)
        inner_R = max(20 * aa, min(inner_R, outer_R - 10 * aa))

        thickness = float(outer_R - inner_R)
        outline_w = max(2 * aa, int(thickness * 0.06))
        seg_w = max(2 * aa, int(thickness * 0.05))

        lf, nf = fonts_for_circle_thickness(settings.get("font_path"), thickness)

        start_angle_deg = float(settings.get("circle_start_angle_deg", -90))
        step_deg = 360.0 / n

        if not hide_numbers:
            for start_idx in word_starts:
                a0 = start_angle_deg + start_idx * step_deg
                a1 = start_angle_deg + (start_idx + 1) * step_deg
                outer_bbox = [cx - outer_R, cy - outer_R, cx + outer_R, cy + outer_R]
                inner_bbox = [cx - inner_R, cy - inner_R, cx + inner_R, cy + inner_R]
                d.pieslice(outer_bbox, start=a0, end=a1, fill=fill_rgba, outline=None)
                d.pieslice(inner_bbox, start=a0, end=a1, fill=bg, outline=None)

        d.ellipse([cx - outer_R, cy - outer_R, cx + outer_R, cy + outer_R], outline=ink, width=outline_w)
        d.ellipse([cx - inner_R, cy - inner_R, cx + inner_R, cy + inner_R], outline=ink, width=outline_w)

        for k in range(n):
            ang_deg = start_angle_deg + k * step_deg
            ang = math.radians(ang_deg)
            x0 = cx + inner_R * math.cos(ang)
            y0 = cy + inner_R * math.sin(ang)
            x1 = cx + outer_R * math.cos(ang)
            y1 = cy + outer_R * math.sin(ang)
            d.line([(x0, y0), (x1, y1)], fill=ink, width=seg_w)

        start_set = set(word_starts)
        starts_index_to_num = {start_idx: i + 1 for i, start_idx in enumerate(word_starts)}

        r_num = inner_R + thickness * 0.16
        rf = float(settings.get("circle_letter_radius_factor", 0.60))
        rf = max(0.45, min(0.78, rf))
        r_letter = inner_R + thickness * rf

        if is_key:
            for k, ch in enumerate(ring_letters):
                ang_deg = start_angle_deg + (k + 0.5) * step_deg
                ang = math.radians(ang_deg)
                x = cx + r_letter * math.cos(ang)
                y = cy + r_letter * math.sin(ang)
                draw_text_centered_exact(d, x, y, ch, lf, ink)

        if not hide_numbers:
            for idx in start_set:
                wi = starts_index_to_num[idx]
                ang_deg = start_angle_deg + (idx + 0.5) * step_deg
                ang = math.radians(ang_deg)
                x = cx + r_num * math.cos(ang)
                y = cy + r_num * math.sin(ang)
                draw_text_centered_exact(d, x, y, str(wi), nf, ink)

        return inner_R

    # ---- SQUARE ----
    def best_rect_for_perimeter_cells(n_cells: int) -> Tuple[int, int]:
        best = None
        for cols in range(2, n_cells + 1):
            rem = n_cells + 4 - 2 * cols
            if rem <= 0 or rem % 2 != 0:
                continue
            rows = rem // 2
            if rows < 2:
                continue
            score = abs(cols - rows)
            tie = -(cols * rows)
            cand = (score, tie, cols, rows)
            if best is None or cand < best:
                best = cand
        if best is None:
            raise ValueError(f"Cannot form a border-only rectangle with exactly {n_cells} cells.")
        return best[2], best[3]

    def perimeter_positions(cols: int, rows: int) -> List[Tuple[int, int]]:
        pts = []
        for c in range(cols):
            pts.append((c, 0))
        for r in range(1, rows - 1):
            pts.append((cols - 1, r))
        for c in range(cols - 1, -1, -1):
            pts.append((c, rows - 1))
        for r in range(rows - 2, 0, -1):
            pts.append((0, r))
        return pts

    def draw_square(d: ImageDraw.ImageDraw, top_space: int, is_key: bool) -> int:
        cx = S / 2
        cy = margin + top_space + (S - margin * 2 - top_space) / 2

        cols, rows = best_rect_for_perimeter_cells(n)
        pts = perimeter_positions(cols, rows)

        gap = int(settings.get("square_gap_px", 0)) * aa
        pad = int(settings.get("square_pad_px", 20)) * aa

        avail_w = S - 2 * margin - 2 * pad
        avail_h = S - 2 * margin - top_space - 2 * pad
        avail_w = max(1, avail_w)
        avail_h = max(1, avail_h)

        cell_w = (avail_w - (cols - 1) * gap) / cols
        cell_h = (avail_h - (rows - 1) * gap) / rows
        cell = int(max(8 * aa, min(cell_w, cell_h)))

        lf, nf = fonts_for_squaremask_cell(settings.get("font_path"), cell)
        seg_w = border_for_cell(cell)

        frame_w = cols * cell + (cols - 1) * gap
        frame_h = rows * cell + (rows - 1) * gap
        x0 = cx - frame_w / 2
        y0 = cy - frame_h / 2

        start_set = set(word_starts)
        starts_index_to_num = {start_idx: i + 1 for i, start_idx in enumerate(word_starts)}
        occ: Set[Tuple[int, int]] = set(pts)

        for idx, (c, r) in enumerate(pts):
            px0 = x0 + c * (cell + gap)
            py0 = y0 + r * (cell + gap)
            px1 = px0 + cell
            py1 = py0 + cell
            if (not hide_numbers) and (idx in start_set):
                d.rectangle([px0, py0, px1, py1], fill=fill_rgba)

        def line(xa, ya, xb, yb):
            d.line([(xa, ya), (xb, yb)], fill=ink, width=seg_w)

        for (c, r) in pts:
            px0 = x0 + c * (cell + gap)
            py0 = y0 + r * (cell + gap)
            px1 = px0 + cell
            py1 = py0 + cell

            line(px0, py0, px1, py0)
            line(px0, py0, px0, py1)
            if (c + 1, r) not in occ:
                line(px1, py0, px1, py1)
            if (c, r + 1) not in occ:
                line(px0, py1, px1, py1)

        for idx, (c, r) in enumerate(pts):
            px0 = x0 + c * (cell + gap)
            py0 = y0 + r * (cell + gap)

            if (not hide_numbers) and (idx in start_set):
                wi = starts_index_to_num[idx]
                draw_text_centered_exact(d, px0 + cell * 0.22, py0 + cell * 0.22, str(wi), nf, ink)

            if is_key:
                ch = ring_letters[idx]
                draw_text_centered_exact(d, px0 + cell / 2, py0 + cell / 2, ch, lf, ink)

        return int(min(frame_w, frame_h) * 0.35)

    # ---- MASK ----
    def draw_mask(d: ImageDraw.ImageDraw, top_space: int, is_key: bool) -> int:
        top_space_base = int(round(top_space / aa))
        bin_mask = load_mask_binary_fitted(settings, baseS=baseS, top_space=top_space_base)

        edge = _edge_map(bin_mask)
        contour = trace_edge_moore(edge)

        pts_base = resample_closed_polyline(contour, n=n)  # exactly n cells
        pts = [(x * aa, y * aa) for (x, y) in pts_base]

        gap_px = 1.0 * aa
        cell = max_cell_size_no_overlap(pts, gap_px=gap_px)
        cell = max(6.0 * aa, cell)

        lf, nf = fonts_for_squaremask_cell(settings.get("font_path"), cell)
        seg_w = border_for_cell(cell)

        start_set = set(word_starts)
        starts_index_to_num = {start_idx: i + 1 for i, start_idx in enumerate(word_starts)}

        half = cell / 2.0
        for idx, (x, y) in enumerate(pts):
            x0, y0, x1, y1 = x - half, y - half, x + half, y + half

            if (not hide_numbers) and (idx in start_set):
                d.rectangle([x0, y0, x1, y1], fill=fill_rgba)

            d.rectangle([x0, y0, x1, y1], outline=ink, width=seg_w)

            if (not hide_numbers) and (idx in start_set):
                wi = starts_index_to_num[idx]
                draw_text_centered_exact(d, x0 + cell * 0.22, y0 + cell * 0.22, str(wi), nf, ink)

            if is_key:
                ch = ring_letters[idx]
                draw_text_centered_exact(d, x, y, ch, lf, ink)

        bbox = bin_mask.getbbox()
        if bbox:
            bw = (bbox[2] - bbox[0]) * aa
            bh = (bbox[3] - bbox[1]) * aa
            return int(min(bw, bh) * 0.35)
        return int(min(S, S) * 0.25)

    def draw_one(title_text: str, is_key: bool):
        img, d, top_space = make_canvas(title_text)
        cx = S / 2
        cy = margin + top_space + (S - margin * 2 - top_space) / 2

        if shape == "circle":
            inner_limit = draw_circle(d, top_space, is_key=is_key)
        elif shape == "square":
            inner_limit = draw_square(d, top_space, is_key=is_key)
        else:
            inner_limit = draw_mask(d, top_space, is_key=is_key)

        draw_center_here = True
        if final_strip_enabled and (not is_key):
            draw_center_here = False

        if draw_center_here and center_boxes_enabled:
            letters = [ch.upper() if ch != " " else " " for ch in (descrambled or "")]

            # Circle KEY only: make final word boxes + letters smaller
            if shape == "circle" and is_key:
                box_scale = 0.82
                letter_scale = 0.82
                instr_extra = 0.92
            else:
                box_scale = 1.0
                letter_scale = 1.0
                instr_extra = 1.0

            draw_center_boxes_row(
                d=d,
                cx=cx,
                cy=cy,
                inner_limit_px=inner_limit,
                descrambled_word=descrambled,
                font_path=settings.get("font_path"),
                aa=aa,
                instruction_text=instr,
                space_width_factor=space_factor,
                instruction_font_scale=instr_scale,
                show_letters=is_key,
                letters=letters if is_key else None,
                box_scale=box_scale,
                letter_scale=letter_scale,
                instruction_scale=instr_extra,
            )

        return img

    puzzle_big = draw_one(title, is_key=False)
    key_big = draw_one(key_title, is_key=True)

    # ---- FINAL STRIP (cross_shape_final): separate instruction font sizing ----
    final_big = None
    if final_strip_enabled:
        strip_h = max(220, int(baseS * float(settings.get("final_strip_height_ratio", 0.30))))
        W = baseS * aa
        H = strip_h * aa
        pad = int(settings.get("final_strip_padding_px", 80)) * aa

        final_big = Image.new("RGBA", (W, H), bg)
        d = ImageDraw.Draw(final_big)

        cx2 = W / 2
        cy2 = H / 2
        inner_limit_strip = int((min(W, H) / 2) - pad)

        # Bigger boxes, but instruction font controlled separately
        final_instr_scale = float(settings.get("final_strip_instruction_font_scale", 2.30))

        draw_center_boxes_row(
            d=d,
            cx=cx2,
            cy=cy2,
            inner_limit_px=inner_limit_strip,
            descrambled_word=descrambled,
            font_path=settings.get("font_path"),
            aa=aa,
            instruction_text=instr,
            space_width_factor=space_factor,
            instruction_font_scale=instr_scale,
            show_letters=False,
            letters=None,
            box_scale=2.0,                    # keep larger boxes on final strip
            letter_scale=1.0,                 # (letters not shown, but keep separate anyway)
            instruction_scale=final_instr_scale,  # ✅ separate control
        )

    puzzle_img = puzzle_big.resize((baseS, baseS), resample=Image.Resampling.LANCZOS)
    key_img = key_big.resize((baseS, baseS), resample=Image.Resampling.LANCZOS)

    final_img = None
    if final_big is not None:
        strip_h = max(220, int(baseS * float(settings.get("final_strip_height_ratio", 0.30))))
        final_img = final_big.resize((baseS, strip_h), resample=Image.Resampling.LANCZOS)

    return puzzle_img, key_img, final_img


# =========================
# SAVE
# =========================
def save_outputs(puzzle_img, key_img, final_img, settings):
    dpi = int(settings["dpi"])
    base = settings["output_basename"]
    out_type = settings["output_type"].strip().upper()

    if out_type == "PNG":
        puzzle_path = resolve_output_path(settings, f"{base}.png")
        key_path = resolve_output_path(settings, f"{base}_key.png")
        puzzle_img.save(puzzle_path.as_posix(), dpi=(dpi, dpi))
        key_img.save(key_path.as_posix(), dpi=(dpi, dpi))
        if final_img is not None:
            final_path = resolve_output_path(settings, f"{base}_final.png")
            final_img.save(final_path.as_posix(), dpi=(dpi, dpi))
        return

    if out_type == "PDF":
        pdf_path = resolve_output_path(settings, f"{base}.pdf")
        p0 = puzzle_img.convert("RGB")
        p1 = key_img.convert("RGB")
        p0.save(pdf_path.as_posix(), save_all=True, append_images=[p1], resolution=dpi)

        if final_img is not None:
            final_pdf_path = resolve_output_path(settings, f"{base}_final.pdf")
            final_img.convert("RGB").save(final_pdf_path.as_posix(), resolution=dpi)
        return

    raise ValueError('output_type must be "PNG" or "PDF"')


def create_puzzle(word_clue_pairs: List[Tuple[str, str]], settings=SETTINGS):
    entries = [Entry(clean_word(w), clue.strip()) for (w, clue) in word_clue_pairs if clean_word(w)]
    if not entries:
        raise ValueError("No valid words provided.")

    validate_circle_chain(entries)
    write_clues_file(entries, settings)

    puzzle_img, key_img, final_img = draw_puzzle(entries, settings)
    save_outputs(puzzle_img, key_img, final_img, settings)

    print("-=completed=-")
