from __future__ import annotations

import random
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_rng, output_directory

# =========================
# SETTINGS
# =========================
SETTINGS = {
    "output_basename": "masyu",
    "dpi": 300,

    "rows": 10,
    "cols": 10,

    "cell_size": 150,
    "outer_margin": 60,
    "aa_scale": 3,
    "background_color": "#FFFFFF",

    "title_text": "",
    "title_gap": 40,
    "title_font_scale": 0.55,
    "font_path": None,

    "grid_color": (0, 0, 0),
    "grid_line_width": 3,
    "outer_border_width": 10,

    "circle_radius_ratio": 0.28,
    "circle_outline_width": 6,
    "black_circle_fill": (0, 0, 0),
    "white_circle_fill": (255, 255, 255),

    "solution_color": (140, 140, 140),
    "solution_width": 12,

    "random_seed": None,

    # Loop size: force big loop
    "max_loop_attempts": 50000,
    "min_loop_fraction": 0.75,     # use ~80% of grid cells or more

    # Circle placement AFTER loop
    "circle_density_on_loop": 0.22,
    "black_ratio": 0.40,
    "min_total_circles": 12,
}

Cell = Tuple[int, int]
Edge = Tuple[Cell, Cell]


# =========================
# IO / FONTS
# =========================
def get_output_dir(settings: Dict) -> Path:
    return output_directory(settings)


def load_font(font_path: Optional[str], size: int, bold: bool = False) -> ImageFont.ImageFont:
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


def draw_centered_text(d: ImageDraw.ImageDraw, x: int, y: int, text: str, font: ImageFont.ImageFont, fill):
    bb = d.textbbox((0, 0), text, font=font)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]
    d.text((x - tw / 2 - bb[0], y - th / 2 - bb[1]), text, font=font, fill=fill)


# =========================
# GRID HELPERS
# =========================
def neighbors(cell: Cell, rows: int, cols: int) -> List[Cell]:
    r, c = cell
    out = []
    if r > 0:
        out.append((r - 1, c))
    if r < rows - 1:
        out.append((r + 1, c))
    if c > 0:
        out.append((r, c - 1))
    if c < cols - 1:
        out.append((r, c + 1))
    return out


def edge(a: Cell, b: Cell) -> Edge:
    return (a, b) if a <= b else (b, a)


def direction(a: Cell, b: Cell) -> str:
    ar, ac = a
    br, bc = b
    if br == ar - 1 and bc == ac:
        return "N"
    if br == ar + 1 and bc == ac:
        return "S"
    if br == ar and bc == ac - 1:
        return "W"
    if br == ar and bc == ac + 1:
        return "E"
    raise ValueError("not adjacent")


def build_edges_from_path(path: List[Cell]) -> Set[Edge]:
    E: Set[Edge] = set()
    for i in range(len(path) - 1):
        E.add(edge(path[i], path[i + 1]))
    return E


def build_adj_from_edges(E: Set[Edge]) -> Dict[Cell, List[Cell]]:
    adj: Dict[Cell, List[Cell]] = {}
    for a, b in E:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    return adj


def cell_shape(cell: Cell, adj: Dict[Cell, List[Cell]]) -> Optional[str]:
    """
    If degree 2:
      - 'H' horizontal, 'V' vertical, 'T' turn
    Else None.
    """
    ns = adj.get(cell)
    if not ns or len(ns) != 2:
        return None
    d1 = direction(cell, ns[0])
    d2 = direction(cell, ns[1])
    if {d1, d2} == {"N", "S"}:
        return "V"
    if {d1, d2} == {"W", "E"}:
        return "H"
    return "T"


def is_single_cycle(E: Set[Edge]) -> bool:
    if not E:
        return False
    adj = build_adj_from_edges(E)
    # all used must have deg 2
    used = list(adj.keys())
    if any(len(adj[u]) != 2 for u in used):
        return False

    # connected
    start = used[0]
    seen = {start}
    stack = [start]
    while stack:
        cur = stack.pop()
        for nb in adj[cur]:
            if nb not in seen:
                seen.add(nb)
                stack.append(nb)
    return len(seen) == len(used)


def edges_to_path(E: Set[Edge]) -> List[Cell]:
    adj = build_adj_from_edges(E)
    start = next(iter(adj.keys()))
    path = [start]
    prev = None
    cur = start
    while True:
        ns = adj[cur]
        nxt = ns[0] if ns[0] != prev else ns[1]
        path.append(nxt)
        prev, cur = cur, nxt
        if cur == start:
            break
    return path


# =========================
# LOOP GENERATION (big random cycle)
# =========================
def generate_large_random_cycle(rows: int, cols: int, rng: random.Random, min_len: int, max_attempts: int) -> List[Cell]:
    """
    Self-avoiding walk that tries to close; returns cycle with start repeated.
    """
    walk_cap = min(rows * cols, int(rows * cols * 0.95))
    walk_cap = max(walk_cap, min_len + 2)

    def onward_count(nb: Cell, used: Set[Cell], start: Cell, cur_len: int) -> int:
        cnt = 0
        for x in neighbors(nb, rows, cols):
            if x == start and cur_len >= min_len:
                cnt += 1
            elif x not in used:
                cnt += 1
        return cnt

    best: Optional[List[Cell]] = None

    for _ in range(max_attempts):
        start = (rng.randrange(rows), rng.randrange(cols))
        path = [start]
        used = {start}

        while len(path) < walk_cap:
            cur = path[-1]
            nbs = neighbors(cur, rows, cols)
            rng.shuffle(nbs)
            nbs.sort(key=lambda x: onward_count(x, used, start, len(path)), reverse=True)

            moved = False
            for nb in nbs:
                if nb == start:
                    if len(path) >= min_len:
                        path.append(start)
                        return path
                    continue
                if nb in used:
                    continue
                if onward_count(nb, used, start, len(path)) == 0:
                    continue
                path.append(nb)
                used.add(nb)
                moved = True
                break

            if not moved:
                break

        if best is None or len(path) > len(best):
            best = path

    raise RuntimeError("Could not generate a large loop. Lower min_loop_fraction or increase max_loop_attempts.")


# =========================
# CIRCLE PLACEMENT (from loop geometry)
# =========================
def choose_masyu_circles_from_loop(
    adj: Dict[Cell, List[Cell]],
    rng: random.Random,
    density_on_loop: float,
    black_ratio: float,
    min_total: int,
) -> Tuple[Set[Cell], Set[Cell], int]:
    loop_cells = [c for c, ns in adj.items() if len(ns) == 2]
    loop_len = len(loop_cells)

    black_cands: List[Cell] = []
    white_cands: List[Cell] = []

    for cell in loop_cells:
        ns = adj[cell]
        n0, n1 = ns[0], ns[1]
        sh = cell_shape(cell, adj)
        if sh is None:
            continue

        if sh == "T":
            # black: turn here, straight on both adjacent cells
            if cell_shape(n0, adj) in ("H", "V") and cell_shape(n1, adj) in ("H", "V"):
                black_cands.append(cell)

        if sh in ("H", "V"):
            # white: straight here, turn on at least one adjacent cell
            if cell_shape(n0, adj) == "T" or cell_shape(n1, adj) == "T":
                white_cands.append(cell)

    density_on_loop = max(0.0, min(1.0, density_on_loop))
    target_total = max(min_total, int(round(loop_len * density_on_loop)))
    target_total = min(target_total, max(min_total, loop_len - 2))

    rng.shuffle(black_cands)
    rng.shuffle(white_cands)

    target_black = int(round(target_total * max(0.0, min(1.0, black_ratio))))
    target_white = target_total - target_black

    black: Set[Cell] = set(black_cands[:target_black])
    white: Set[Cell] = set()

    for c in white_cands:
        if len(white) >= target_white:
            break
        if c not in black:
            white.add(c)

    # top-up if short
    if len(black) + len(white) < target_total:
        pool = [c for c in (white_cands + black_cands) if c not in black and c not in white]
        rng.shuffle(pool)
        for c in pool:
            if len(black) + len(white) >= target_total:
                break
            if c in white_cands:
                white.add(c)
            else:
                black.add(c)

    return black, white, loop_len


# =========================
# CIRCLE CONSTRAINT CHECK (for fixed dots)
# =========================
def circles_satisfied(E: Set[Edge], black: Set[Cell], white: Set[Cell]) -> bool:
    adj = build_adj_from_edges(E)
    for cell in (black | white):
        if len(adj.get(cell, [])) != 2:
            return False
        sh = cell_shape(cell, adj)
        if sh is None:
            return False
        n0, n1 = adj[cell]
        s0 = cell_shape(n0, adj)
        s1 = cell_shape(n1, adj)
        if s0 is None or s1 is None:
            return False

        if cell in black:
            # black: must be a turn; neighbors must be straight
            if sh != "T":
                return False
            if s0 == "T" or s1 == "T":
                return False
        else:
            # white: must be straight; at least one neighbor must be a turn
            if sh == "T":
                return False
            if s0 != "T" and s1 != "T":
                return False
    return True


# =========================
# POST-OPTIMIZE LOOP (straighten via 2x2 flips)
# =========================
def turn_count(E: Set[Edge], protected: Set[Cell]) -> int:
    """
    Count turns in cells NOT in protected (i.e., non-circle cells).
    """
    adj = build_adj_from_edges(E)
    t = 0
    for cell, ns in adj.items():
        if len(ns) != 2:
            continue
        if cell in protected:
            continue
        if cell_shape(cell, adj) == "T":
            t += 1
    return t


def optimize_loop_with_fixed_circles(
    rows: int,
    cols: int,
    E: Set[Edge],
    black: Set[Cell],
    white: Set[Cell],
    rng: random.Random,
    iterations: int = 20000,
) -> Set[Edge]:
    """
    Try 2x2 "plaquette flips" to reduce unnecessary turns while keeping:
      - single cycle
      - fixed circle constraints satisfied
    """
    protected = set(black) | set(white)

    # Must start valid
    if not is_single_cycle(E):
        return E
    if not circles_satisfied(E, black, white):
        return E

    bestE = set(E)
    bestScore = turn_count(bestE, protected)

    # pre-list all 2x2 blocks
    blocks = [(r, c) for r in range(rows - 1) for c in range(cols - 1)]

    for _ in range(iterations):
        r, c = rng.choice(blocks)

        a = (r, c)
        b = (r, c + 1)
        d = (r + 1, c)
        e = (r + 1, c + 1)

        top = edge(a, b)
        bottom = edge(d, e)
        left = edge(a, d)
        right = edge(b, e)

        has_top = top in E
        has_bottom = bottom in E
        has_left = left in E
        has_right = right in E

        # Only flippable patterns: opposite pair present, other opposite pair absent
        if has_top and has_bottom and (not has_left) and (not has_right):
            remove = (top, bottom)
            add = (left, right)
        elif has_left and has_right and (not has_top) and (not has_bottom):
            remove = (left, right)
            add = (top, bottom)
        else:
            continue

        # Apply flip
        E2 = set(E)
        E2.remove(remove[0])
        E2.remove(remove[1])
        E2.add(add[0])
        E2.add(add[1])

        # Quick rejects
        if not is_single_cycle(E2):
            continue
        # Circle rules MUST still hold
        if not circles_satisfied(E2, black, white):
            continue

        s = turn_count(E2, protected)
        if s <= bestScore:
            E = E2
            if s < bestScore:
                bestScore = s
                bestE = set(E)

    return bestE


# =========================
# RENDER
# =========================
def render_cell_masyu(
    settings: Dict,
    black: Set[Cell],
    white: Set[Cell],
    path: Optional[List[Cell]],
    show_solution: bool,
) -> Image.Image:
    rows = int(settings["rows"])
    cols = int(settings["cols"])
    cs = int(settings["cell_size"])
    margin = int(settings["outer_margin"])
    aa = max(1, int(settings.get("aa_scale", 1)))

    bg = settings.get("background_color", "#FFFFFF")
    grid_color = tuple(settings["grid_color"])
    grid_w = int(settings["grid_line_width"]) * aa
    outer_w = int(settings["outer_border_width"]) * aa

    circle_r = int(cs * float(settings["circle_radius_ratio"])) * aa
    circle_ow = int(settings["circle_outline_width"]) * aa

    sol_color = tuple(settings["solution_color"])
    sol_w = int(settings["solution_width"]) * aa

    title_text = settings.get("title_text", "")
    title_gap = int(settings.get("title_gap", 0))
    title_h = 0
    if title_text:
        title_h = int(cs * 0.9) + title_gap

    csS = cs * aa
    marginS = margin * aa
    title_hS = title_h * aa

    W = margin * 2 + cols * cs
    H = margin * 2 + rows * cs + title_h
    WS = W * aa
    HS = H * aa

    img = Image.new("RGB", (WS, HS), bg)
    d = ImageDraw.Draw(img)

    y0 = marginS
    if title_text:
        font = load_font(settings.get("font_path"), int(cs * float(settings.get("title_font_scale", 0.55))) * aa, bold=True)
        draw_centered_text(d, WS // 2, y0 + int(csS * 0.45), title_text, font, grid_color)
        y0 += title_hS

    gx0 = marginS
    gy0 = y0

    if show_solution and path and len(path) >= 2:
        pts = []
        for (rr, cc) in path:
            cx = gx0 + cc * csS + csS // 2
            cy = gy0 + rr * csS + csS // 2
            pts.append((cx, cy))
        d.line(pts, fill=sol_color, width=sol_w, joint="curve")

    for c in range(cols + 1):
        x = gx0 + c * csS
        w = outer_w if (c == 0 or c == cols) else grid_w
        d.line([(x, gy0), (x, gy0 + rows * csS)], fill=grid_color, width=w)

    for r in range(rows + 1):
        y = gy0 + r * csS
        w = outer_w if (r == 0 or r == rows) else grid_w
        d.line([(gx0, y), (gx0 + cols * csS, y)], fill=grid_color, width=w)

    def cell_center(cell: Cell) -> Tuple[int, int]:
        rr, cc = cell
        return (gx0 + cc * csS + csS // 2, gy0 + rr * csS + csS // 2)

    for cell in sorted(black):
        cx, cy = cell_center(cell)
        d.ellipse([cx - circle_r, cy - circle_r, cx + circle_r, cy + circle_r],
                  fill=settings["black_circle_fill"],
                  outline=settings["black_circle_fill"],
                  width=circle_ow)

    for cell in sorted(white):
        cx, cy = cell_center(cell)
        d.ellipse([cx - circle_r, cy - circle_r, cx + circle_r, cy + circle_r],
                  fill=settings["white_circle_fill"],
                  outline=settings["black_circle_fill"],
                  width=circle_ow)

    if aa != 1:
        img = img.resize((W, H), resample=Image.Resampling.LANCZOS)

    return img


# =========================
# MAIN
# =========================
def generate_masyu(settings: Dict = SETTINGS):
    rows = int(settings["rows"])
    cols = int(settings["cols"])

    seed = settings.get("random_seed")
    if seed is None:
        seed = current_rng().randrange(1, 2_000_000_000)
        settings["random_seed"] = seed
    rng = random.Random(seed)

    min_len = max(int(rows * cols * float(settings.get("min_loop_fraction", 0.80))), 12)

    # 1) big loop
    path0 = generate_large_random_cycle(
        rows=rows,
        cols=cols,
        rng=rng,
        min_len=min_len,
        max_attempts=int(settings.get("max_loop_attempts", 12000)),
    )
    E0 = build_edges_from_path(path0)
    adj0 = build_adj_from_edges(E0)

    # 2) circles based on loop
    black, white, loop_len = choose_masyu_circles_from_loop(
        adj=adj0,
        rng=rng,
        density_on_loop=float(settings.get("circle_density_on_loop", 0.22)),
        black_ratio=float(settings.get("black_ratio", 0.40)),
        min_total=int(settings.get("min_total_circles", 12)),
    )

    # 3) “straighten” loop while keeping dots fixed
    E_best = optimize_loop_with_fixed_circles(
        rows=rows,
        cols=cols,
        E=E0,
        black=black,
        white=white,
        rng=rng,
        iterations=25000,  # hardcoded; increase if you want even straighter
    )
    path_best = edges_to_path(E_best)

    puzzle = render_cell_masyu(settings, black, white, path=None, show_solution=False)
    key = render_cell_masyu(settings, black, white, path=path_best, show_solution=True)

    out_dir = get_output_dir(settings)
    out_dir.mkdir(parents=True, exist_ok=True)

    base = settings["output_basename"]
    puzzle_path = out_dir / f"{base}.png"
    key_path = out_dir / f"{base}_key.png"

    puzzle.save(puzzle_path, dpi=(settings["dpi"], settings["dpi"]))
    key.save(key_path, dpi=(settings["dpi"], settings["dpi"]))

    protected = set(black) | set(white)
    print(f"Saved:\n- {puzzle_path}\n- {key_path}")
    print(f"Seed: {settings['random_seed']}")
    print(f"Loop cells: {loop_len} / {rows*cols} ({loop_len/(rows*cols):.0%})")
    print(f"Circles: {len(black)} black, {len(white)} white (total {len(black)+len(white)})")
    print(f"Turns (non-circle cells) after straighten: {turn_count(E_best, protected)}")
