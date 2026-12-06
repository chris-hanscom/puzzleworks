from pathlib import Path
from typing import List, Optional
from PIL import Image, ImageDraw, ImageFont

from .._runtime import output_directory

# =========================
# SETTINGS
# =========================
SETTINGS = {
    "output_basename": "center_stage",
    "dpi": 300,

    "cell_size": 120,
    "outer_margin": 100,
    "title_gap": 100,

    # Title cells
    "title_cell_scale": 0.75,     # 75% smaller than grid cells
    "title_font_scale": 0.48,
    "title_cells_bold": True,
    "title_cell_gap": 8,          # space between title cells

    # Grid letters
    "letter_font_scale": 0.55,
    "outer_letters_bold": False,
    "center_letters_bold": True,

    # Stroke / corners
    "grid_line_width": 4,
    "cell_corner_radius_ratio": 0.12,

    # Colors
    "background_color": "#FFFFFF",
    "grid_color": (0, 0, 0),
    "letter_color": (0, 0, 0),

    # Very dark red title
    "title_color": (85, 10, 15),

    # Shared shading
    "shade_fill_color": (210, 220, 230),

    "font_path": None,
}


# =========================
# COLOR HELPER
# =========================
def lighten_color(color, factor=0.40):
    r, g, b = color
    r = int(r + (255 - r) * factor)
    g = int(g + (255 - g) * factor)
    b = int(b + (255 - b) * factor)
    return (r, g, b)


# =========================
# HELPERS
# =========================
def get_output_dir(settings):
    return output_directory(settings)


def load_font(font_path: Optional[str], size: int, bold: bool = False):
    if font_path:
        return ImageFont.truetype(font_path, size)

    candidates = []
    if bold:
        candidates += ["DejaVuSans-Bold.ttf", "arialbd.ttf"]
    candidates += ["DejaVuSans.ttf", "arial.ttf"]

    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def in_shape(r, c):
    return (r in (1, 2, 3)) or (c in (1, 2, 3))


def in_center(r, c):
    return 1 <= r <= 3 and 1 <= c <= 3


def build_grid(across, down):
    grid = [["" for _ in range(5)] for _ in range(5)]

    for r in range(3):
        for c in range(5):
            grid[r + 1][c] = across[r].upper()[c]

    for c in range(3):
        for r in range(5):
            grid[r][c + 1] = down[c].upper()[r]

    return grid


def center_text(d, x, y, cs, text, font, fill):
    bb = d.textbbox((0, 0), text, font=font)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]
    tx = x + (cs - tw) / 2 - bb[0]
    ty = y + (cs - th) / 2 - bb[1]
    d.text((tx, ty), text, font=font, fill=fill)


# =========================
# DRAW
# =========================
def draw_center_stage(across, down, center_word, settings, show_solution):

    cs = settings["cell_size"]
    margin = settings["outer_margin"]
    lw = settings["grid_line_width"]
    radius = int(cs * settings["cell_corner_radius_ratio"])

    if len(center_word) != 9:
        raise ValueError("center_word must be exactly 9 letters.")

    center_word = center_word.upper()
    grid = build_grid(across, down)

    # Smaller title cells
    title_cs = int(cs * settings["title_cell_scale"])
    title_radius = int(title_cs * settings["cell_corner_radius_ratio"])
    gap_between_title = settings.get("title_cell_gap", 0)

    W = margin * 2 + cs * 9
    H = margin * 2 + title_cs + settings["title_gap"] + cs * 5

    img = Image.new("RGB", (W, H), settings["background_color"])
    d = ImageDraw.Draw(img)

    # Derived border color
    accent_border = lighten_color(settings["title_color"], 0.15)

    # Fonts
    title_font = load_font(
        settings["font_path"],
        int(title_cs * settings["title_font_scale"]),
        bold=settings["title_cells_bold"]
    )

    base_size = int(cs * settings["letter_font_scale"])
    outer_font = load_font(settings["font_path"], base_size, bold=settings["outer_letters_bold"])
    center_font = load_font(settings["font_path"], base_size, bold=settings["center_letters_bold"])

    # -------------------------
    # TITLE ROW
    # -------------------------
    row_w = title_cs * 9 + gap_between_title * 8
    tx0 = margin + (cs * 9 - row_w) // 2
    ty0 = margin

    for i, ch in enumerate(center_word):
        x = tx0 + i * (title_cs + gap_between_title)
        y = ty0

        d.rounded_rectangle(
            [x, y, x + title_cs, y + title_cs],
            radius=title_radius,
            outline=accent_border,
            width=lw,
            fill=settings["shade_fill_color"]
        )

        center_text(d, x, y, title_cs, ch, title_font, settings["title_color"])

    # -------------------------
    # GRID
    # -------------------------
    gx = margin + (cs * 9 - cs * 5) // 2
    gy = margin + title_cs + settings["title_gap"]

    for r in range(5):
        for c in range(5):
            if not in_shape(r, c):
                continue

            x = gx + c * cs
            y = gy + r * cs

            is_center = in_center(r, c)

            border_color = accent_border if is_center else settings["grid_color"]
            fill = settings["shade_fill_color"] if is_center else None

            d.rounded_rectangle(
                [x, y, x + cs, y + cs],
                radius=radius,
                outline=border_color,
                width=lw,
                fill=fill
            )

            if not show_solution and is_center:
                continue

            letter = grid[r][c]
            if letter:
                font = center_font if is_center else outer_font
                center_text(d, x, y, cs, letter, font, settings["letter_color"])

    return img


# =========================
# GENERATOR
# =========================
def generate_center_stage(across_words, down_words, center_word, settings=SETTINGS):

    puzzle = draw_center_stage(across_words, down_words, center_word, settings, False)
    key = draw_center_stage(across_words, down_words, center_word, settings, True)

    out_dir = get_output_dir(settings)
    out_dir.mkdir(parents=True, exist_ok=True)

    puzzle.save(out_dir / f"{settings['output_basename']}.png",
                dpi=(settings["dpi"], settings["dpi"]))
    key.save(out_dir / f"{settings['output_basename']}_key.png",
             dpi=(settings["dpi"], settings["dpi"]))

    print("Saved puzzle and key.")


# =========================
# EXAMPLE
# =========================
