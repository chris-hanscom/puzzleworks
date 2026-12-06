from __future__ import annotations

import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple, Iterable, Union

import PIL
from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_rng, current_settings, output_directory

ColorSpec = Union[str, Tuple[int, int, int], Tuple[int, int, int, int]]
Cell = Tuple[int, int]  # (x,y)

# =========================
# SETTINGS
# =========================
SETTINGS = {
    # ---------- Output ----------
    "output_type": "PNG",                 # "PNG" or "PDF"
    "output_basename": "region_numbers",  # output_basename_puzzle.png + _key.png
    "dpi": 300,

    # ---------- Titles (DEFAULT NONE) ----------
    "title_text": "",
    "key_title_text": "",
    "title_font_size": 44,

    # ---------- Grid (DEFAULT 10x10) ----------
    "grid_w": 10,
    "grid_h": 10,
    "cell_size": 70,
    "margin": 60,
    "border_width": 2,

    # ---------- Fonts ----------
    # Default preference: Calibri/Arial, fall back to DejaVuSans bundled with Pillow.
    "font_path": None,  # optional full path to .ttf/.otf if you want to force one
    "font_preference": ["Calibri", "calibri", "Arial", "arial"],
    "numbers_bold": True,
    "number_font_size": 38,

    # ---------- Colors ----------
    "background_color": "#ffffff",     # "#RRGGBB" or "transparent" (PNG only)
    "grid_line_color": "#111111",
    "number_color": "#111111",
    "key_border_color": "#111111",
    "key_region_alpha": 70,            # 0-255 (transparency for shaded regions)

    # ---------- Region generation ----------
    # No 1s: any singleton is merged into a neighbor.
    "region_size_min": 2,
    "region_size_max": 8,
    "grow_straightness": 0.55,         # 0..1 (higher = longer corridors)
    "prefer_expand_into_open": 0.75,   # 0..1

    # ---------- Clues ----------
    "numbers_jitter_px": 0,

    # ---------- Key appearance ----------
    "key_show_region_borders": True,
    "key_show_numbers": True,

    # ---------- Difficulty ----------
    # Reveal (pre-complete) this many random regions in the PUZZLE image.
    # Uses the SAME style as the key (same shading alpha + same region borders).
    "prefill_region_count": 5,         # e.g. 5 makes it easier

    # ---------- STRICT uniqueness (ON) ----------
    "require_unique_solution": False,   # STRICT: only accept puzzles proven unique
    "max_generation_attempts": 500,    # how many different partitions to try

    # Solver caps (tune for larger grids if needed)
    # If the solver hits limits, that attempt is rejected (not "proven unique").
    "solver_time_limit_s": 8.0,        # per attempt
    "solver_node_limit": 350_000,      # per attempt
    "count_solutions_up_to": 2,        # we only need to know 0/1/2+
}

# =========================
# Helpers
# =========================

def neighbors4(x: int, y: int, w: int, h: int) -> Iterable[Cell]:
    if x > 0:
        yield (x - 1, y)
    if x < w - 1:
        yield (x + 1, y)
    if y > 0:
        yield (x, y - 1)
    if y < h - 1:
        yield (x, y + 1)


def _pillow_dejavu_path(bold: bool) -> Optional[str]:
    candidates = ["DejaVuSans-Bold.ttf", "DejaVuSans.ttf"] if bold else ["DejaVuSans.ttf", "DejaVuSans-Bold.ttf"]
    pil_dir = Path(PIL.__file__).resolve().parent
    for sub in ["fonts", "Tests/fonts", "tests/fonts", ""]:
        for name in candidates:
            p = pil_dir / sub / name
            if p.exists():
                return str(p)
    for name in candidates:
        try:
            ImageFont.truetype(name, size=12)
            return name
        except Exception:
            pass
    return None


def _try_truetype_by_names(names: List[str], size: int, bold: bool) -> Optional[ImageFont.FreeTypeFont]:
    suffixes = [" Bold", "Bold", "-Bold", "bd", "bd.ttf", ".ttf"] if bold else ["", ".ttf"]
    tried = set()
    for base in names:
        for suf in suffixes:
            cand = (base + suf).strip()
            if cand in tried:
                continue
            tried.add(cand)
            try:
                return ImageFont.truetype(cand, size=size)
            except Exception:
                continue
    return None


def try_load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    settings = current_settings()
    fp = settings.get("font_path")
    if fp:
        return ImageFont.truetype(fp, size=size)

    pref = list(settings.get("font_preference", []))
    ft = _try_truetype_by_names(pref, size=size, bold=bold)
    if ft is not None:
        return ft

    dejavu = _pillow_dejavu_path(bold=bold)
    if dejavu:
        return ImageFont.truetype(dejavu, size=size)

    raise RuntimeError("Could not find a TrueType font. Set SETTINGS['font_path'] to a .ttf/.otf file.")


def hex_to_rgba(color: ColorSpec, alpha: int = 255) -> Tuple[int, int, int, int]:
    if isinstance(color, tuple):
        if len(color) == 4:
            return color
        if len(color) == 3:
            return (color[0], color[1], color[2], alpha)
    s = str(color).strip()
    if s.lower() == "transparent":
        return (255, 255, 255, 0)
    if s.startswith("#") and len(s) == 7:
        r = int(s[1:3], 16)
        g = int(s[3:5], 16)
        b = int(s[5:7], 16)
        return (r, g, b, alpha)
    return (255, 255, 255, alpha)


def get_output_dir() -> str:
    settings = current_settings()
    return str(output_directory(settings))


# =========================
# Region generation
# =========================

@dataclass
class Region:
    rid: int
    cells: Set[Cell]
    clue_cell: Cell  # where the number is placed


def generate_raw_partition(
    w: int,
    h: int,
    size_min: int,
    size_max: int,
    grow_straightness: float,
    prefer_expand_into_open: float,
    rng: random.Random,
) -> List[Set[Cell]]:
    unassigned: Set[Cell] = {(x, y) for y in range(h) for x in range(w)}
    parts: List[Set[Cell]] = []

    while unassigned:
        seed = rng.choice(tuple(unassigned))
        target = rng.randint(size_min, size_max)

        cells = {seed}
        unassigned.remove(seed)
        last_added = seed

        while len(cells) < target:
            frontier: List[Cell] = []
            for (cx, cy) in cells:
                for (nx, ny) in neighbors4(cx, cy, w, h):
                    if (nx, ny) in unassigned:
                        frontier.append((nx, ny))
            if not frontier:
                break

            scored = []
            for (fx, fy) in frontier:
                open_count = 0
                for nn in neighbors4(fx, fy, w, h):
                    if nn in unassigned:
                        open_count += 1

                score = 1.0
                if rng.random() < prefer_expand_into_open:
                    score += 0.35 * open_count
                if rng.random() < grow_straightness:
                    if abs(fx - last_added[0]) + abs(fy - last_added[1]) == 1:
                        score += 1.0
                score += rng.random() * 0.05
                scored.append((score, (fx, fy)))

            scored.sort(reverse=True, key=lambda t: t[0])
            top_k = min(6, len(scored))
            chosen = rng.choice([c for _, c in scored[:top_k]])

            cells.add(chosen)
            unassigned.remove(chosen)
            last_added = chosen

        parts.append(cells)

    return parts


def merge_singletons(parts: List[Set[Cell]], w: int, h: int, rng: random.Random) -> List[Set[Cell]]:
    """
    Guarantees no region size 1 by merging singleton regions into adjacent regions.
    """
    cell_to_idx: Dict[Cell, int] = {}
    for i, s in enumerate(parts):
        for c in s:
            cell_to_idx[c] = i

    changed = True
    while changed:
        changed = False
        singleton_idxs = [i for i, s in enumerate(parts) if s and len(s) == 1]
        if not singleton_idxs:
            break

        for si in singleton_idxs:
            if not parts[si] or len(parts[si]) != 1:
                continue
            (cell,) = tuple(parts[si])
            x, y = cell

            neighbor_idxs = []
            for n in neighbors4(x, y, w, h):
                ni = cell_to_idx.get(n)
                if ni is not None and ni != si and parts[ni]:
                    neighbor_idxs.append(ni)

            if not neighbor_idxs:
                continue

            neighbor_idxs.sort(key=lambda i: (len(parts[i]), rng.random()))
            target_idx = neighbor_idxs[0]

            parts[target_idx].add(cell)
            parts[si].remove(cell)
            cell_to_idx[cell] = target_idx
            if not parts[si]:
                parts[si] = set()

            changed = True

    return [s for s in parts if s]


def build_regions(parts: List[Set[Cell]], rng: random.Random) -> List[Region]:
    regions: List[Region] = []
    for rid, cells in enumerate(parts, start=1):
        clue_cell = rng.choice(tuple(cells))
        regions.append(Region(rid=rid, cells=set(cells), clue_cell=clue_cell))
    return regions


def build_clue_map(regions: List[Region]) -> Dict[Cell, int]:
    return {r.clue_cell: len(r.cells) for r in regions}


# =========================
# STRICT uniqueness solver (respects prefilled regions)
# =========================

@dataclass
class SolverState:
    w: int
    h: int
    clues: Dict[Cell, int]               # clue cell -> target size
    clue_cells: List[Cell]              # ordered
    assigned: Dict[Cell, int]            # cell -> clue_index
    region_cells: List[Set[Cell]]        # cells in each region
    region_target: List[int]             # target size per region
    frontiers: List[Set[Cell]]           # expand options per region
    nodes: int
    start_time: float
    time_limit_s: float
    node_limit: int
    solutions_found: int
    solutions_cap: int


def solver_init(
    w: int,
    h: int,
    clues: Dict[Cell, int],
    prefilled_cell_to_clue: Dict[Cell, Cell],
    time_limit_s: float,
    node_limit: int,
    solutions_cap: int,
) -> Optional[SolverState]:
    """
    Initialize state with:
      - each clue cell assigned to its own region
      - every prefilled cell forcibly assigned to the region of its prefilled clue cell
    Returns None if prefill is inconsistent.
    """
    clue_cells = list(clues.keys())
    clue_cells.sort(key=lambda c: (c[1], c[0]))

    clue_index: Dict[Cell, int] = {c: i for i, c in enumerate(clue_cells)}

    assigned: Dict[Cell, int] = {}
    region_cells: List[Set[Cell]] = [set() for _ in clue_cells]
    region_target: List[int] = [clues[c] for c in clue_cells]
    frontiers: List[Set[Cell]] = [set() for _ in clue_cells]

    # Assign clue cells
    for c, idx in clue_index.items():
        if c in assigned:
            return None
        assigned[c] = idx
        region_cells[idx].add(c)

    # Apply prefilled forced assignments
    for cell, clue_cell in prefilled_cell_to_clue.items():
        if clue_cell not in clue_index:
            return None
        idx = clue_index[clue_cell]
        # conflict: cell already assigned to different region
        if cell in assigned and assigned[cell] != idx:
            return None
        assigned[cell] = idx
        region_cells[idx].add(cell)

    # Pre-check: no prefilled region exceeds its target size
    for i in range(len(clue_cells)):
        if len(region_cells[i]) > region_target[i]:
            return None

    # Build frontiers
    for i, c in enumerate(clue_cells):
        fr = set()
        for (cx, cy) in region_cells[i]:
            for n in neighbors4(cx, cy, w, h):
                if n not in assigned:
                    fr.add(n)
        frontiers[i] = fr

    return SolverState(
        w=w, h=h,
        clues=clues,
        clue_cells=clue_cells,
        assigned=assigned,
        region_cells=region_cells,
        region_target=region_target,
        frontiers=frontiers,
        nodes=0,
        start_time=time.time(),
        time_limit_s=time_limit_s,
        node_limit=node_limit,
        solutions_found=0,
        solutions_cap=solutions_cap,
    )


def state_ok(st: SolverState) -> bool:
    if st.nodes >= st.node_limit:
        return False
    if (time.time() - st.start_time) > st.time_limit_s:
        return False
    return True


def update_frontier_for_region(st: SolverState, ridx: int) -> None:
    fr = set()
    for (cx, cy) in st.region_cells[ridx]:
        for n in neighbors4(cx, cy, st.w, st.h):
            if n not in st.assigned:
                fr.add(n)
    st.frontiers[ridx] = fr


def pick_next_region(st: SolverState) -> Optional[int]:
    """
    Most constrained unfinished region: smallest frontier, then smallest remaining need.
    """
    best = None
    best_key = None
    for i in range(len(st.clue_cells)):
        need = st.region_target[i] - len(st.region_cells[i])
        if need <= 0:
            continue
        fr = st.frontiers[i]
        if not fr:
            return i  # dead-end quickly
        key = (len(fr), need)
        if best is None or key < best_key:
            best = i
            best_key = key
    return best


def solve_count_solutions(st: SolverState) -> int:
    if not state_ok(st):
        return st.solutions_found

    st.nodes += 1

    # All cells assigned?
    if len(st.assigned) == st.w * st.h:
        # Verify exact sizes
        for i in range(len(st.clue_cells)):
            if len(st.region_cells[i]) != st.region_target[i]:
                return st.solutions_found
        st.solutions_found += 1
        return st.solutions_found

    ridx = pick_next_region(st)
    if ridx is None:
        return st.solutions_found

    need = st.region_target[ridx] - len(st.region_cells[ridx])
    if need <= 0:
        return st.solutions_found

    fr_list = list(st.frontiers[ridx])
    if not fr_list:
        return st.solutions_found

    # Order frontier cells by constraint (fewer free neighbors first)
    def cell_score(c: Cell) -> float:
        x, y = c
        unassigned_n = 0
        for n in neighbors4(x, y, st.w, st.h):
            if n not in st.assigned:
                unassigned_n += 1
        return unassigned_n + current_rng().random() * 0.01

    fr_list.sort(key=cell_score)

    for cell in fr_list:
        if not state_ok(st) or st.solutions_found >= st.solutions_cap:
            break
        if cell in st.assigned:
            continue

        # assign cell to this region
        st.assigned[cell] = ridx
        st.region_cells[ridx].add(cell)

        old_fr = st.frontiers[ridx]
        update_frontier_for_region(st, ridx)

        # prune
        if len(st.region_cells[ridx]) > st.region_target[ridx]:
            st.region_cells[ridx].remove(cell)
            del st.assigned[cell]
            st.frontiers[ridx] = old_fr
            continue

        if len(st.region_cells[ridx]) < st.region_target[ridx] and not st.frontiers[ridx]:
            st.region_cells[ridx].remove(cell)
            del st.assigned[cell]
            st.frontiers[ridx] = old_fr
            continue

        # remove cell from other regions' frontier sets
        other_old = {}
        for j in range(len(st.clue_cells)):
            if j == ridx:
                continue
            if cell in st.frontiers[j]:
                other_old[j] = st.frontiers[j]
                st.frontiers[j] = set(st.frontiers[j])
                st.frontiers[j].discard(cell)

        solve_count_solutions(st)

        # revert other frontiers
        for j, old in other_old.items():
            st.frontiers[j] = old

        # revert
        st.frontiers[ridx] = old_fr
        st.region_cells[ridx].remove(cell)
        del st.assigned[cell]

        if st.solutions_found >= st.solutions_cap:
            break

    return st.solutions_found


def build_prefilled_cell_to_clue(prefill_regions: Optional[List[Region]]) -> Dict[Cell, Cell]:
    """
    Map each prefilled cell -> that region's clue cell.
    This is what locks the exact region shapes in the solver.
    """
    m: Dict[Cell, Cell] = {}
    if not prefill_regions:
        return m
    for r in prefill_regions:
        for c in r.cells:
            m[c] = r.clue_cell
    return m


def uniqueness_ok_strict(
    w: int,
    h: int,
    clues: Dict[Cell, int],
    prefilled_cell_to_clue: Dict[Cell, Cell],
) -> bool:
    settings = current_settings()
    st = solver_init(
        w=w, h=h,
        clues=clues,
        prefilled_cell_to_clue=prefilled_cell_to_clue,
        time_limit_s=float(settings["solver_time_limit_s"]),
        node_limit=int(settings["solver_node_limit"]),
        solutions_cap=int(settings["count_solutions_up_to"]),
    )
    if st is None:
        return False

    found = solve_count_solutions(st)

    # STRICT: If we hit limits, we reject (not proven unique).
    if not state_ok(st):
        return False

    return found == 1


# =========================
# Rendering (prefill borders fully wrap region)
# =========================

def _draw_region_overlay_and_full_border(
    base_image: Image.Image,
    gx0: int,
    gy0: int,
    cell: int,
    w: int,
    h: int,
    regions: List[Region],
    alpha: int,
    draw_borders: bool,
    border_color: Tuple[int, int, int, int],
    border_width: int,
) -> Image.Image:
    """
    Applies key-style shading + TRUE full outer borders around each provided region.
    """
    overlay = Image.new("RGBA", base_image.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)

    # Shade regions
    for r in regions:
        rr = (37 * r.rid) % 255
        gg = (71 * r.rid) % 255
        bb = (113 * r.rid) % 255
        fill = (rr, gg, bb, alpha)
        for (x, y) in r.cells:
            x0 = gx0 + x * cell
            y0 = gy0 + y * cell
            od.rectangle([x0, y0, x0 + cell, y0 + cell], fill=fill)

    img = Image.alpha_composite(base_image, overlay)
    if not draw_borders:
        return img

    draw = ImageDraw.Draw(img)

    # Lookup: cell -> region id
    region_lookup: Dict[Cell, int] = {}
    for r in regions:
        for c in r.cells:
            region_lookup[c] = r.rid

    # Draw borders on every cell edge where neighbor is outside that region
    for (x, y), rid in region_lookup.items():
        x0 = gx0 + x * cell
        y0 = gy0 + y * cell
        x1 = x0 + cell
        y1 = y0 + cell

        # Top
        if y == 0 or region_lookup.get((x, y - 1)) != rid:
            draw.line([(x0, y0), (x1, y0)], fill=border_color, width=border_width)
        # Bottom
        if y == h - 1 or region_lookup.get((x, y + 1)) != rid:
            draw.line([(x0, y1), (x1, y1)], fill=border_color, width=border_width)
        # Left
        if x == 0 or region_lookup.get((x - 1, y)) != rid:
            draw.line([(x0, y0), (x0, y1)], fill=border_color, width=border_width)
        # Right
        if x == w - 1 or region_lookup.get((x + 1, y)) != rid:
            draw.line([(x1, y0), (x1, y1)], fill=border_color, width=border_width)

    return img


def render_grid(
    w: int,
    h: int,
    clues: Dict[Cell, int],
    title: str,
    out_path: str,
    show_numbers: bool,
    overlay_regions: Optional[List[Region]] = None,  # key regions OR prefill subset
) -> None:
    settings = current_settings()
    cell = int(settings["cell_size"])
    margin = int(settings["margin"])
    bw = int(settings["border_width"])

    grid_w_px = w * cell
    grid_h_px = h * cell
    title_pad = int(settings["title_font_size"] * 1.4) if title else 0

    img_w = grid_w_px + margin * 2
    img_h = grid_h_px + margin * 2 + title_pad

    bg = settings["background_color"]
    if bg == "transparent" and settings["output_type"].upper() == "PNG":
        image = Image.new("RGBA", (img_w, img_h), (255, 255, 255, 0))
    else:
        image = Image.new("RGBA", (img_w, img_h), hex_to_rgba(bg, 255))

    draw = ImageDraw.Draw(image)

    title_font = try_load_font(int(settings["title_font_size"]), bold=False)
    num_font = try_load_font(int(settings["number_font_size"]), bold=bool(settings["numbers_bold"]))

    # Title (optional)
    if title:
        bbox = draw.textbbox((0, 0), title, font=title_font)
        tw = bbox[2] - bbox[0]
        tx = (img_w - tw) // 2
        ty = margin // 3
        draw.text((tx, ty), title, font=title_font, fill=hex_to_rgba(settings["number_color"], 255))

    gx0 = margin
    gy0 = margin + title_pad

    # Apply overlay (prefill subset OR full key)
    if overlay_regions:
        image = _draw_region_overlay_and_full_border(
            base_image=image,
            gx0=gx0,
            gy0=gy0,
            cell=cell,
            w=w,
            h=h,
            regions=overlay_regions,
            alpha=int(settings["key_region_alpha"]),
            draw_borders=bool(settings["key_show_region_borders"]),
            border_color=hex_to_rgba(settings["key_border_color"], 255),
            border_width=max(3, bw + 2),
        )
        draw = ImageDraw.Draw(image)

    # Grid lines
    line_color = hex_to_rgba(settings["grid_line_color"], 255)
    for x in range(w + 1):
        xpx = gx0 + x * cell
        draw.line([(xpx, gy0), (xpx, gy0 + grid_h_px)], fill=line_color, width=bw)
    for y in range(h + 1):
        ypx = gy0 + y * cell
        draw.line([(gx0, ypx), (gx0 + grid_w_px, ypx)], fill=line_color, width=bw)

    # Numbers
    if show_numbers:
        nfill = hex_to_rgba(settings["number_color"], 255)
        jitter = int(settings["numbers_jitter_px"])
        for (cx, cy), val in clues.items():
            s = str(val)
            bbox = draw.textbbox((0, 0), s, font=num_font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]

            x0 = gx0 + cx * cell + (cell - tw) // 2
            y0 = gy0 + cy * cell + (cell - th) // 2

            if jitter:
                x0 += current_rng().randint(-jitter, jitter)
                y0 += current_rng().randint(-jitter, jitter)

            draw.text((x0, y0), s, font=num_font, fill=nfill)

    # Save
    if settings["output_type"].upper() == "PDF":
        image.convert("RGB").save(out_path, "PDF", resolution=int(settings["dpi"]))
    else:
        image.save(out_path)


# =========================
# Main generation loop (STRICT uniqueness)
# =========================

def generate_instance(rng: random.Random) -> Tuple[List[Region], Dict[Cell, int]]:
    settings = current_settings()
    w = int(settings["grid_w"])
    h = int(settings["grid_h"])

    parts = generate_raw_partition(
        w=w,
        h=h,
        size_min=int(settings["region_size_min"]),
        size_max=int(settings["region_size_max"]),
        grow_straightness=float(settings["grow_straightness"]),
        prefer_expand_into_open=float(settings["prefer_expand_into_open"]),
        rng=rng,
    )
    parts = merge_singletons(parts, w=w, h=h, rng=rng)  # guarantees no 1s
    regions = build_regions(parts, rng=rng)
    clues = build_clue_map(regions)
    return regions, clues


def main() -> None:
    settings = current_settings()
    rng = current_rng()

    w = int(settings["grid_w"])
    h = int(settings["grid_h"])
    prefill_n = max(0, int(settings.get("prefill_region_count", 0)))

    require_unique = bool(settings["require_unique_solution"])
    max_attempts = int(settings["max_generation_attempts"])

    chosen_regions: Optional[List[Region]] = None
    chosen_clues: Optional[Dict[Cell, int]] = None
    chosen_prefill: Optional[List[Region]] = None

    for _attempt in range(1, max_attempts + 1):
        regions, clues = generate_instance(rng)

        # choose prefill subset for THIS attempt
        if prefill_n > 0:
            k = min(prefill_n, len(regions))
            prefill_regions = rng.sample(regions, k=k)
        else:
            prefill_regions = None

        if not require_unique:
            chosen_regions, chosen_clues, chosen_prefill = regions, clues, prefill_regions
            break

        # STRICT uniqueness with prefilled shapes LOCKED
        prefilled_map = build_prefilled_cell_to_clue(prefill_regions)
        if uniqueness_ok_strict(w=w, h=h, clues=clues, prefilled_cell_to_clue=prefilled_map):
            chosen_regions, chosen_clues, chosen_prefill = regions, clues, prefill_regions
            break

    if chosen_regions is None or chosen_clues is None:
        raise RuntimeError(
            "Failed to generate a STRICT-UNIQUE puzzle under current limits.\n"
            "Try increasing solver_time_limit_s / solver_node_limit, reducing prefill_region_count, "
            "or using larger region sizes (region_size_min/max)."
        )

    out_dir = get_output_dir()
    base = str(settings["output_basename"]).strip() or "region_numbers"
    ext = "pdf" if settings["output_type"].upper() == "PDF" else "png"

    puzzle_path = f"{out_dir}/{base}_puzzle.{ext}"
    key_path = f"{out_dir}/{base}_key.{ext}"

    # Puzzle: numbers + optional prefilled regions (same style as key)
    render_grid(
        w=w,
        h=h,
        clues=chosen_clues,
        title=str(settings["title_text"]),
        out_path=puzzle_path,
        show_numbers=True,
        overlay_regions=chosen_prefill,   # only the prefilled subset is drawn
    )

    # Key: full regions (same style)
    render_grid(
        w=w,
        h=h,
        clues=chosen_clues if bool(settings["key_show_numbers"]) else {},
        title=str(settings["key_title_text"]),
        out_path=key_path,
        show_numbers=bool(settings["key_show_numbers"]),
        overlay_regions=chosen_regions,   # full solution
    )

    print("Saved:")
    print(" Puzzle:", puzzle_path)
    print(" Key:   ", key_path)
    if chosen_prefill:
        print(f" Prefilled regions: {len(chosen_prefill)}")
    print(" STRICT uniqueness: ON" if require_unique else " STRICT uniqueness: OFF")
