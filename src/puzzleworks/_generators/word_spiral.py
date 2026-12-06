"""
Spiral String Puzzle (Mallovy-style) — TRUE spiral, blank + solved, one clue file

Hardcoded / removed from SETTINGS (not user-facing):
- Always outputs BOTH images: _blank and _solved
- Always anti-aliased with supersampling aa_scale = 3
- Spiral center_x/center_y are computed automatically from page size (no settings)

Updates in this version:
- Numbers: guaranteed INSIDE the segment (not on the arc line)
  -> uses a safe inward offset based on the number text height
- Thicker segment walls
  -> increased cell_outline_width default

One clue file:
  <basename>_clues.txt  (INWARD + OUTWARD with start-end ranges)

Requires: Pillow (PIL)
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import List, Tuple, Union, Optional

from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_settings, output_directory

ColorSpec = Union[str, Tuple[int, int, int], Tuple[int, int, int, int]]
WordClue = Tuple[str, str]

# =========================
# SETTINGS (user-facing)
# =========================
SETTINGS = {
    # ---------- Output ----------
    "output_type": "PNG",                 # "PNG" or "PDF"
    "output_basename": "spiral_string",
    "dpi": 300,

    # ---------- Canvas ----------
    "page_width_px": 2100,
    "page_height_px": 2100,
    "background_color": "#ffffff",

    # ---------- Spiral Geometry ----------
    "outer_mid_radius": 930,
    "inner_mid_radius": 230,

    # Closer-to-square cells
    "cell_thickness_px": 210,
    "loop_spacing_px": 260,

    # Visual gap between cells (px)
    "gap_px": 5,

    # Orientation
    "start_angle_deg": -90,
    "direction": 1,               # +1 CCW, -1 CW

    # ---------- Style ----------
    "cell_fill": (255, 255, 255),
    "cell_outline": (0, 0, 0),

    # ✅ Thicker walls (was 3)
    "cell_outline_width": 7,

    # ---------- Fonts ----------
    "font_path": "Arial",          # preferred; falls back if missing

    # Letters: bigger now, but still auto-fit
    "letter_font_max_size": 320,
    "letter_radial_bias": -0.12,   # negative = toward inner arc
    "letter_fill_w": 0.74,
    "letter_fill_h": 0.78,

    # Numbers
    "number_font_size": 48,

    # Base inward push from outer arc midpoint (you can still tweak)
    "number_inward_px": 32,

    # ✅ extra safety padding so digits never touch the arc line
    "number_safe_pad_px": 6,

    "text_color": (0, 0, 0),
}

# =========================
# HARDCODED (not in settings)
# =========================
AA_SCALE = 3  # supersampling scale for anti-aliasing (hardcoded)
ALWAYS_OUTPUT_BLANK = True
ALWAYS_OUTPUT_SOLVED = True


# =========================
# HELPERS
# =========================
def _normalize_word(w: str) -> str:
    return "".join(ch for ch in w.upper().strip() if ch.isalpha())


def _out_dir() -> Path:
    settings = current_settings()
    return output_directory(settings)


def polar_to_xy(cx: float, cy: float, r: float, angle_rad: float) -> Tuple[float, float]:
    return (cx + r * math.cos(angle_rad), cy + r * math.sin(angle_rad))


def _text_bbox(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont):
    return draw.textbbox((0, 0), text, font=font)


# =========================
# FONT LOADING (Arial default)
# =========================
def _resolve_font_candidates(name_or_path: Optional[str]) -> List[str]:
    candidates: List[str] = []
    if name_or_path:
        p = Path(name_or_path)
        if p.exists() and p.is_file():
            candidates.append(str(p))
        else:
            candidates.append(name_or_path)

    candidates += [
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\ARIAL.TTF",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "DejaVuSans.ttf",
    ]
    return candidates


def _load_font(size: int) -> ImageFont.ImageFont:
    settings = current_settings()
    font_spec = settings.get("font_path", "Arial")
    for cand in _resolve_font_candidates(font_spec):
        try:
            return ImageFont.truetype(cand, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


# =========================
# MASTER STRING + VALIDATION
# =========================
def build_master_string(forward_words_and_clues: List[WordClue]) -> str:
    s = "".join(_normalize_word(w) for (w, _c) in forward_words_and_clues)
    if not s:
        raise ValueError("FORWARD_WORDS_AND_CLUES produced an empty master string.")
    return s


def validate_backward(master: str, backward_words_and_clues: List[WordClue]) -> None:
    expected = "".join(_normalize_word(w) for (w, _c) in backward_words_and_clues)
    actual = master[::-1]
    if expected != actual:
        raise ValueError(
            "BACKWARD_WORDS_AND_CLUES do not match the reversed master string.\n"
            f"  Master:   {master}\n"
            f"  Reversed: {actual}\n"
            f"  Backward: {expected}\n"
        )


# =========================
# CLUE FILE (ONE FILE, BOTH LISTS)
# =========================
def forward_ranges(entries: List[WordClue]) -> List[Tuple[int, int, str, str]]:
    out = []
    idx = 1
    for w, clue in entries:
        ww = _normalize_word(w)
        if not ww:
            continue
        start = idx
        end = idx + len(ww) - 1
        out.append((start, end, ww, clue.strip()))
        idx = end + 1
    return out


def backward_ranges(n: int, entries: List[WordClue]) -> List[Tuple[int, int, str, str]]:
    out = []
    pos = n
    for w, clue in entries:
        ww = _normalize_word(w)
        if not ww:
            continue
        start = pos
        end = pos - len(ww) + 1
        out.append((start, end, ww, clue.strip()))
        pos = end - 1
    return out


def write_single_clue_file(
    outdir: Path,
    basename: str,
    forward_entries: List[WordClue],
    backward_entries: List[WordClue],
    master: str,
) -> Path:
    path = outdir / f"{basename}_clues.txt"
    fr = forward_ranges(forward_entries)
    br = backward_ranges(len(master), backward_entries)

    lines = []
    lines.append("INWARD\n")
    for s, e, _w, clue in fr:
        lines.append(f"{s}-{e}\t{clue}")
    lines.append("\nOUTWARD\n")
    for s, e, _w, clue in br:
        lines.append(f"{s}-{e}\t{clue}")
    lines.append("")
    lines.append(f"MASTER STRING ({len(master)} letters):")
    lines.append(master)
    lines.append("")
    lines.append("MASTER STRING REVERSED:")
    lines.append(master[::-1])
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    return path


# =========================
# SPIRAL MATH (equal arc-length cells on Archimedean spiral midline)
# =========================
def _arc_length_integrand(r: float, dr_dtheta: float) -> float:
    return math.sqrt(r * r + dr_dtheta * dr_dtheta)


def generate_theta_boundaries_equal_arclen(
    n_cells: int,
    outer_mid_r: float,
    inner_mid_r: float,
    loop_spacing_px: float,
) -> List[float]:
    if n_cells <= 0:
        return [0.0]

    b = loop_spacing_px / (2.0 * math.pi)
    theta_end = (outer_mid_r - inner_mid_r) / b
    if theta_end <= 0:
        raise ValueError("outer_mid_radius must be larger than inner_mid_radius (and loop_spacing reasonable).")

    samples = max(4500, n_cells * 320)
    dtheta = theta_end / samples

    thetas = [0.0]
    svals = [0.0]
    s = 0.0
    dr = b

    for i in range(1, samples + 1):
        t0 = (i - 1) * dtheta
        t1 = i * dtheta
        tm = 0.5 * (t0 + t1)
        rm = outer_mid_r - b * tm
        ds = _arc_length_integrand(rm, dr) * (t1 - t0)
        s += ds
        thetas.append(t1)
        svals.append(s)

    total_s = svals[-1]
    step_s = total_s / n_cells

    out = [0.0]
    k = 1
    target = step_s
    j = 1
    while k < n_cells:
        while j < len(svals) and svals[j] < target:
            j += 1
        if j >= len(svals):
            break

        s0, s1 = svals[j - 1], svals[j]
        t0, t1 = thetas[j - 1], thetas[j]
        if s1 == s0:
            t = t1
        else:
            alpha = (target - s0) / (s1 - s0)
            t = t0 + alpha * (t1 - t0)

        out.append(t)
        k += 1
        target = k * step_s

    out.append(theta_end)
    return out


# =========================
# LETTER AUTO-FIT
# =========================
def fit_font_for_letter(draw: ImageDraw.ImageDraw, letter: str, target_w: float, target_h: float) -> ImageFont.ImageFont:
    settings = current_settings()
    lo = 10
    hi = int(settings.get("letter_font_max_size", 190))
    best = _load_font(lo)

    while lo <= hi:
        mid = (lo + hi) // 2
        f = _load_font(mid)
        bb = _text_bbox(draw, letter, f)
        w = bb[2] - bb[0]
        h = bb[3] - bb[1]
        if w <= target_w and h <= target_h:
            best = f
            lo = mid + 1
        else:
            hi = mid - 1
    return best


# =========================
# DRAW SPIRAL at supersampled scale, then downsample (AA)
# =========================
def draw_spiral_scaled(master: str, solved: bool, scale: int) -> Image.Image:
    settings = current_settings()
    W = int(settings["page_width_px"] * scale)
    H = int(settings["page_height_px"] * scale)
    img = Image.new("RGBA", (W, H), settings["background_color"])
    draw = ImageDraw.Draw(img)

    # Center derived from page size
    cx = W / 2.0
    cy = H / 2.0

    outer_mid = float(settings["outer_mid_radius"] * scale)
    inner_mid = float(settings["inner_mid_radius"] * scale)

    thick = float(settings["cell_thickness_px"] * scale)
    half_thick = thick / 2.0

    loop_spacing = float(settings["loop_spacing_px"] * scale)
    b = loop_spacing / (2.0 * math.pi)

    start_angle = math.radians(float(settings["start_angle_deg"]))
    direction = 1 if int(settings["direction"]) >= 0 else -1

    n = len(master)
    theta_bounds = generate_theta_boundaries_equal_arclen(
        n_cells=n,
        outer_mid_r=outer_mid,
        inner_mid_r=inner_mid,
        loop_spacing_px=loop_spacing,
    )

    gap_px = float(settings["gap_px"] * scale)
    outline = settings["cell_outline"]
    fill = settings["cell_fill"]

    # ✅ thicker walls at AA scale
    outline_w = max(1, int(settings["cell_outline_width"] * scale))

    number_font = _load_font(int(settings["number_font_size"] * scale))
    num_inward = float(settings["number_inward_px"] * scale)
    safe_pad = float(settings.get("number_safe_pad_px", 6) * scale)

    fill_w = float(settings["letter_fill_w"])
    fill_h = float(settings["letter_fill_h"])

    def r_mid(t: float) -> float:
        return outer_mid - b * t

    def r_out(t: float) -> float:
        return r_mid(t) + half_thick

    def r_in(t: float) -> float:
        return r_mid(t) - half_thick

    for i in range(n):
        t0 = theta_bounds[i]
        t1 = theta_bounds[i + 1]
        tm = 0.5 * (t0 + t1)

        rm = r_mid(tm)

        # gap in theta ~ gap_px / radius
        dtheta_gap = 0.0
        if rm > 1:
            dtheta_gap = min((gap_px / rm), (t1 - t0) * 0.18)

        tt0 = t0 + dtheta_gap
        tt1 = t1 - dtheta_gap
        if tt1 <= tt0:
            tt0, tt1 = t0, t1

        # Cell polygon
        steps = max(14, int((tt1 - tt0) * 55))
        pts = []
        for k in range(steps + 1):
            u = k / steps
            t = tt0 + (tt1 - tt0) * u
            ang = start_angle + direction * t
            pts.append(polar_to_xy(cx, cy, r_out(t), ang))
        for k in range(steps, -1, -1):
            u = k / steps
            t = tt0 + (tt1 - tt0) * u
            ang = start_angle + direction * t
            pts.append(polar_to_xy(cx, cy, r_in(t), ang))

        draw.polygon(pts, fill=fill, outline=outline)

        # Thicken outlines (important because polygon outline can look thin)
        if outline_w > 1:
            draw.line(pts + [pts[0]], fill=outline, width=outline_w, joint="curve")

        # -------------------------
        # Number: consistent + safely inside (midpoint of outer arc)
        # -------------------------
        ns = str(i + 1)
        nb = _text_bbox(draw, ns, number_font)
        nw = nb[2] - nb[0]
        nh = nb[3] - nb[1]

        angm = start_angle + direction * tm

        # ✅ Safe inward push: base + half the number height + padding
        safe_inward = num_inward + (nh * 0.25) + safe_pad
        
        nx, ny = polar_to_xy(cx, cy, r_out(tm) - safe_inward, angm)
        draw.text((nx - nw / 2, ny - nh / 2), ns, fill=settings["text_color"], font=number_font)

        # -------------------------
        # Letter (solved only)
        # -------------------------
        if solved:
            ch = master[i]

            avail_h = thick * fill_h
            avail_w = max(20.0, rm * (tt1 - tt0) * fill_w)

            letter_font = fit_font_for_letter(draw, ch, target_w=avail_w, target_h=avail_h)

            bias = settings["letter_radial_bias"]
            r_letter = r_mid(tm) + (thick * bias)

            lx, ly = polar_to_xy(cx, cy, r_letter, angm)
            bb = _text_bbox(draw, ch, letter_font)
            lw = bb[2] - bb[0]
            lh = bb[3] - bb[1]
            draw.text((lx - lw / 2, ly - lh / 2), ch, fill=settings["text_color"], font=letter_font)

    return img


def draw_spiral(master: str, solved: bool) -> Image.Image:
    settings = current_settings()
    hi = draw_spiral_scaled(master, solved=solved, scale=AA_SCALE)
    lo_size = (int(settings["page_width_px"]), int(settings["page_height_px"]))
    return hi.resize(lo_size, resample=Image.Resampling.LANCZOS)


# =========================
# SAVE
# =========================
def save_image(img: Image.Image, suffix: str) -> Path:
    settings = current_settings()
    outdir = _out_dir()
    outdir.mkdir(parents=True, exist_ok=True)

    base = settings["output_basename"]
    out_type = settings["output_type"].upper().strip()

    if out_type == "PNG":
        path = outdir / f"{base}{suffix}.png"
        dpi = int(settings["dpi"])
        img.save(path, format="PNG", dpi=(dpi, dpi))
        return path

    if out_type == "PDF":
        path = outdir / f"{base}{suffix}.pdf"
        img.convert("RGB").save(path, "PDF", resolution=int(settings["dpi"]))
        return path

    raise ValueError('output_type must be "PNG" or "PDF".')


# =========================
# RUN
# =========================
def run_puzzle(forward_words_and_clues: List[WordClue], backward_words_and_clues: List[WordClue]) -> List[Path]:
    settings = current_settings()
    outdir = _out_dir()
    outdir.mkdir(parents=True, exist_ok=True)

    master = build_master_string(forward_words_and_clues)
    validate_backward(master, backward_words_and_clues)

    clue_path = write_single_clue_file(outdir, settings["output_basename"], forward_words_and_clues, backward_words_and_clues, master)
    print(f"Saved clue file:     {clue_path}")

    outputs: List[Path] = []

    # Always output both, hardcoded
    if ALWAYS_OUTPUT_BLANK:
        img_blank = draw_spiral(master, solved=False)
        p = save_image(img_blank, suffix="_blank")
        print(f"Saved blank image:   {p}")
        outputs.append(p)

    if ALWAYS_OUTPUT_SOLVED:
        img_solved = draw_spiral(master, solved=True)
        p = save_image(img_solved, suffix="_solved")
        print(f"Saved solved image:  {p}")
        outputs.append(p)

    return outputs
