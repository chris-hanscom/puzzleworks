from __future__ import annotations

import os
import re
from tempfile import TemporaryDirectory
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_rng, current_settings, output_directory

# =========================
# SETTINGS
# =========================
SETTINGS = {
    # ---------- Output ----------
    "output_type": "PNG",                 # "PNG" or "PDF"
    "output_basename": "crossword",
    "dpi": 300,

    # ---------- Grid ----------
    "grid_size": 15,
    "seed": 7,
    "target_black_ratio": 0.16,
    "min_word_len": 3,

    # Pattern attempts / fill limits
    "max_pattern_tries": 400,
    "max_fill_steps": 250000,

    # ---------- Wordlist ----------
    "wordlist_path": None,
    "min_word_length": 3,
    "max_word_length": 15,
    "allow_apostrophe": False,
    "allow_hyphen": False,
    "unique_words_only": True,

    # Scoring / selection behavior
    "score_enabled": True,                # if False, treats all scores as 50
    "score_high_bias": 0.82,              # 0..1: higher = prefer high scores more
    "score_mix_low_prob": 0.12,           # chance to favor lower-scored words for a slot
    "score_exponent": 2.2,                # higher = steeper preference for high scores
    "candidate_cap": 250,                 # limit candidates per slot to keep backtracking fast

    # ---------- Render ----------
    "cell_size": 48,
    "margin": 24,
    "border_width": 5,
    "line_width": 2,

    "font_path": None,
    "number_font_size": 14,
    "letter_font_size": 26,

    "background_color": "#ffffff",        # "#RRGGBB" or "transparent" (PNG only)
}

# =========================
# Types
# =========================
Cell = Tuple[int, int]

@dataclass(frozen=True)
class Slot:
    id: int
    direction: str            # "A" or "D"
    cells: Tuple[Cell, ...]   # ordered
    length: int

@dataclass(frozen=True)
class WordEntry:
    word: str
    score: int  # 0..100

# =========================
# Output helpers
# =========================

def _out_dir() -> str:
    settings = current_settings()
    return str(output_directory(settings))

def _output_paths() -> Tuple[str, str]:
    settings = current_settings()
    base = settings["output_basename"]
    if settings["output_type"].upper() == "PDF":
        return (
            os.path.join(_out_dir(), f"{base}_puzzle.pdf"),
            os.path.join(_out_dir(), f"{base}_solution.pdf"),
        )
    return (
        os.path.join(_out_dir(), f"{base}_puzzle.png"),
        os.path.join(_out_dir(), f"{base}_solution.png"),
    )

# =========================
# Utilities
# =========================
def rotational_pair(r: int, c: int, n: int) -> Cell:
    return (n - 1 - r, n - 1 - c)

def in_bounds(r: int, c: int, n: int) -> bool:
    return 0 <= r < n and 0 <= c < n

def neighbors4(r: int, c: int, n: int) -> List[Cell]:
    out = []
    for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
        rr, cc = r + dr, c + dc
        if in_bounds(rr, cc, n):
            out.append((rr, cc))
    return out

# =========================
# Wordlist loading + indexing (scored)
# =========================
def normalize_word(w: str) -> str:
    w = w.strip().upper()
    w = w.replace("’", "'")
    return w

def is_word_allowed(w: str) -> bool:
    settings = current_settings()
    if len(w) < settings["min_word_length"]:
        return False
    if not settings["allow_apostrophe"] and "'" in w:
        return False
    if not settings["allow_hyphen"] and "-" in w:
        return False
    return bool(re.fullmatch(r"[A-Z]+", w))

def _clamp_score(s: int) -> int:
    return max(0, min(100, s))

def parse_scored_line(line: str) -> Optional[WordEntry]:
    """
    Expected: WORD;SCORE
    Ignores blank/comment lines.
    """
    settings = current_settings()
    raw = line.strip()
    if not raw or raw.startswith("#"):
        return None

    if ";" in raw:
        left, right = raw.split(";", 1)
        w = normalize_word(left)
        try:
            score = int(right.strip())
        except ValueError:
            return None
        score = _clamp_score(score)
    else:
        # If someone gives plain words, allow it with a neutral score
        w = normalize_word(raw)
        score = 50

    if not is_word_allowed(w):
        return None
    if not (settings["min_word_length"] <= len(w) <= settings["max_word_length"]):
        return None

    return WordEntry(w, score)

def load_words_scored() -> Dict[int, List[WordEntry]]:
    settings = current_settings()
    path = settings["wordlist_path"] or ""
    candidates: List[WordEntry] = []
    tried: List[str] = []

    if path:
        tried.append(path)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    ent = parse_scored_line(line)
                    if ent:
                        candidates.append(ent)
        else:
            print(f"[WARN] wordlist_path not found: {path}")

    if not candidates:
        # No good default scored list exists on most systems; we can’t infer scores from /usr/share/dict/words.
        # We'll still allow fallback, giving everything score=50.
        fallback = "/usr/share/dict/words"
        tried.append(fallback)
        if os.path.exists(fallback):
            with open(fallback, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    w = normalize_word(line)
                    if is_word_allowed(w) and settings["min_word_length"] <= len(w) <= settings["max_word_length"]:
                        candidates.append(WordEntry(w, 50))

    if not candidates:
        print("[WARN] No usable wordlist found. Using tiny fallback list (likely to fail on 15x15).")
        tiny = [
            ("HORSE",80),("TRAIL",75),("RIVER",70),("MOUNTAIN",78),("FOREST",72),("CAMP",68),
            ("RANGE",66),("ROAM",62),("GUIDE",74),("PARK",65),("IDAHO",82),("UTAH",78),
            ("NEVADA",70),("ARIZONA",76),("OREGON",73),("ALASKA",77),("GLACIER",85),
            ("YOSEMITE",88),("ZION",86),("ARCH",60),("CANYON",71),("PLATEAU",55),
            ("BASIN",58),("PRAIRIE",52),("LAKE",67),("STREAM",54),("RIDGE",50),
            ("VALLEY",64),("SUMMIT",69),("MEADOW",63),
        ]
        candidates = [WordEntry(w, s) for w, s in tiny]

    by_len: Dict[int, List[WordEntry]] = {}
    for ent in candidates:
        by_len.setdefault(len(ent.word), []).append(ent)

    print(f"[INFO] Loaded scored words by length (tried: {tried}).")
    for L in sorted(by_len):
        print(f"  L={L}: {len(by_len[L])}")
    return by_len

class WordIndex:
    """
    Stores scored entries and positional indices for fast pattern matching.
    """
    def __init__(self, words_by_len: Dict[int, List[WordEntry]]):
        self.words_by_len = words_by_len
        # pos_index[L][pos][ch] = set(indices)
        self.pos_index: Dict[int, List[Dict[str, Set[int]]]] = {}

        for L, entries in words_by_len.items():
            pos_maps: List[Dict[str, Set[int]]] = []
            for p in range(L):
                d: Dict[str, Set[int]] = {}
                for i, ent in enumerate(entries):
                    d.setdefault(ent.word[p], set()).add(i)
                pos_maps.append(d)
            self.pos_index[L] = pos_maps

    def _weight(self, score: int, prefer_high: bool) -> float:
        """
        Convert a score to a selection weight.
        prefer_high=True: higher score => larger weight
        prefer_high=False: lower score => larger weight (to "mix in lower")
        """
        settings = current_settings()
        # map 0..100 -> 0.05..1.0 baseline to avoid zero weights
        s = max(0, min(100, score)) / 100.0
        base = 0.05 + 0.95 * s

        expn = float(settings["score_exponent"])
        if prefer_high:
            return base ** expn
        # invert preference (lower score heavier)
        inv = 0.05 + 0.95 * (1.0 - s)
        return inv ** expn

    def candidates(self, pattern: str, banned: Set[str]) -> List[str]:
        """
        Returns candidates in weighted-random order, biased by score.
        """
        settings = current_settings()
        L = len(pattern)
        entries = self.words_by_len.get(L, [])
        if not entries:
            return []

        # Intersect sets based on fixed letters
        idx_set: Optional[Set[int]] = None
        for p, ch in enumerate(pattern):
            if ch == '.':
                continue
            bucket = self.pos_index[L][p].get(ch, set())
            idx_set = bucket.copy() if idx_set is None else (idx_set & bucket)
            if not idx_set:
                return []

        if idx_set is None:
            idxs = [i for i, ent in enumerate(entries) if ent.word not in banned]
        else:
            idxs = [i for i in idx_set if entries[i].word not in banned]

        if not idxs:
            return []

        # Decide whether we’re doing a "mostly high score" pick or a "mix low" pass
        mix_low = current_rng().random() < settings["score_mix_low_prob"]
        prefer_high = not mix_low

        # Bias strength: score_high_bias closer to 1 => more deterministic toward preferred side
        # We implement this by mixing: weight = bias*scoreWeight + (1-bias)*uniform
        bias = float(settings["score_high_bias"])
        weights: List[float] = []
        for i in idxs:
            sc = entries[i].score if settings["score_enabled"] else 50
            w = self._weight(sc, prefer_high=prefer_high)
            w = bias * w + (1.0 - bias) * 1.0
            weights.append(w)

        # Create a weighted-random ordering without replacement
        cap = int(settings["candidate_cap"])
        k = min(cap, len(idxs))

        chosen_words: List[str] = []
        # Make local mutable lists for sampling-without-replacement
        pool = idxs[:]
        pool_w = weights[:]

        for _ in range(k):
            pick_i = current_rng().choices(range(len(pool)), weights=pool_w, k=1)[0]
            ent = entries[pool[pick_i]]
            chosen_words.append(ent.word)
            # remove picked
            pool.pop(pick_i)
            pool_w.pop(pick_i)
            if not pool:
                break

        return chosen_words

# =========================
# Pattern generation
# =========================
def make_empty_grid(n: int) -> List[List[str]]:
    return [['.' for _ in range(n)] for _ in range(n)]

def count_blacks(grid: List[List[str]]) -> int:
    return sum(1 for r in grid for x in r if x == '#')

def all_white_connected(grid: List[List[str]]) -> bool:
    n = len(grid)
    whites = [(r, c) for r in range(n) for c in range(n) if grid[r][c] != '#']
    if not whites:
        return False
    start = whites[0]
    seen = {start}
    stack = [start]
    while stack:
        r, c = stack.pop()
        for rr, cc in neighbors4(r, c, n):
            if grid[rr][cc] != '#' and (rr, cc) not in seen:
                seen.add((rr, cc))
                stack.append((rr, cc))
    return len(seen) == len(whites)

def has_short_entries(grid: List[List[str]], min_len: int) -> bool:
    n = len(grid)

    # across
    for r in range(n):
        c = 0
        while c < n:
            while c < n and grid[r][c] == '#':
                c += 1
            start = c
            while c < n and grid[r][c] != '#':
                c += 1
            length = c - start
            if 0 < length < min_len:
                return True

    # down
    for c in range(n):
        r = 0
        while r < n:
            while r < n and grid[r][c] == '#':
                r += 1
            start = r
            while r < n and grid[r][c] != '#':
                r += 1
            length = r - start
            if 0 < length < min_len:
                return True

    return False

def place_symmetric_black(grid: List[List[str]], r: int, c: int) -> None:
    n = len(grid)
    rr, cc = rotational_pair(r, c, n)
    grid[r][c] = '#'
    grid[rr][cc] = '#'

def generate_symmetric_pattern(n: int, target_black_ratio: float) -> Optional[List[List[str]]]:
    settings = current_settings()
    total = n * n
    target = int(total * target_black_ratio)
    min_len = settings["min_word_len"]

    for _ in range(settings["max_pattern_tries"]):
        g = make_empty_grid(n)
        candidates = [(r, c) for r in range(n) for c in range(n)]
        current_rng().shuffle(candidates)

        for (r, c) in candidates:
            if count_blacks(g) >= target:
                break
            if g[r][c] == '#':
                continue

            if current_rng().random() < 0.45:
                continue

            rr, cc = rotational_pair(r, c, n)
            before1, before2 = g[r][c], g[rr][cc]
            place_symmetric_black(g, r, c)

            if has_short_entries(g, min_len) or not all_white_connected(g):
                g[r][c] = before1
                g[rr][cc] = before2

        blacks = count_blacks(g)
        if abs(blacks - target) > max(6, int(0.03 * total)):
            continue
        if not all_white_connected(g):
            continue
        if has_short_entries(g, min_len):
            continue

        return g

    return None

# =========================
# Slot extraction + numbering
# =========================
def extract_slots(grid: List[List[str]]) -> List[Slot]:
    settings = current_settings()
    n = len(grid)
    slots: List[Slot] = []
    sid = 0
    min_len = settings["min_word_len"]

    # across
    for r in range(n):
        c = 0
        while c < n:
            while c < n and grid[r][c] == '#':
                c += 1
            cells: List[Cell] = []
            while c < n and grid[r][c] != '#':
                cells.append((r, c))
                c += 1
            if len(cells) >= min_len:
                slots.append(Slot(sid, "A", tuple(cells), len(cells)))
                sid += 1

    # down
    for c in range(n):
        r = 0
        while r < n:
            while r < n and grid[r][c] == '#':
                r += 1
            cells = []
            while r < n and grid[r][c] != '#':
                cells.append((r, c))
                r += 1
            if len(cells) >= min_len:
                slots.append(Slot(sid, "D", tuple(cells), len(cells)))
                sid += 1

    return slots

def compute_numbers(grid: List[List[str]]) -> Dict[Cell, int]:
    n = len(grid)
    numbers: Dict[Cell, int] = {}
    num = 1

    def is_white(r: int, c: int) -> bool:
        return grid[r][c] != '#'

    for r in range(n):
        for c in range(n):
            if not is_white(r, c):
                continue
            starts_across = (c == 0 or grid[r][c - 1] == '#') and (c + 1 < n and is_white(r, c + 1))
            starts_down = (r == 0 or grid[r - 1][c] == '#') and (r + 1 < n and is_white(r + 1, c))
            if starts_across or starts_down:
                numbers[(r, c)] = num
                num += 1
    return numbers

# =========================
# Filling (backtracking CSP)
# =========================
def slot_pattern(grid_letters: List[List[str]], slot: Slot) -> str:
    return "".join(grid_letters[r][c] if grid_letters[r][c] != '.' else '.' for r, c in slot.cells)

def can_place_word(grid_letters: List[List[str]], slot: Slot, word: str) -> bool:
    for (r, c), ch in zip(slot.cells, word):
        cur = grid_letters[r][c]
        if cur != '.' and cur != ch:
            return False
    return True

def place_word(grid_letters: List[List[str]], slot: Slot, word: str) -> List[Cell]:
    changed: List[Cell] = []
    for (r, c), ch in zip(slot.cells, word):
        if grid_letters[r][c] == '.':
            grid_letters[r][c] = ch
            changed.append((r, c))
    return changed

def undo_changes(grid_letters: List[List[str]], changed: List[Cell]) -> None:
    for r, c in changed:
        grid_letters[r][c] = '.'

def fill_grid(grid_pattern: List[List[str]], words: WordIndex) -> Optional[List[List[str]]]:
    settings = current_settings()
    n = len(grid_pattern)
    grid_letters = [['.' if grid_pattern[r][c] != '#' else '#' for c in range(n)] for r in range(n)]
    slots = extract_slots(grid_pattern)

    used: Set[str] = set()

    cell_to_slots: Dict[Cell, List[int]] = {}
    for s in slots:
        for cell in s.cells:
            cell_to_slots.setdefault(cell, []).append(s.id)
    slot_by_id = {s.id: s for s in slots}

    steps = 0
    max_steps = settings["max_fill_steps"]
    unique_only = settings["unique_words_only"]

    def choose_next_slot() -> Optional[Slot]:
        best = None
        best_count = 10**9
        for s in slots:
            pat = slot_pattern(grid_letters, s)
            if '.' not in pat:
                continue
            banned = used if unique_only else set()
            cand = words.candidates(pat, banned)
            cnt = len(cand)
            if cnt == 0:
                return s
            if cnt < best_count:
                best_count = cnt
                best = s
                if cnt <= 3:
                    break
        return best

    def dfs() -> bool:
        nonlocal steps
        steps += 1
        if steps > max_steps:
            return False

        s = choose_next_slot()
        if s is None:
            return True

        pat = slot_pattern(grid_letters, s)
        banned = used if unique_only else set()
        cands = words.candidates(pat, banned)
        if not cands:
            return False

        for w in cands:
            if not can_place_word(grid_letters, s, w):
                continue
            changed = place_word(grid_letters, s, w)
            if unique_only:
                used.add(w)

            # forward check impacted slots
            ok = True
            impacted: Set[int] = set()
            for cell in s.cells:
                for sid in cell_to_slots.get(cell, []):
                    impacted.add(sid)

            for sid in impacted:
                ss = slot_by_id[sid]
                pp = slot_pattern(grid_letters, ss)
                if '.' in pp:
                    banned2 = used if unique_only else set()
                    if len(words.candidates(pp, banned2)) == 0:
                        ok = False
                        break

            if ok and dfs():
                return True

            if unique_only:
                used.remove(w)
            undo_changes(grid_letters, changed)

        return False

    return grid_letters if dfs() else None

# =========================
# Rendering
# =========================
def load_font(size: int) -> ImageFont.ImageFont:
    settings = current_settings()
    fp = settings["font_path"]
    if fp:
        try:
            return ImageFont.truetype(fp, size=size)
        except Exception:
            print(f"[WARN] Could not load font_path: {fp}. Falling back.")
    for name in ["arial.ttf", "Arial.ttf", "DejaVuSans.ttf"]:
        try:
            return ImageFont.truetype(name, size=size)
        except Exception:
            pass
    return ImageFont.load_default()

def render_png(grid_letters: List[List[str]], numbers: Dict[Cell, int], show_letters: bool, out_path: str) -> None:
    settings = current_settings()
    n = len(grid_letters)
    cell = settings["cell_size"]
    margin = settings["margin"]
    line_w = settings["line_width"]
    border_w = settings["border_width"]

    bg = settings["background_color"]
    if bg == "transparent":
        img = Image.new("RGBA", (margin * 2 + n * cell, margin * 2 + n * cell), (0, 0, 0, 0))
    else:
        img = Image.new("RGB", (margin * 2 + n * cell, margin * 2 + n * cell), bg)
    draw = ImageDraw.Draw(img)

    num_font = load_font(settings["number_font_size"])
    let_font = load_font(settings["letter_font_size"])

    x0, y0 = margin, margin
    x1, y1 = x0 + n * cell, y0 + n * cell
    draw.rectangle([x0, y0, x1, y1], outline="black", width=border_w)

    for r in range(n):
        for c in range(n):
            x = x0 + c * cell
            y = y0 + r * cell
            v = grid_letters[r][c]

            if v == '#':
                draw.rectangle([x, y, x + cell, y + cell], fill="black")
            else:
                draw.rectangle([x, y, x + cell, y + cell], outline="black", width=line_w)

                if (r, c) in numbers:
                    draw.text((x + 3, y + 1), str(numbers[(r, c)]), fill="black", font=num_font)

                if show_letters and v != '.':
                    bb = draw.textbbox((0, 0), v, font=let_font)
                    tw = bb[2] - bb[0]
                    th = bb[3] - bb[1]
                    cx = x + (cell - tw) / 2
                    cy = y + (cell - th) / 2 - 2
                    draw.text((cx, cy), v, fill="black", font=let_font)

    dpi = settings["dpi"]
    img.save(out_path, dpi=(dpi, dpi))
    print(f"[OK] Wrote {out_path}")

def render_pdf_from_image(img_path: str, pdf_path: str) -> None:
    settings = current_settings()
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import inch

    dpi = settings["dpi"]
    with Image.open(img_path) as image:
        w_px, h_px = image.size
    w_in = w_px / dpi
    h_in = h_px / dpi
    w_pt = w_in * inch
    h_pt = h_in * inch

    c = canvas.Canvas(pdf_path, pagesize=(w_pt, h_pt))
    c.drawImage(img_path, 0, 0, width=w_pt, height=h_pt, mask="auto")
    c.showPage()
    c.save()
    print(f"[OK] Wrote {pdf_path}")

# =========================
# Main
# =========================
def generate_crossword():
    settings = current_settings()
    current_rng().seed(settings["seed"])

    n = settings["grid_size"]
    pattern = generate_symmetric_pattern(n, settings["target_black_ratio"])
    if not pattern:
        raise RuntimeError("Could not generate a valid block pattern. Try a different seed/ratio.")

    words_by_len = load_words_scored()
    windex = WordIndex(words_by_len)

    filled = fill_grid(pattern, windex)
    if not filled:
        raise RuntimeError("Could not fill grid with current word list. Use a larger/better scored word list or change seed.")

    nums = compute_numbers(pattern)

    puzzle_letters = [['#' if pattern[r][c] == '#' else '.' for c in range(n)] for r in range(n)]
    out_puzzle, out_solution = _output_paths()

    if settings["output_type"].upper() == "PNG":
        render_png(puzzle_letters, nums, show_letters=False, out_path=out_puzzle)
        render_png(filled, nums, show_letters=True, out_path=out_solution)
    else:
        with TemporaryDirectory(prefix="puzzleworks-crossword-") as tmp:
            tmp_puz = os.path.join(tmp, "puzzle.png")
            tmp_sol = os.path.join(tmp, "solution.png")
            render_png(puzzle_letters, nums, show_letters=False, out_path=tmp_puz)
            render_png(filled, nums, show_letters=True, out_path=tmp_sol)
            render_pdf_from_image(tmp_puz, out_puzzle)
            render_pdf_from_image(tmp_sol, out_solution)

    print("[DONE] Crossword puzzle + solution generated.")
