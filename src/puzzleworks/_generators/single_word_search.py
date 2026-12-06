import re
from pathlib import Path
from typing import List, Tuple
from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_rng, current_settings, output_directory

# =============================================================================
# SETTINGS
# =============================================================================
SETTINGS = {
    # ---------- Output ----------
    "output_basename": "single_word_grid",
    "dpi": 300,

    # ---------- Grid ----------
    "grid_size_width": 35,
    "grid_size_height": 45,
    "cell_size": 48,
    "cell_gap": 0,

    # ---------- Fonts ----------
    "font_path": None,   # strongly recommended to set
    "letter_fill_ratio": 0.55,
    "letter_fit_chars": "MWQEZ",

    # ---------- Colors ----------
    "background_color": "#FFFFFF",
    "letter_color": (0, 0, 0),

    # ---------- Solution outline ----------
    "solution_circle_color": (220, 0, 0),
    "solution_circle_width": 4,
    "solution_circle_inset_ratio": 0.08,

    # ---------- Randomness ----------
    "seed": None,
    "max_tries": 200000,          # increased (short words in big grids need more)
    "repair_steps": 20000,        # new: max edits while repairing

    # ---------- NEW: how many full words to hide ----------
    "hidden_word_qty": 1,         # 1 = original behavior
}

# =============================================================================
# DIRECTIONS
# Place word only in these 4 (faster); reversed check covers the opposite dirs.
# =============================================================================
DIRS_PLACE_4: List[Tuple[int, int]] = [
    (0, 1),   # E
    (1, 0),   # S
    (1, 1),   # SE
    (1, -1),  # SW
]

# Segment scanning uses the same 4 directions (word + reversed covers 8 dirs)
DIRS_SEGMENTS_4 = DIRS_PLACE_4


# =============================================================================
# GRID LOGIC
# =============================================================================
def clean_word(raw: str) -> str:
    w = re.sub(r"[^A-Za-z]", "", raw or "").upper()
    if not w:
        raise ValueError("Word must contain letters A–Z.")
    return w

def empty_grid(w: int, h: int) -> List[List[str]]:
    return [["" for _ in range(w)] for _ in range(h)]

def can_place(grid, word, r, c, dr, dc, w, h) -> bool:
    for i, ch in enumerate(word):
        rr = r + dr * i
        cc = c + dc * i
        if not (0 <= rr < h and 0 <= cc < w):
            return False
        if grid[rr][cc] not in ("", ch):
            return False
    return True

def place_word(grid, word, r, c, dr, dc) -> List[Tuple[int, int]]:
    coords = []
    for i, ch in enumerate(word):
        rr = r + dr * i
        cc = c + dc * i
        grid[rr][cc] = ch
        coords.append((rr, cc))
    return coords

def fill_random(grid, letters):
    choice = current_rng().choice
    for r in range(len(grid)):
        row = grid[r]
        for c in range(len(row)):
            if row[c] == "":
                row[c] = choice(letters)


# =============================================================================
# PRECOMPUTE ALL LENGTH-L SEGMENTS ONCE (major speedup)
# Each segment is a list of (r,c) coords in one of 4 directions.
# Checking word + reversed against these covers 8 directions effectively.
# =============================================================================
def precompute_segments(grid_w: int, grid_h: int, L: int) -> List[List[Tuple[int, int]]]:
    segments: List[List[Tuple[int, int]]] = []
    for dr, dc in DIRS_SEGMENTS_4:
        for r in range(grid_h):
            for c in range(grid_w):
                rr = r + dr * (L - 1)
                cc = c + dc * (L - 1)
                if 0 <= rr < grid_h and 0 <= cc < grid_w:
                    segments.append([(r + dr * i, c + dc * i) for i in range(L)])
    return segments

def count_word_or_reverse_occurrences(
    grid: List[List[str]],
    word: str,
    rev: str,
    segments: List[List[Tuple[int, int]]],
    early_stop_at: int = 2
) -> int:
    """
    Counts how many times word OR rev appears across all segments.
    Early exits once count >= early_stop_at.
    """
    count = 0
    L = len(word)
    w0 = word[0]
    r0 = rev[0]

    for seg in segments:
        r, c = seg[0]
        first = grid[r][c]
        if first != w0 and first != r0:
            continue

        # Check word
        if first == w0:
            ok = True
            for i in range(1, L):
                rr, cc = seg[i]
                if grid[rr][cc] != word[i]:
                    ok = False
                    break
            if ok:
                count += 1
                if count >= early_stop_at:
                    return count

        # Check reversed
        if first == r0:
            ok = True
            for i in range(1, L):
                rr, cc = seg[i]
                if grid[rr][cc] != rev[i]:
                    ok = False
                    break
            if ok:
                count += 1
                if count >= early_stop_at:
                    return count

    return count


# =============================================================================
# FIND + REPAIR (break extra occurrences, keep the intended one)
# =============================================================================
def find_word_or_reverse_hits(grid, word, rev, segments):
    """
    Returns a list of matching segments, each segment is a list of (r,c) coords in order.
    A segment is included if it matches word OR matches rev.
    """
    L = len(word)
    hits = []
    for seg in segments:
        # check word
        ok = True
        for i in range(L):
            rr, cc = seg[i]
            if grid[rr][cc] != word[i]:
                ok = False
                break
        if ok:
            hits.append(seg)
            continue

        # check reversed
        ok = True
        for i in range(L):
            rr, cc = seg[i]
            if grid[rr][cc] != rev[i]:
                ok = False
                break
        if ok:
            hits.append(seg)

    return hits


def break_extra_hits_keep_intended(
    grid,
    word,
    rev,
    segments,
    intended_coords,
    letters,
    max_steps=20000
) -> bool:
    """
    Mutates grid to break all occurrences except the intended placed one.
    - intended_coords is the placed word coords in order.
    - We also allow the same coords in reverse order (because hits may match rev).
    - Only changes letters NOT on the intended path.
    - Returns True if it achieves exactly 1 total occurrence, else False.
    """
    L = len(word)
    intended_fwd = list(intended_coords)
    intended_rev = list(intended_coords[::-1])
    intended_set = set(intended_coords)

    # For index i, letters that would NOT break a hit at i (could still match word or rev)
    bad_at = [set([word[i], rev[i]]) for i in range(L)]

    choice = current_rng().choice

    for _ in range(max_steps):
        hits = find_word_or_reverse_hits(grid, word, rev, segments)

        if len(hits) == 1:
            only = hits[0]
            return (only == intended_fwd) or (only == intended_rev)

        # Choose an extra hit (not the intended one)
        extra = None
        for seg in hits:
            if seg != intended_fwd and seg != intended_rev:
                extra = seg
                break

        if extra is None:
            # All hits are the intended coords (degenerate overlap case)
            return False

        # Pick a position in the extra hit that's NOT on the intended solution path
        candidates = [(idx, pos) for idx, pos in enumerate(extra) if pos not in intended_set]
        if not candidates:
            # Can't break without damaging intended word
            return False

        idx, (rr, cc) = current_rng().choice(candidates)

        # Choose a replacement letter that breaks BOTH word and rev at this index
        options = [ch for ch in letters if ch not in bad_at[idx]]
        if not options:
            # Can't break at this index (try again next loop with different hit/index)
            continue

        grid[rr][cc] = choice(options)

    return False


def break_extra_hits_keep_intended_multi(
    grid,
    word,
    rev,
    segments,
    intended_coords_list,
    letters,
    target_count,
    max_steps=20000
) -> bool:
    """
    Multi-word version:
    - Keeps exactly `target_count` occurrences total.
    - Preserves every intended placement (either forward or reverse).
    - Only changes letters NOT on any intended path.
    """
    L = len(word)

    intended_fwd_list = [list(coords) for coords in intended_coords_list]
    intended_rev_list = [list(coords[::-1]) for coords in intended_coords_list]
    intended_set = set()
    for coords in intended_coords_list:
        intended_set.update(coords)

    allowed = set()
    for seg in intended_fwd_list:
        allowed.add(tuple(seg))
    for seg in intended_rev_list:
        allowed.add(tuple(seg))

    bad_at = [set([word[i], rev[i]]) for i in range(L)]
    choice = current_rng().choice

    for _ in range(max_steps):
        hits = find_word_or_reverse_hits(grid, word, rev, segments)

        if len(hits) == target_count:
            # All hits must match one of the intended placements (either direction)
            for seg in hits:
                if tuple(seg) not in allowed:
                    break
            else:
                return True

        # Find an extra hit that's not one of the intended placements
        extra = None
        for seg in hits:
            if tuple(seg) not in allowed:
                extra = seg
                break

        if extra is None:
            return False

        candidates = [(idx, pos) for idx, pos in enumerate(extra) if pos not in intended_set]
        if not candidates:
            return False

        idx, (rr, cc) = current_rng().choice(candidates)

        options = [ch for ch in letters if ch not in bad_at[idx]]
        if not options:
            continue

        grid[rr][cc] = choice(options)

    return False


def generate_single_word_grid(word, grid_w, grid_h, seed, max_tries, repair_steps, hidden_word_qty=1):
    word = clean_word(word)
    rev = word[::-1]
    L = len(word)

    if grid_w < L and grid_h < L:
        raise ValueError("Grid must fit the word in at least one direction.")

    if seed is not None:
        current_rng().seed(int(seed))

    # ONLY letters from the word (your requirement)
    letters = list(word)

    # Precompute segments ONCE
    segments = precompute_segments(grid_w, grid_h, L)

    # Precompute possible placements
    placements: List[Tuple[int, int, int, int]] = []
    for dr, dc in DIRS_PLACE_4:
        for r in range(grid_h):
            for c in range(grid_w):
                rr = r + dr * (L - 1)
                cc = c + dc * (L - 1)
                if 0 <= rr < grid_h and 0 <= cc < grid_w:
                    placements.append((r, c, dr, dc))

    target = max(1, int(hidden_word_qty))

    for _ in range(max_tries):
        grid = empty_grid(grid_w, grid_h)

        coords_list = []

        # Place `target` intended words
        placed_ok = True
        for _k in range(target):
            r, c, dr, dc = current_rng().choice(placements)
            if not can_place(grid, word, r, c, dr, dc, grid_w, grid_h):
                placed_ok = False
                break
            coords = place_word(grid, word, r, c, dr, dc)
            coords_list.append(coords)

        if not placed_ok:
            continue

        fill_random(grid, letters)

        # Quick accept
        total = count_word_or_reverse_occurrences(grid, word, rev, segments, early_stop_at=target + 1)
        if total == target:
            return grid, (coords_list[0] if target == 1 else coords_list)

        # Repair: break extra occurrences while preserving the intended ones
        if target == 1:
            ok = break_extra_hits_keep_intended(
                grid=grid,
                word=word,
                rev=rev,
                segments=segments,
                intended_coords=coords_list[0],
                letters=letters,
                max_steps=repair_steps,
            )
        else:
            ok = break_extra_hits_keep_intended_multi(
                grid=grid,
                word=word,
                rev=rev,
                segments=segments,
                intended_coords_list=coords_list,
                letters=letters,
                target_count=target,
                max_steps=repair_steps,
            )

        if ok:
            # Final safety check
            total = count_word_or_reverse_occurrences(grid, word, rev, segments, early_stop_at=target + 1)
            if total == target:
                return grid, (coords_list[0] if target == 1 else coords_list)

    raise RuntimeError("Failed to generate grid with a single valid word occurrence.")


# =============================================================================
# FONT HANDLING
# =============================================================================
def load_font(font_path, size):
    if font_path:
        p = Path(font_path)
        if not p.exists():
            raise FileNotFoundError(f"font_path not found: {p}")
        return ImageFont.truetype(str(p), size=size)

    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)

    raise RuntimeError("No scalable TTF font found. Set SETTINGS['font_path'].")

def fit_font_size(cell, fill_ratio, font_path, fit_chars):
    chars = sorted(set((fit_chars or "") + "MWQEZ"))
    target = int(cell * fill_ratio)

    lo, hi = 8, cell * 3
    best = lo

    while lo <= hi:
        mid = (lo + hi) // 2
        font = load_font(font_path, mid)
        max_w = 0
        max_h = 0
        for ch in chars:
            bbox = font.getbbox(ch)
            w = bbox[2]
            h = bbox[3]
            if w > max_w:
                max_w = w
            if h > max_h:
                max_h = h

        if max_w <= target and max_h <= target:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1

    return best


# =============================================================================
# OUTLINE-ONLY WORD SEARCH MARKER (capsule outline around the word)
# =============================================================================
def draw_capsule_outline(draw, centers, radius, width, color):
    import math

    if len(centers) == 1:
        x, y = centers[0]
        draw.ellipse([x - radius, y - radius, x + radius, y + radius], outline=color, width=width)
        return

    (x0, y0), (x1, y1) = centers[0], centers[-1]
    dx, dy = x1 - x0, y1 - y0
    dist = (dx * dx + dy * dy) ** 0.5
    if dist == 0:
        draw.ellipse([x0 - radius, y0 - radius, x0 + radius, y0 + radius], outline=color, width=width)
        return

    ux, uy = dx / dist, dy / dist
    vx, vy = -uy, ux

    pts = []
    steps = 28

    # end arc
    for i in range(steps + 1):
        t = -math.pi / 2 + math.pi * i / steps
        pts.append((x1 + (ux * math.cos(t) + vx * math.sin(t)) * radius,
                    y1 + (uy * math.cos(t) + vy * math.sin(t)) * radius))

    # start arc
    for i in range(steps + 1):
        t = math.pi / 2 + math.pi * i / steps
        pts.append((x0 + (ux * math.cos(t) + vx * math.sin(t)) * radius,
                    y0 + (uy * math.cos(t) + vy * math.sin(t)) * radius))

    pts.append(pts[0])
    draw.line(pts, fill=color, width=width)


# =============================================================================
# RENDERING
# =============================================================================
def draw_grid_png(grid, key_coords, out_path, settings, is_key=False):
    h, w = len(grid), len(grid[0])
    cell = settings["cell_size"]
    gap = settings["cell_gap"]
    margin = int(cell * 0.75)

    width_px = w * cell + (w - 1) * gap
    height_px = h * cell + (h - 1) * gap

    img = Image.new(
        "RGB",
        (margin * 2 + width_px, margin * 2 + height_px),
        settings["background_color"]
    )
    d = ImageDraw.Draw(img)

    font_size = fit_font_size(cell, settings["letter_fill_ratio"], settings["font_path"], settings["letter_fit_chars"])
    font = load_font(settings["font_path"], font_size)

    for r in range(h):
        for c in range(w):
            x = margin + c * (cell + gap)
            y = margin + r * (cell + gap)
            d.text(
                (x + cell / 2, y + cell / 2),
                grid[r][c],
                fill=settings["letter_color"],
                font=font,
                anchor="mm"
            )

    if is_key:
        # Support either a single coords list (original) or a list of coords lists (multi)
        if key_coords and isinstance(key_coords[0], tuple):
            coords_groups = [key_coords]
        else:
            coords_groups = key_coords

        for group in coords_groups:
            centers = [
                (margin + cc * (cell + gap) + cell / 2, margin + rr * (cell + gap) + cell / 2)
                for rr, cc in group
            ]
            radius = (cell / 2) * (1 - settings["solution_circle_inset_ratio"])
            draw_capsule_outline(
                d,
                centers,
                radius,
                settings["solution_circle_width"],
                settings["solution_circle_color"]
            )

    img.save(out_path, dpi=(settings["dpi"], settings["dpi"]))


# =============================================================================
# MAIN
# =============================================================================
def main(word: str):
    settings = current_settings()
    s = settings
    clean = clean_word(word)

    # Include word letters in fit chars for stable sizing
    s["letter_fit_chars"] = "".join(sorted(set((s.get("letter_fit_chars") or "") + clean)))

    grid, coords = generate_single_word_grid(
        clean,
        s["grid_size_width"],
        s["grid_size_height"],
        s["seed"],
        s["max_tries"],
        s["repair_steps"],
        s["hidden_word_qty"],
    )

    out_dir = output_directory(s)
    out_dir.mkdir(parents=True, exist_ok=True)

    base = f"{s['output_basename']}_{clean}"
    puzzle_path = out_dir / f"{base}.png"
    key_path = out_dir / f"{base}_KEY.png"

    draw_grid_png(grid, coords, puzzle_path, s, False)
    draw_grid_png(grid, coords, key_path, s, True)

    print("Saved:")
    print(" -", puzzle_path)
    print(" -", key_path)
