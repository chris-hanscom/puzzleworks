import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_rng, output_directory

# =========================
# SETTINGS
# =========================
SETTINGS = {
    # Output
    "output_type": "PNG",          # "PNG" or "PDF"
    "output_basename": "stacked_puzzle",
    "dpi": 300,

    # Titles (✅ default OFF)
    "title_text": "",
    "key_title_text": "",

    # Geometry
    "cell_size": 80,
    "margin": 40,
    "border_width": 2,             # drawn once via unique edge segments

    # Fonts
    "font_path": None,             # e.g. "C:/Windows/Fonts/arial.ttf"
    "font_size": 52,               # letters in cells (primary control)
    "title_font_scale": 1.2,
    "number_font_scale": 0.45,

    # Background (✅ default WHITE)
    "background_color": "transparent",  # "transparent", "#RRGGBB", or (R,G,B)

    # Shaded phrase column
    "shade_column_color": (200, 200, 200),

    # Scrambled words
    "include_scrambled_words": True,
    "scramble_gap": 25,
    "scramble_font_scale": .6,
    "scramble_brackets": True,

    # ✅ Hide scrambled words on answer key
    "hide_scramble_on_key": True,

    # ✅ NEW: When True, randomizes the order of the stack so the final word
    # (shaded-column letters) must be unscrambled.
    # Key stays in the SAME order as the puzzle.
    "scramble_final_word": True,
}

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
# TEXT + FONT HELPERS
# =========================
def clean_words(words):
    return [w.strip().replace(" ", "").upper() for w in words if w.strip()]

def normalize_phrase(phrase: str) -> str:
    return re.sub(r"\s+", "", phrase).upper()

def scramble_word(word: str) -> str:
    letters = list(word)
    for _ in range(10):
        current_rng().shuffle(letters)
        s = "".join(letters)
        if s != word:
            return s
    return "".join(letters)

def load_fonts(settings):
    font_path = settings.get("font_path")
    font_size = int(settings["font_size"])
    title_size = int(font_size * float(settings.get("title_font_scale", 1.2)))
    number_size = max(10, int(font_size * float(settings.get("number_font_scale", 0.45))))
    scramble_size = max(10, int(font_size * float(settings.get("scramble_font_scale", 1.0))))

    def load(size):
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

    return {
        "title": load(title_size),
        "letter": load(font_size),
        "number": load(number_size),
        "scramble": load(scramble_size),
    }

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
    # fallback white
    return (255, 255, 255, 255), "RGBA"

# =========================
# LAYOUT
# =========================
class RowPick:
    def __init__(self, number, word, start_col, hit_col):
        self.number = number
        self.word = word
        self.start_col = start_col   # can be negative before shifting
        self.hit_col = hit_col       # global phrase column (before shifting)

def build_rows(words_in_order, phrase):
    """
    For each word, choose the occurrence of the phrase-letter that's closest
    to the center of the word (if multiple). This makes stacks look balanced.
    """
    phrase_norm = normalize_phrase(phrase)
    words = clean_words(words_in_order)

    if len(words) != len(phrase_norm):
        raise ValueError(
            f"Phrase (ignoring spaces) must have exactly one letter per word.\n"
            f"Words: {len(words)} rows, Phrase letters: {len(phrase_norm)}."
        )

    hits = []
    for i, (w, ch) in enumerate(zip(words, phrase_norm), start=1):
        idxs = [pos for pos, c in enumerate(w) if c == ch]
        if not idxs:
            raise ValueError(f"Cannot build phrase: letter '{ch}' not found in '{w}' (row {i}).")

        center = (len(w) - 1) / 2.0
        best_idx = min(idxs, key=lambda pos: (abs(pos - center), pos))
        hits.append((i, w, best_idx))

    center_col = max(idx for _, _, idx in hits)

    rows = []
    for n, w, idx in hits:
        start_col = center_col - idx
        rows.append(RowPick(n, w, start_col, center_col))

    return rows

# =========================
# UNIQUE EDGE DRAWING (NO DOUBLE BORDERS)
# =========================
def add_edge(edges: set, x0, y0, x1, y1):
    """Store undirected segment uniquely."""
    if (x1, y1) < (x0, y0):
        x0, y0, x1, y1 = x1, y1, x0, y0
    edges.add((x0, y0, x1, y1))

# =========================
# DRAW
# =========================
def build_image(rows, settings, filled=False, is_key=False):
    cell = int(settings["cell_size"])
    margin = int(settings["margin"])
    border = int(settings["border_width"])

    fonts = load_fonts(settings)
    bg_rgba, mode = parse_background(settings.get("background_color", "#ffffff"))

    # Titles (default blank)
    title = settings.get("key_title_text", "") if is_key else settings.get("title_text", "")
    title = str(title or "").strip()
    header_h = int(cell * 0.9) if title else 0

    # Determine whether to show scramble on this page
    show_scramble = bool(settings.get("include_scrambled_words", False))
    if is_key and settings.get("hide_scramble_on_key", True):
        show_scramble = False
    scramble_gap = int(settings.get("scramble_gap", 25))

    # ---- SHIFT columns so none are negative ----
    min_col = min(r.start_col for r in rows)
    max_end_col = max(r.start_col + len(r.word) for r in rows)  # end exclusive
    shift = -min_col if min_col < 0 else 0
    shaded_col = rows[0].hit_col + shift

    # measure scramble width (tight canvas) ONLY if we will draw it
    tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    max_scramble_w = 0
    if show_scramble:
        for r in rows:
            s = scramble_word(r.word)
            if settings.get("scramble_brackets", True):
                s = f"[{s}]"
            max_scramble_w = max(max_scramble_w, int(td.textlength(s, font=fonts["scramble"])))

    grid_w = (max_end_col + shift) * cell
    grid_h = len(rows) * cell
    extra_w = (scramble_gap + max_scramble_w) if show_scramble else 0

    width = margin * 2 + grid_w + extra_w
    height = margin * 2 + header_h + grid_h

    img = Image.new(mode, (width, height), bg_rgba)
    d = ImageDraw.Draw(img)

    text_rgba = (0, 0, 0, 255)

    # Title
    top = margin
    if title:
        d.text((margin, 10), title, fill=text_rgba, font=fonts["title"])
        top = margin + header_h

    left = margin

    # Collect unique edges then draw once
    edges = set()

    for ri, rp in enumerate(rows):
        y0 = top + ri * cell
        start = rp.start_col + shift

        for j, ch in enumerate(rp.word):
            col = start + j
            x0 = left + col * cell

            # Shaded column
            if col == shaded_col:
                d.rectangle([x0, y0, x0 + cell, y0 + cell], fill=settings["shade_column_color"])

            # Letters (answer key only)
            if filled:
                bbox = d.textbbox((0, 0), ch, font=fonts["letter"])
                tx = x0 + (cell - (bbox[2] - bbox[0])) / 2
                ty = y0 + (cell - (bbox[3] - bbox[1])) / 2
                d.text((tx, ty), ch, fill=text_rgba, font=fonts["letter"])

            # Row number in first cell of the word (now always top-to-bottom 1..N)
            if j == 0:
                d.text((x0 + 5, y0 + 2), str(rp.number), fill=text_rgba, font=fonts["number"])

            add_edge(edges, x0, y0, x0 + cell, y0)                 # top
            add_edge(edges, x0, y0, x0, y0 + cell)                 # left
            add_edge(edges, x0 + cell, y0, x0 + cell, y0 + cell)   # right
            add_edge(edges, x0, y0 + cell, x0 + cell, y0 + cell)   # bottom

        # Scrambled word (puzzle page only, if enabled)
        if show_scramble:
            s = scramble_word(rp.word)
            if settings.get("scramble_brackets", True):
                s = f"[{s}]"
            sx = left + (start + len(rp.word)) * cell + scramble_gap
            sy = y0 + (cell - fonts["scramble"].size) / 2
            d.text((sx, sy), s, fill=text_rgba, font=fonts["scramble"])

    for (x0, y0, x1, y1) in edges:
        d.line([(x0, y0), (x1, y1)], fill=text_rgba, width=border)

    return img

# =========================
# SAVE
# =========================
def save_outputs(puzzle_img, key_img, settings):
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

    raise ValueError('output_type must be "PNG" or "PDF"')

# =========================
# MAIN
# =========================
def generate(words_csv: str, phrase: str, settings=SETTINGS):
    words = clean_words(words_csv.split(","))
    rows = build_rows(words, phrase)

    # ✅ NEW: scramble final word by shuffling row order ONCE
    # and use the SAME order for both puzzle and key.
    if settings.get("scramble_final_word", True):
        current_rng().shuffle(rows)

    # ✅ Renumber so puzzle is always 1..N from top to bottom,
    # even if the rows were shuffled.
    for i, rp in enumerate(rows, start=1):
        rp.number = i

    puzzle = build_image(rows, settings, filled=False, is_key=False)
    key = build_image(rows, settings, filled=True, is_key=True)

    save_outputs(puzzle, key, settings)
