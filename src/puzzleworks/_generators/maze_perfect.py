from __future__ import annotations

import random
import re
import base64
from pathlib import Path
from collections import deque
from io import BytesIO
from typing import Dict, List, Optional, Set, Tuple, Union

from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_settings, output_directory

ColorSpec = Union[str, Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int, int], None]
Cell = Tuple[int, int]

# =========================
# SETTINGS (your defaults)
# =========================
SETTINGS = {
    # ---------- Output ----------
    "width_px": 2000,
    "height_px": 2000,
    "dpi": 300,
    "output_basename": "maze",
    "output_type": "HTML",

    # ---------- Background ----------
    "background_color": "#ffffff",

    # ---------- Grid ----------
    "cell_px": 40,          # None = auto / larger number equals simpler maze - 40 is default
    "margin_px": 60,

    # ---------- Maze style ----------
    # 0.0 = straighter corridors, 1.0 = twistier
    "maze_density": 0.3,   # 0.0–1.0
    "seed": None,           # None = random each run

    # ---------- Generator ----------
    # "dfs"  = backtracker (tends to long corridors)
    # "prim" = tunable Prim (more dead ends / decision points)
    "generator": "dfs",     # "dfs" or "prim"

    # Prim "bushiness" control (only used when generator="prim")
    # 0.20 = long corridors, fewer branches (DFS-ish)
    # 0.45–0.60 = classic printable maze (recommended range)
    # 0.65 = easier, more obvious branching (kids maze feel)
    # 0.80+ = very bushy / many dead ends (harder, more cul-de-sacs)
    "prim_branching": 0.25,  # 0.0–1.0

    # ---------- Shape ----------
    # "rect", "circle", "triangle", "mask"
    # for mask play with cell_ps (smaller equals more details) and Mask edge detail controls
    "shape": "circle",
    "circle_radius_frac": 0.95,
    "triangle_inset_frac": 0.08,

    # ---------- Rendering ----------
    "wall_thickness": 6,
    "solution_thickness": 10,
    "wall_color": "black",
    "solution_color": "#777777",

    # Start/Finish markers
    "show_start_end_markers": True,
    "start_color": "#666666",
    "finish_color": "#666666",
    "marker_radius_scale": 0.42,
    "marker_outline_width": 3,

    # ---------- Openings to the outside ----------
    "open_outer_walls": True,

    # ---------- Legend / Key ----------
    "show_legend": True,
    "legend_height_px": None,     # None = auto based on cell size
    "legend_font_size_px": 36,    # bigger legend font

    # ---------- Mask Shape ----------
    # Use when shape="mask". Provide a black/white (or grayscale) image.
    # Convention: DARK pixels are "inside". Adjust threshold as needed.
    "mask_path": None,
    "mask_threshold": 140,        # 0..255; higher includes more pixels
    "mask_invert": False,         # True => LIGHT pixels are inside
    "mask_preserve_aspect": False,

    # Mask edge detail controls (supersampling per cell)
    "mask_samples": 5,            # 1, 3, 5, 7... points per axis (5 => 25 samples per cell)
    "mask_coverage": 0.55,        # fraction of samples that must be inside for the cell to count (0..1)
}

# =========================
# DIRECTIONS
# =========================
N, E, S, W = 0, 1, 2, 3
DIRS = (N, E, S, W)
DX = {N: 0, E: 1, S: 0, W: -1}
DY = {N: -1, E: 0, S: 1, W: 0}

# =========================
# HELPERS
# =========================
def clamp_float(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def output_path(filename: str) -> str:
    settings = current_settings()
    return str(output_directory(settings) / filename)


def parse_color(spec: ColorSpec) -> Tuple[Tuple[int, int, int, int], bool]:
    if spec is None:
        return (0, 0, 0, 0), True

    if isinstance(spec, tuple):
        if len(spec) == 3:
            r, g, b = spec
            return (int(r), int(g), int(b), 255), False
        if len(spec) == 4:
            r, g, b, a = spec
            a = int(a)
            return (int(r), int(g), int(b), a), (a == 0)
        raise ValueError(f"Unsupported tuple color: {spec}")

    if isinstance(spec, str):
        s = spec.strip().lower()
        if s in ("transparent", "none", "clear"):
            return (0, 0, 0, 0), True

        if re.fullmatch(r"#([0-9a-f]{3})", s):
            r, g, b = (int(ch * 2, 16) for ch in s[1:])
            return (r, g, b, 255), False

        if re.fullmatch(r"#([0-9a-f]{6})", s):
            r = int(s[1:3], 16)
            g = int(s[3:5], 16)
            b = int(s[5:7], 16)
            return (r, g, b, 255), False

        tmp = Image.new("RGBA", (1, 1), s)
        px = tmp.getpixel((0, 0))
        return px, (px[3] == 0)

    raise ValueError(f"Unsupported color: {spec!r}")


def _load_font(size_px: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size_px)
    except Exception:
        try:
            return ImageFont.truetype("arial.ttf", size_px)
        except Exception:
            return ImageFont.load_default()

# =========================
# GRID GEOMETRY
# =========================
def compute_grid() -> Tuple[int, int, int, int, int]:
    settings = current_settings()
    width_px = int(settings.get("width_px", 2200))
    height_px = int(settings.get("height_px", 2200))
    margin_px = int(settings.get("margin_px", 60))
    cell_px = settings.get("cell_px", None)

    usable_w = width_px - 2 * margin_px
    usable_h = height_px - 2 * margin_px
    if usable_w <= 0 or usable_h <= 0:
        raise ValueError("Margins too large for the requested image size.")

    if cell_px is None:
        cell_px = max(12, min(42, max(usable_w, usable_h) // 90))
    else:
        cell_px = int(cell_px)

    grid_w = max(10, usable_w // cell_px)
    grid_h = max(10, usable_h // cell_px)
    return grid_w, grid_h, cell_px, width_px, height_px


def cell_rect(cell_px: int, x: int, y: int) -> Tuple[int, int, int, int]:
    settings = current_settings()
    margin_px = int(settings.get("margin_px", 60))
    x0 = margin_px + x * cell_px
    y0 = margin_px + y * cell_px
    return x0, y0, x0 + cell_px, y0 + cell_px


def cell_center(cell_px: int, x: int, y: int) -> Tuple[int, int]:
    x0, y0, x1, y1 = cell_rect(cell_px, x, y)
    return (x0 + x1) // 2, (y0 + y1) // 2

# =========================
# SHAPE CELL SETS
# =========================
def _resample_lanczos():
    return getattr(getattr(Image, "Resampling", Image), "LANCZOS", getattr(Image, "LANCZOS", 1))


def shape_cells_from_mask(w: int, h: int, cell_px: int, width_px: int, height_px: int) -> Set[Cell]:
    settings = current_settings()
    mask_path = settings.get("mask_path", None)
    if not mask_path or not str(mask_path).strip():
        raise ValueError("SETTINGS['mask_path'] must be set when shape='mask'.")

    with Image.open(mask_path) as source:
        mask = source.convert("L")

    margin_px = int(settings.get("margin_px", 60))
    usable_w = width_px - 2 * margin_px
    usable_h = height_px - 2 * margin_px
    if usable_w <= 0 or usable_h <= 0:
        raise ValueError("Margins too large for the requested image size.")

    threshold = int(settings.get("mask_threshold", 140))
    invert = bool(settings.get("mask_invert", False))
    if settings["mask_preserve_aspect"]:
        scale = min(usable_w / mask.width, usable_h / mask.height)
        size = (max(1, round(mask.width * scale)), max(1, round(mask.height * scale)))
        resized = mask.resize(size, resample=_resample_lanczos())
        mask = Image.new("L", (usable_w, usable_h), 0 if invert else 255)
        mask.paste(resized, ((usable_w - size[0]) // 2, (usable_h - size[1]) // 2))
    else:
        mask = mask.resize((usable_w, usable_h), resample=_resample_lanczos())

    samples = int(settings.get("mask_samples", 5))
    samples = max(1, samples)
    coverage = float(settings.get("mask_coverage", 0.55))
    coverage = max(0.0, min(1.0, coverage))

    cells: Set[Cell] = set()
    for y in range(h):
        for x in range(w):
            x0, y0, x1, y1 = cell_rect(cell_px, x, y)
            inside_count = 0
            total = samples * samples
            for j in range(samples):
                for i in range(samples):
                    px = x0 + (i + 0.5) * (cell_px / samples)
                    py = y0 + (j + 0.5) * (cell_px / samples)
                    mx = int(px - margin_px)
                    my = int(py - margin_px)
                    if 0 <= mx < usable_w and 0 <= my < usable_h:
                        v = mask.getpixel((mx, my))
                        inside = (v < threshold) if not invert else (v > threshold)
                        if inside:
                            inside_count += 1
            if (inside_count / total) >= coverage:
                cells.add((x, y))

    if not cells:
        raise ValueError("Mask produced 0 cells. Check mask_path / threshold / invert / margins / sizing.")
    return cells


def shape_cells(w: int, h: int, cell_px: int, width_px: int, height_px: int) -> Set[Cell]:
    settings = current_settings()
    shape = str(settings.get("shape", "rect")).strip().lower()
    cells: Set[Cell] = set()

    margin_px = int(settings.get("margin_px", 60))
    ux0, uy0 = margin_px, margin_px
    ux1, uy1 = width_px - margin_px, height_px - margin_px
    ucx, ucy = (ux0 + ux1) / 2.0, (uy0 + uy1) / 2.0

    if shape == "mask":
        return shape_cells_from_mask(w, h, cell_px, width_px, height_px)

    if shape == "rect":
        for y in range(h):
            for x in range(w):
                cells.add((x, y))
        return cells

    if shape == "circle":
        r_frac = float(settings.get("circle_radius_frac", 0.95))
        radius = r_frac * (min(ux1 - ux0, uy1 - uy0) / 2.0)
        r2 = radius * radius
        for y in range(h):
            for x in range(w):
                cx, cy = cell_center(cell_px, x, y)
                dx = (cx - ucx)
                dy = (cy - ucy)
                if (dx * dx + dy * dy) <= r2:
                    cells.add((x, y))
        return cells

    if shape == "triangle":
        inset_frac = float(settings.get("triangle_inset_frac", 0.08))
        inset_x = inset_frac * (ux1 - ux0)
        inset_y = inset_frac * (uy1 - uy0)
        A = (ucx, uy0 + inset_y)
        B = (ux0 + inset_x, uy1 - inset_y)
        C = (ux1 - inset_x, uy1 - inset_y)

        def area(p, q, r):
            return abs((p[0] * (q[1] - r[1]) + q[0] * (r[1] - p[1]) + r[0] * (p[1] - q[1])) / 2.0)

        tri_area = area(A, B, C)

        def inside_triangle(P):
            a1 = area(P, B, C)
            a2 = area(A, P, C)
            a3 = area(A, B, P)
            return abs((a1 + a2 + a3) - tri_area) < 1e-3

        for y in range(h):
            for x in range(w):
                P = cell_center(cell_px, x, y)
                if inside_triangle((float(P[0]), float(P[1]))):
                    cells.add((x, y))
        return cells

    raise ValueError(f"Unknown shape: {shape}")

# =========================
# GRAPH + PERFECT MAZE ON IRREGULAR CELLS
# =========================
def neighbors_4(cell: Cell) -> List[Cell]:
    x, y = cell
    return [(x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y)]


def build_adjacency(cells: Set[Cell]) -> Dict[Cell, List[Cell]]:
    adj: Dict[Cell, List[Cell]] = {}
    for c in cells:
        adj[c] = [nb for nb in neighbors_4(c) if nb in cells]
    return adj


def boundary_cells(cells: Set[Cell], adj: Dict[Cell, List[Cell]]) -> List[Cell]:
    return [c for c in cells if len(adj[c]) < 4]


def keep_largest_connected_component(cells: Set[Cell], adj: Dict[Cell, List[Cell]]) -> Set[Cell]:
    if not cells:
        return cells
    seen: Set[Cell] = set()
    components: List[List[Cell]] = []
    for c in cells:
        if c in seen:
            continue
        q = deque([c])
        seen.add(c)
        comp = [c]
        while q:
            cur = q.popleft()
            for nb in adj.get(cur, []):
                if nb not in seen:
                    seen.add(nb)
                    q.append(nb)
                    comp.append(nb)
        components.append(comp)
    if len(components) <= 1:
        return cells
    components.sort(key=len, reverse=True)
    return set(components[0])


def generate_perfect_maze_graph(rng: random.Random, adj: Dict[Cell, List[Cell]]) -> Dict[Cell, Set[Cell]]:
    settings = current_settings()
    if not adj:
        raise ValueError("No cells available in shape.")

    gen = str(settings.get("generator", "dfs")).strip().lower()
    density = clamp_float(float(settings.get("maze_density", 0.45)), 0.0, 1.0)
    prim_branching = clamp_float(float(settings.get("prim_branching", 0.25)), 0.0, 1.0)

    passages: Dict[Cell, Set[Cell]] = {c: set() for c in adj.keys()}

    def weighted_index(weights: List[float]) -> int:
        total = sum(weights)
        r = rng.random() * total
        acc = 0.0
        for i, wgt in enumerate(weights):
            acc += wgt
            if r <= acc:
                return i
        return len(weights) - 1

    if gen == "dfs":
        start = rng.choice(list(adj.keys()))
        visited: Set[Cell] = {start}
        stack: List[Cell] = [start]
        straight_bias = 1.0 - density
        prev_dir: Dict[Cell, Optional[Tuple[int, int]]] = {start: None}
        while stack:
            cur = stack[-1]
            options = [nb for nb in adj[cur] if nb not in visited]
            if not options:
                stack.pop()
                continue
            pdir = prev_dir.get(cur)
            weights: List[float] = []
            for nb in options:
                dx, dy = nb[0] - cur[0], nb[1] - cur[1]
                wgt = 1.0
                if pdir is not None and (dx, dy) == pdir:
                    wgt += 3.0 * straight_bias
                weights.append(wgt)
            chosen = options[weighted_index(weights)]
            passages[cur].add(chosen)
            passages[chosen].add(cur)
            visited.add(chosen)
            prev_dir[chosen] = (chosen[0] - cur[0], chosen[1] - cur[1])
            stack.append(chosen)
        return passages

    start = rng.choice(list(adj.keys()))
    in_maze: Set[Cell] = {start}
    frontier: List[Tuple[Cell, Cell, Optional[Tuple[int, int]]]] = []

    def add_frontier(from_cell: Cell, prev_dir: Optional[Tuple[int, int]]) -> None:
        for nb in adj[from_cell]:
            if nb not in in_maze:
                frontier.append((from_cell, nb, prev_dir))

    add_frontier(start, None)
    last_added = start
    while frontier:
        if rng.random() < prim_branching:
            candidates = frontier
        else:
            candidates = [f for f in frontier if f[0] == last_added] or frontier

        weights: List[float] = []
        for (frm, to, prev_dir) in candidates:
            dx, dy = to[0] - frm[0], to[1] - frm[1]
            wgt = 1.0
            if prev_dir is not None:
                if (dx, dy) == prev_dir:
                    wgt += 3.0 * (1.0 - density)
                else:
                    wgt += 2.0 * density
            weights.append(wgt)

        chosen_edge = candidates[weighted_index(weights)]
        frontier.remove(chosen_edge)
        frm, to, _prev_dir = chosen_edge
        if to in in_maze:
            continue
        passages[frm].add(to)
        passages[to].add(frm)
        in_maze.add(to)
        prev_dir_to = (to[0] - frm[0], to[1] - frm[1])
        last_added = to
        add_frontier(to, prev_dir_to)
    return passages

# =========================
# PICK START/FINISH + OUTER OPEN WALL SIDE
# =========================
def pick_start_finish_lr_graph(
    rng: random.Random,
    cells: Set[Cell],
    adj: Dict[Cell, List[Cell]],
) -> Tuple[Cell, Cell, int, int]:
    b = boundary_cells(cells, adj)
    pool = b if b else list(cells)
    min_x = min(c[0] for c in pool)
    max_x = max(c[0] for c in pool)
    left = [c for c in pool if c[0] == min_x]
    right = [c for c in pool if c[0] == max_x]
    start = rng.choice(left)
    finish = rng.choice(right)
    if start == finish:
        finish = rng.choice([c for c in pool if c != start])

    def outward_dirs(cell: Cell) -> List[int]:
        out = []
        for d in DIRS:
            nb = (cell[0] + DX[d], cell[1] + DY[d])
            if nb not in cells:
                out.append(d)
        return out

    s_out = outward_dirs(start)
    f_out = outward_dirs(finish)
    start_open_dir = W if W in s_out else (s_out[0] if s_out else W)
    finish_open_dir = E if E in f_out else (f_out[0] if f_out else E)
    return start, finish, start_open_dir, finish_open_dir

# =========================
# SOLVE BFS ON PASSAGES
# =========================
def solve_bfs_graph(passages: Dict[Cell, Set[Cell]], start: Cell, goal: Cell) -> List[Cell]:
    q = deque([start])
    prev: Dict[Cell, Optional[Cell]] = {start: None}
    while q:
        cur = q.popleft()
        if cur == goal:
            break
        for nb in passages[cur]:
            if nb not in prev:
                prev[nb] = cur
                q.append(nb)
    if goal not in prev:
        return []
    path: List[Cell] = []
    cur: Optional[Cell] = goal
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    path.reverse()
    return path

# =========================
# DRAW MARKERS + LEGEND
# =========================
def draw_marker(draw: ImageDraw.ImageDraw, cell_px: int, pos: Cell, fill_color: ColorSpec, shape: str) -> None:
    settings = current_settings()
    fill_rgba, _ = parse_color(fill_color)
    cx, cy = cell_center(cell_px, pos[0], pos[1])
    rscale = float(settings.get("marker_radius_scale", 0.42))
    r = max(6, int(cell_px * rscale))
    outline_w = max(1, int(settings.get("marker_outline_width", 3)))
    outline = (0, 0, 0, 255)
    if shape == "square":
        draw.rectangle((cx - r, cy - r, cx + r, cy + r), fill=fill_rgba, outline=outline, width=outline_w)
    else:
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill_rgba, outline=outline, width=outline_w)


def draw_legend(img: Image.Image, maze_height_px: int, cell_px: int, mode: str) -> None:
    settings = current_settings()
    if not bool(settings.get("show_legend", True)):
        return
    d = ImageDraw.Draw(img)
    font_size = settings.get("legend_font_size_px", None)
    if font_size is None:
        font_size = max(22, int(cell_px * 0.85))
    else:
        font_size = int(font_size)
    font = _load_font(font_size)

    start_fill = parse_color(settings.get("start_color", "#666666"))[0]
    finish_fill = parse_color(settings.get("finish_color", "#666666"))[0]
    start_fill = start_fill if mode == "RGBA" else start_fill[:3]
    finish_fill = finish_fill if mode == "RGBA" else finish_fill[:3]
    outline = (0, 0, 0, 255) if mode == "RGBA" else (0, 0, 0)

    width_px = img.size[0]
    legend_h = img.size[1] - maze_height_px
    y0 = maze_height_px
    cy = y0 + legend_h // 2
    r = max(12, int(cell_px * 0.48))
    outline_w = max(1, int(settings.get("marker_outline_width", 3)))
    label1 = "Start"
    label2 = "Finish"

    def text_w(s: str) -> int:
        bbox = d.textbbox((0, 0), s, font=font)
        return bbox[2] - bbox[0]

    pad_sym_text = max(12, int(cell_px * 0.4))
    pad_items = max(50, int(cell_px * 1.4))
    item1_w = (2 * r) + pad_sym_text + text_w(label1)
    item2_w = (2 * r) + pad_sym_text + text_w(label2)
    total_w = item1_w + pad_items + item2_w
    x = (width_px - total_w) // 2

    d.ellipse((x, cy - r, x + 2 * r, cy + r), fill=start_fill, outline=outline, width=outline_w)
    d.text((x + 2 * r + pad_sym_text, cy - font_size // 2), label1, fill=outline, font=font)

    x2 = x + item1_w + pad_items
    d.rectangle((x2, cy - r, x2 + 2 * r, cy + r), fill=finish_fill, outline=outline, width=outline_w)
    d.text((x2 + 2 * r + pad_sym_text, cy - font_size // 2), label2, fill=outline, font=font)

# =========================
# RENDER
# =========================
def build_maze_image(
    cells: Set[Cell],
    passages: Dict[Cell, Set[Cell]],
    start: Cell,
    finish: Cell,
    start_open_dir: int,
    finish_open_dir: int,
    solution: Optional[List[Cell]],
    include_legend: bool,
) -> Image.Image:
    settings = current_settings()
    _gw, _gh, cell_px, width_px, height_px = compute_grid()
    bg_rgba, bg_trans = parse_color(settings.get("background_color", "white"))
    mode = "RGBA" if (bg_trans or bg_rgba[3] < 255) else "RGB"
    bg = bg_rgba if mode == "RGBA" else bg_rgba[:3]

    legend_h = 0
    if include_legend and bool(settings.get("show_legend", True)):
        legend_h = settings.get("legend_height_px", None)
        if legend_h is None:
            legend_h = max(120, int(cell_px * 2.6))
        else:
            legend_h = int(legend_h)

    canvas_h = height_px + legend_h
    img = Image.new(mode, (width_px, canvas_h), bg)
    d = ImageDraw.Draw(img)

    wall_thick = int(settings.get("wall_thickness", 6))
    wall_col = parse_color(settings.get("wall_color", "black"))[0]
    wall_color = wall_col if mode == "RGBA" else wall_col[:3]

    def has_passage(a: Cell, b: Cell) -> bool:
        return b in passages.get(a, set())

    open_outer = bool(settings.get("open_outer_walls", True))

    def should_skip_outer_wall(cell: Cell, side: int) -> bool:
        if not open_outer:
            return False
        return (cell == start and side == start_open_dir) or (cell == finish and side == finish_open_dir)

    for (x, y) in cells:
        x0, y0, x1, y1 = cell_rect(cell_px, x, y)
        for side, line in (
            (N, (x0, y0, x1, y0)),
            (W, (x0, y0, x0, y1)),
            (S, (x0, y1, x1, y1)),
            (E, (x1, y0, x1, y1)),
        ):
            nb = (x + DX[side], y + DY[side])
            if not should_skip_outer_wall((x, y), side):
                if (nb not in cells) or (not has_passage((x, y), nb)):
                    d.line(line, fill=wall_color, width=wall_thick)

    if solution:
        pts = [cell_center(cell_px, x, y) for (x, y) in solution]
        sol_thick = int(settings.get("solution_thickness", 10))
        sol_rgba = parse_color(settings.get("solution_color", "#777777"))[0]
        sol_color = sol_rgba if mode == "RGBA" else sol_rgba[:3]
        d.line(pts, fill=sol_color, width=sol_thick)

    if bool(settings.get("show_start_end_markers", True)):
        draw_marker(d, cell_px, start, settings.get("start_color", "#666666"), "circle")
        draw_marker(d, cell_px, finish, settings.get("finish_color", "#666666"), "square")

    if include_legend and legend_h > 0:
        draw_legend(img, maze_height_px=height_px, cell_px=cell_px, mode=mode)
    return img


def render_png(
    cells: Set[Cell],
    passages: Dict[Cell, Set[Cell]],
    start: Cell,
    finish: Cell,
    start_open_dir: int,
    finish_open_dir: int,
    solution: Optional[List[Cell]],
    filename: str,
) -> None:
    settings = current_settings()
    dpi = int(settings.get("dpi", 300))
    img = build_maze_image(cells, passages, start, finish, start_open_dir, finish_open_dir, solution, include_legend=True)
    img.save(output_path(filename), dpi=(dpi, dpi))


def image_to_base64(img: Image.Image) -> str:
    buf = BytesIO()
    save_img = img.convert("RGB") if img.mode == "RGBA" else img
    save_img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def build_solution_points(solution: List[Cell], cell_px: int) -> List[Tuple[float, float]]:
    return [(float(cell_center(cell_px, x, y)[0]), float(cell_center(cell_px, x, y)[1])) for x, y in solution]


def render_html(
    cells: Set[Cell],
    passages: Dict[Cell, Set[Cell]],
    start: Cell,
    finish: Cell,
    start_open_dir: int,
    finish_open_dir: int,
    solution: List[Cell],
    filename: str,
) -> None:
    _gw, _gh, cell_px, width_px, height_px = compute_grid()
    maze_img = build_maze_image(cells, passages, start, finish, start_open_dir, finish_open_dir, solution=None, include_legend=False)
    maze_b64 = image_to_base64(maze_img)
    solution_points = build_solution_points(solution, cell_px)
    solution_points_js = ", ".join(f"[{x:.1f}, {y:.1f}]" for x, y in solution_points)
    wrap_width = max(240, round(width_px * (600 / height_px)))

    html = f"""<!DOCTYPE html>
<html lang=\"en\">
<head>
<meta charset=\"UTF-8\" />
<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />
<title>Interactive Maze</title>

</head>
<body>

<!-- Maze -->
<style>
  * {{ box-sizing: border-box; }}
  .page {{
    max-width: 1100px;
    background: #ececec;
    margin: 0 auto;
    color: #222;
    padding: 12px 12px 16px;
    text-align: center;
  }}
  .controls {{
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 8px;
    margin: 0 0 12px;
  }}
  button {{
    appearance: none;
    border: 0;
    background: #222;
    color: #fff;
    padding: 7px 11px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }}
  button.secondary {{
    background: #666;
  }}
  button:hover {{
    opacity: 0.92;
  }}
  .maze-wrap {{
    position: relative;
    width: min(100%, {wrap_width}px);
    margin: 0 auto;
    aspect-ratio: {width_px} / {height_px};
    background: #dcdcdc;
    border-radius: 12px;
    overflow: hidden;
    box-shadow: 0 10px 30px rgba(0,0,0,0.10);
    touch-action: none;
  }}
  .maze-wrap img,
  .maze-wrap canvas {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    display: block;
  }}
  #mazeImage {{
    user-select: none;
    -webkit-user-drag: none;
    pointer-events: none;
  }}
  #solutionCanvas,
  #drawCanvas {{
    background: transparent;
  }}
  #solutionCanvas {{
    opacity: 0;
    transition: opacity 0.2s ease;
    pointer-events: none;
  }}
  #solutionCanvas.show {{
    opacity: 1;
  }}
</style>
  <div class=\"page\">
<div class=\"controls\">
      <button id=\"clearDrawing\" class=\"secondary\">Clear</button>
      <button id=\"toggleSolution\">Show Solved</button>
    </div>
<div class=\"maze-wrap\" id=\"mazeWrap\">
      <img id=\"mazeImage\" alt=\"Maze\" src=\"data:image/png;base64,{maze_b64}\">
      <canvas id=\"solutionCanvas\"></canvas>
      <canvas id=\"drawCanvas\"></canvas>
    </div>
  </div>

<script>
(() => {{
  const ORIGINAL_WIDTH = {width_px};
  const ORIGINAL_HEIGHT = {height_px};
  const solutionPoints = [{solution_points_js}];

  const mazeWrap = document.getElementById('mazeWrap');
  const mazeImage = document.getElementById('mazeImage');
  const solutionCanvas = document.getElementById('solutionCanvas');
  const drawCanvas = document.getElementById('drawCanvas');
  const toggleSolutionBtn = document.getElementById('toggleSolution');
  const clearDrawingBtn = document.getElementById('clearDrawing');
  const statusEl = document.getElementById('status');

  const solutionCtx = solutionCanvas.getContext('2d');
  const drawCtx = drawCanvas.getContext('2d');

  const maskCanvas = document.createElement('canvas');
  const maskCtx = maskCanvas.getContext('2d', {{ willReadFrequently: true }});

  const startPoint = solutionPoints[0];
  const finishPoint = solutionPoints[solutionPoints.length - 1];

  const DRAW_COLOR = 'rgba(220, 53, 69, 0.92)';
  const DRAW_WIDTH = 12;
  const SOLUTION_COLOR = 'rgba(30, 144, 255, 0.85)';
  const SOLUTION_WIDTH = 10;
  const START_HIT_RADIUS = 28;
  const FINISH_HIT_RADIUS = 28;
  const COLLISION_RADIUS = 2;
  const LUMA_THRESHOLD = 120;
  const START_SAFE_RADIUS = 26;
  const FINISH_SAFE_RADIUS = 22;

  let drawing = false;
  let pathStarted = false;
  let finished = false;
  let lastPoint = null;
  let solutionVisible = false;

  function setStatus(message) {{
    if (statusEl) statusEl.textContent = message;
  }}

  function resizeCanvases() {{
    [solutionCanvas, drawCanvas, maskCanvas].forEach((canvas) => {{
      canvas.width = ORIGINAL_WIDTH;
      canvas.height = ORIGINAL_HEIGHT;
    }});
    redrawAll();
  }}

  function redrawAll() {{
    renderMask();
    renderSolution();
    clearDrawingSurface();
  }}

  function renderMask() {{
    maskCtx.clearRect(0, 0, ORIGINAL_WIDTH, ORIGINAL_HEIGHT);
    maskCtx.drawImage(mazeImage, 0, 0, ORIGINAL_WIDTH, ORIGINAL_HEIGHT);
  }}

  function renderSolution() {{
    solutionCtx.clearRect(0, 0, ORIGINAL_WIDTH, ORIGINAL_HEIGHT);
    solutionCtx.lineCap = 'round';
    solutionCtx.lineJoin = 'round';
    solutionCtx.strokeStyle = SOLUTION_COLOR;
    solutionCtx.lineWidth = SOLUTION_WIDTH;
    solutionCtx.beginPath();
    solutionPoints.forEach(([x, y], index) => {{
      if (index === 0) solutionCtx.moveTo(x, y);
      else solutionCtx.lineTo(x, y);
    }});
    solutionCtx.stroke();
  }}

  function clearDrawingSurface() {{
    drawCtx.clearRect(0, 0, ORIGINAL_WIDTH, ORIGINAL_HEIGHT);
    drawCtx.lineCap = 'round';
    drawCtx.lineJoin = 'round';
    drawCtx.strokeStyle = DRAW_COLOR;
    drawCtx.lineWidth = DRAW_WIDTH;
  }}

  function getCanvasPoint(event) {{
    const rect = drawCanvas.getBoundingClientRect();
    const clientX = event.clientX ?? (event.touches && event.touches[0] && event.touches[0].clientX);
    const clientY = event.clientY ?? (event.touches && event.touches[0] && event.touches[0].clientY);
    return {{
      x: (clientX - rect.left) * (ORIGINAL_WIDTH / rect.width),
      y: (clientY - rect.top) * (ORIGINAL_HEIGHT / rect.height),
    }};
  }}

  function distance(a, b) {{
    const dx = a.x - b.x;
    const dy = a.y - b.y;
    return Math.hypot(dx, dy);
  }}

  function isNear(point, target, radius) {{
    return Math.hypot(point.x - target[0], point.y - target[1]) <= radius;
  }}

  function getLumaAt(x, y) {{
    const ix = Math.max(0, Math.min(ORIGINAL_WIDTH - 1, Math.round(x)));
    const iy = Math.max(0, Math.min(ORIGINAL_HEIGHT - 1, Math.round(y)));
    const pixel = maskCtx.getImageData(ix, iy, 1, 1).data;
    return 0.2126 * pixel[0] + 0.7152 * pixel[1] + 0.0722 * pixel[2];
  }}

  function isWalkable(x, y) {{
    if (Math.hypot(x - startPoint[0], y - startPoint[1]) <= START_SAFE_RADIUS) return true;
    if (Math.hypot(x - finishPoint[0], y - finishPoint[1]) <= FINISH_SAFE_RADIUS) return true;

    const samples = [
      [0, 0],
      [COLLISION_RADIUS, 0],
      [-COLLISION_RADIUS, 0],
      [0, COLLISION_RADIUS],
      [0, -COLLISION_RADIUS],
    ];

    let hits = 0;
    for (const [dx, dy] of samples) {{
      if (getLumaAt(x + dx, y + dy) >= LUMA_THRESHOLD) hits += 1;
    }}
    return hits >= 3;
  }}

  function traceValidSegment(from, to) {{
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const dist = Math.hypot(dx, dy);
    const steps = Math.max(1, Math.ceil(dist / 2));
    let lastValid = from;

    for (let i = 1; i <= steps; i += 1) {{
      const t = i / steps;
      const point = {{ x: from.x + dx * t, y: from.y + dy * t }};
      if (!isWalkable(point.x, point.y)) {{
        return {{ point: lastValid, blocked: true }};
      }}
      lastValid = point;
    }}

    return {{ point: to, blocked: false }};
  }}

  function drawDot(point) {{
    drawCtx.save();
    drawCtx.fillStyle = DRAW_COLOR;
    drawCtx.beginPath();
    drawCtx.arc(point.x, point.y, DRAW_WIDTH / 2, 0, Math.PI * 2);
    drawCtx.fill();
    drawCtx.restore();
  }}

  function drawSegment(from, to) {{
    if (distance(from, to) < 0.5) return;
    drawCtx.beginPath();
    drawCtx.moveTo(from.x, from.y);
    drawCtx.lineTo(to.x, to.y);
    drawCtx.stroke();
  }}

  function completeMaze() {{
    if (finished) return;
    finished = true;
    drawing = false;
    setStatus('Nice — you reached the finish.');
  }}

  function startDrawing(event) {{
    if (finished) return;
    const point = getCanvasPoint(event);

    if (!isWalkable(point.x, point.y)) {{
      setStatus('Stay inside the white maze corridors.');
      return;
    }}

    drawing = true;
    pathStarted = true;
    lastPoint = point;
    drawDot(lastPoint);

    if (isNear(lastPoint, finishPoint, FINISH_HIT_RADIUS)) {{
      completeMaze();
      return;
    }}

    if (isNear(point, startPoint, START_HIT_RADIUS)) {{
      setStatus('Keep going — the red square is the finish.');
    }} else {{
      setStatus('You can restart anywhere in the corridor.');
    }}

    event.preventDefault();
  }}

  function moveDrawing(event) {{
    if (!drawing || !lastPoint || finished) return;
    const point = getCanvasPoint(event);
    const result = traceValidSegment(lastPoint, point);

    if (distance(lastPoint, result.point) > 0) {{
      drawSegment(lastPoint, result.point);
      lastPoint = result.point;
    }}

    if (isNear(lastPoint, finishPoint, FINISH_HIT_RADIUS)) {{
      completeMaze();
      return;
    }}

    if (result.blocked) {{
      setStatus('Wall hit — drawing stops at the corridor edge.');
    }}

    event.preventDefault();
  }}

  function endDrawing() {{
    drawing = false;
    if (!finished && pathStarted) {{
      setStatus('Lift and restart anywhere in the corridor, or clear and try again.');
    }}
  }}

  function clearDrawing() {{
    drawing = false;
    pathStarted = false;
    finished = false;
    lastPoint = null;
    clearDrawingSurface();
    setStatus('Draw inside the white corridors. You can restart anywhere.');
  }}

  toggleSolutionBtn.addEventListener('click', () => {{
    solutionVisible = !solutionVisible;
    solutionCanvas.classList.toggle('show', solutionVisible);
    toggleSolutionBtn.textContent = solutionVisible ? 'Hide Solved' : 'Show Solved';
  }});

  clearDrawingBtn.addEventListener('click', clearDrawing);

  drawCanvas.addEventListener('pointerdown', startDrawing);
  drawCanvas.addEventListener('pointermove', moveDrawing);
  window.addEventListener('pointerup', endDrawing);
  window.addEventListener('pointercancel', endDrawing);
  drawCanvas.addEventListener('pointerleave', endDrawing);

  mazeImage.addEventListener('load', resizeCanvases);
  if (mazeImage.complete) resizeCanvases();
}})();
</script>
<!-- End Maze -->


</body>
</html>
"""
    Path(output_path(filename)).write_text(html, encoding="utf-8")

# =========================
# MAIN
# =========================
def create_maze() -> None:
    settings = current_settings()
    output_type = settings["output_type"]

    seed = settings.get("seed", None)
    rng = random.Random(seed) if seed is not None else random.Random()

    gw, gh, cell_px, width_px, height_px = compute_grid()
    cells = shape_cells(gw, gh, cell_px, width_px, height_px)
    adj = build_adjacency(cells)

    largest = keep_largest_connected_component(cells, adj)
    if len(largest) != len(cells):
        cells = largest
        adj = build_adjacency(cells)

    passages = generate_perfect_maze_graph(rng, adj)
    start, finish, s_open, f_open = pick_start_finish_lr_graph(rng, cells, adj)
    solution = solve_bfs_graph(passages, start, finish)
    if not solution:
        raise RuntimeError("Unexpected: maze not solvable (should never happen in a perfect maze).")

    base = str(settings.get("output_basename", "maze")).strip() or "maze"
    if str(output_type).upper() == "PNG":
        render_png(cells, passages, start, finish, s_open, f_open, solution=None, filename=f"{base}.png")
        render_png(cells, passages, start, finish, s_open, f_open, solution=solution, filename=f"{base}_solved.png")
        print(f"Saved: {output_path(f'{base}.png')}")
        print(f"Saved: {output_path(f'{base}_solved.png')}")
    else:
        render_html(cells, passages, start, finish, s_open, f_open, solution=solution, filename=f"{base}.html")
        print(f"Saved: {output_path(f'{base}.html')}")

    print(f"Shape: {settings.get('shape')}, Cells: {len(cells)}, Solution length: {len(solution)}")
