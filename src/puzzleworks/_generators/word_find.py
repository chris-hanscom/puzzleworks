# Copyright (c) 2026 One Red Chair
# SPDX-License-Identifier: MIT

import string
import math
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_rng, output_directory

# =========================
# SETTINGS (edit these)
# =========================
SETTINGS = {
    "grid_size_width": 35,
    "grid_size_height": 25,

    "cell_size": 60,
    "margin": 40,

    "title_text": "",
    "key_title_text": "",

    "seed": None,
    "max_tries": 12,

    "font_size": 34,
    "include_borders": False,
    "font_path": None,

    "black_white_puzzle": True,
    "solution_line_width": 4,

    "dpi": 300,

    # Output type: "PNG", "PDF", or "HTML"
    "output_type": "HTML",
    "output_basename": "wordfind",

    # Answer key style: "LINE" or "CAPSULE"
    "answer_key_style": "CAPSULE",

    "capsule_width": 44,
    "capsule_stroke": 4,
    "capsule_pad": 12,
    "capsule_end_extension_factor": 0.50,
    "capsule_clearance": 6,
    "capsule_center_offset_y": 2,

    "background_color": "#ffffff",


    "letter_set": "",
}

DIRECTIONS = [
    (0, 1), (0, -1),
    (1, 0), (-1, 0),
    (1, 1), (-1, -1),
    (1, -1), (-1, 1)
]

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
# WORD / GRID BASICS
# =========================
def clean_words(words):
    cleaned = []
    for w in words:
        w = w.strip()
        if not w:
            continue
        cleaned.append(w.replace(" ", "").upper())
    return cleaned

def empty_grid(height, width):
    return [["" for _ in range(width)] for _ in range(height)]

def can_place(grid, word, r, c, dr, dc):
    rows = len(grid)
    cols = len(grid[0]) if rows else 0

    for i, ch in enumerate(word):
        rr, cc = r + dr * i, c + dc * i

        if not (0 <= rr < rows and 0 <= cc < cols):
            return False

        existing = grid[rr][cc]
        if existing not in ("", ch):
            return False

    return True

def fill_random(grid, letter_pool=None):
    if not letter_pool:
        letter_pool = string.ascii_uppercase

    for r in range(len(grid)):
        for c in range(len(grid[0])):
            if grid[r][c] == "":
                grid[r][c] = current_rng().choice(letter_pool)

# =========================
# BALANCED / SPREAD PLACEMENT
# =========================
def _dir_group(dr, dc):
    if dr == 0 and dc != 0:
        return "H"
    if dc == 0 and dr != 0:
        return "V"
    return "D"

def _auto_tunables(width: int, height: int):
    area = width * height
    candidate_samples = max(1200, min(6000, area * 10))
    w_spread = 2.2
    w_heat = 1.1
    w_dir = 3.0
    return candidate_samples, w_spread, w_heat, w_dir

def _placement_score(coords, start_rc, used_heat, start_points, group_counts,
                     w_spread, w_heat, w_dir, dr, dc):
    score = 0.0

    if start_points:
        sr, sc = start_rc
        dmin = min(abs(sr - r) + abs(sc - c) for (r, c) in start_points)
        score += w_spread * float(dmin)
    else:
        score += 1.0

    heat = 0
    for (r, c) in coords:
        heat += used_heat[r][c]
    score -= w_heat * float(heat)

    g = _dir_group(dr, dc)
    max_ct = max(group_counts.values())
    score += w_dir * float(max_ct - group_counts[g])

    return score

def place_word_balanced(grid, word, state, directions=DIRECTIONS):
    rows = len(grid)
    cols = len(grid[0]) if rows else 0

    used_heat = state["used_heat"]
    start_points = state["start_points"]
    group_counts = state["group_counts"]

    candidate_samples, w_spread, w_heat, w_dir = state["tunables"]

    best = None
    best_score = -1e18

    for _ in range(candidate_samples):
        dr, dc = current_rng().choice(directions)
        r, c = current_rng().randrange(rows), current_rng().randrange(cols)

        if not can_place(grid, word, r, c, dr, dc):
            continue

        coords = [(r + dr * i, c + dc * i) for i in range(len(word))]

        s = _placement_score(
            coords=coords,
            start_rc=(r, c),
            used_heat=used_heat,
            start_points=start_points,
            group_counts=group_counts,
            w_spread=w_spread,
            w_heat=w_heat,
            w_dir=w_dir,
            dr=dr,
            dc=dc
        )

        if s > best_score:
            best_score = s
            best = (coords, dr, dc)

    if best is None:
        return None, None, None

    coords, dr, dc = best

    for i, (rr, cc) in enumerate(coords):
        grid[rr][cc] = word[i]
        used_heat[rr][cc] += 1

    start_points.append(coords[0])
    group_counts[_dir_group(dr, dc)] += 1

    return coords, dr, dc

def make_puzzle(words, width, height, seed, letter_pool):
    if seed is not None:
        current_rng().seed(seed)

    grid = empty_grid(height, width)
    placements = {}

    state = {
        "used_heat": [[0 for _ in range(width)] for _ in range(height)],
        "start_points": [],
        "group_counts": {"H": 0, "V": 0, "D": 0},
        "tunables": _auto_tunables(width, height),
    }

    for w in sorted(words, key=len, reverse=True):
        coords, dr, dc = place_word_balanced(grid, w, state)

        if coords is None:
            return None, None

        placements[w] = {
            "coords": coords,
            "dr": dr,
            "dc": dc
        }

    fill_random(grid, letter_pool)
    return grid, placements

# =========================
# VALIDATION
# =========================
def validate_placements(grid, placements):
    for word, info in placements.items():
        coords = info["coords"]

        if len(coords) != len(word):
            raise ValueError(
                f"Placement length mismatch for '{word}': {len(coords)} coords vs {len(word)} letters"
            )

        for i, (r, c) in enumerate(coords):
            if grid[r][c] != word[i]:
                raise ValueError(
                    f"Key mismatch for '{word}' at index {i} ({r},{c}): "
                    f"grid has '{grid[r][c]}' expected '{word[i]}'"
                )

# =========================
# FONTS + DRAWING
# =========================
def load_fonts(letter_size, font_path):
    title_size = int(letter_size * 1.2)

    try:
        if font_path:
            return (
                ImageFont.truetype(font_path, title_size),
                ImageFont.truetype(font_path, letter_size)
            )

        for name in ("arial.ttf", "DejaVuSans.ttf"):
            try:
                return (
                    ImageFont.truetype(name, title_size),
                    ImageFont.truetype(name, letter_size)
                )
            except Exception:
                pass

        raise RuntimeError("No TTF font found")

    except Exception:
        return ImageFont.load_default(), ImageFont.load_default()

def _parse_background(bg):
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

def _rounded_rect_capsule_overlay(length_px, capsule_width, stroke, pad, rgba):
    length_px = max(1, int(round(length_px)))
    capsule_width = max(2, int(round(capsule_width)))
    stroke = max(1, int(round(stroke)))
    pad = max(0, int(round(pad)))

    w = length_px + 2 * pad
    h = capsule_width + 2 * pad

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    x0, y0 = pad, pad
    x1, y1 = pad + length_px, pad + capsule_width
    radius = max(2, min(capsule_width // 2, (y1 - y0) // 2, (x1 - x0) // 2))

    d.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=radius,
        outline=rgba,
        width=stroke,
        fill=None
    )

    return img

def _cell_center(margin, top, cell, r, c, offset_y=0):
    x = margin + c * cell + cell / 2
    y = top + r * cell + cell / 2 + offset_y
    return x, y

def draw_solution_lines(draw, placements, margin, top, cell, rgba, width, offset_y=0):
    for word, info in placements.items():
        coords = info["coords"]
        dr, dc = info["dr"], info["dc"]

        r0, c0 = coords[0]
        r1 = r0 + dr * (len(word) - 1)
        c1 = c0 + dc * (len(word) - 1)

        x0, y0 = _cell_center(margin, top, cell, r0, c0, offset_y=offset_y)
        x1, y1 = _cell_center(margin, top, cell, r1, c1, offset_y=offset_y)

        draw.line([(x0, y0), (x1, y1)], fill=rgba, width=int(width))

def draw_solution_capsules(base_img, placements, margin, top, cell, rgba,
                           capsule_width, stroke, pad,
                           end_extension_factor=0.50,
                           clearance=0,
                           center_offset_y=0):
    base = base_img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))

    end_ext = float(cell) * float(end_extension_factor)
    capsule_width_eff = float(capsule_width) + 2.0 * float(max(0, clearance))

    for word, info in placements.items():
        coords = info["coords"]
        dr, dc = info["dr"], info["dc"]

        r0, c0 = coords[0]
        r1 = r0 + dr * (len(word) - 1)
        c1 = c0 + dc * (len(word) - 1)

        x0, y0 = _cell_center(margin, top, cell, r0, c0, offset_y=center_offset_y)
        x1, y1 = _cell_center(margin, top, cell, r1, c1, offset_y=center_offset_y)

        dx, dy = x1 - x0, y1 - y0
        dist = math.hypot(dx, dy)

        if dist < 1:
            continue

        angle_deg = -math.degrees(math.atan2(dy, dx))
        length = dist + 2.0 * end_ext

        cap = _rounded_rect_capsule_overlay(
            length_px=length,
            capsule_width=capsule_width_eff,
            stroke=stroke,
            pad=pad,
            rgba=rgba
        )

        cap_rot = cap.rotate(
            angle_deg,
            resample=Image.Resampling.BICUBIC,
            expand=True
        )

        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        px = int(round(mx - cap_rot.size[0] / 2))
        py = int(round(my - cap_rot.size[1] / 2))

        overlay.alpha_composite(cap_rot, (px, py))

    return Image.alpha_composite(base, overlay)

def build_image(grid, placements, show_answers, settings, is_key=False):
    rows = len(grid)
    cols = len(grid[0]) if rows else 0

    cell = settings["cell_size"]
    margin = settings["margin"]

    title_text = settings.get("key_title_text", "") if is_key else settings.get("title_text", "")
    title_text = str(title_text or "").strip()

    header_h = int(cell * 1.2) if title_text else 0

    width = margin * 2 + cols * cell
    height = margin * 2 + rows * cell + header_h

    bg_rgba, mode = _parse_background(settings.get("background_color", "#FFFFFF"))
    img = Image.new(mode, (width, height), bg_rgba)
    d = ImageDraw.Draw(img)

    title_font, letter_font = load_fonts(settings["font_size"], settings["font_path"])

    text_rgba = (0, 0, 0, 255)
    mark_rgba = (0, 0, 0, 255) if settings["black_white_puzzle"] else (0, 110, 160, 255)

    if title_text:
        d.text((margin, 10), title_text, fill=text_rgba, font=title_font)
        top = margin + int(cell * 0.9)
    else:
        top = margin

    for r in range(rows):
        for c in range(cols):
            x0 = margin + c * cell
            y0 = top + r * cell
            x1 = x0 + cell
            y1 = y0 + cell

            if settings["include_borders"]:
                d.rectangle([x0, y0, x1, y1], outline=text_rgba, width=2)

            ch = grid[r][c]
            bbox = d.textbbox((0, 0), ch, font=letter_font)

            tx = x0 + (cell - (bbox[2] - bbox[0])) / 2
            ty = y0 + (cell - (bbox[3] - bbox[1])) / 2

            d.text((tx, ty), ch, fill=text_rgba, font=letter_font)

    if show_answers and placements:
        style = str(settings.get("answer_key_style", "LINE")).strip().upper()
        offset_y = float(settings.get("capsule_center_offset_y", 0))

        if style == "CAPSULE":
            img = draw_solution_capsules(
                base_img=img,
                placements=placements,
                margin=margin,
                top=top,
                cell=cell,
                rgba=mark_rgba,
                capsule_width=float(settings.get("capsule_width", int(cell * 0.75))),
                stroke=int(settings.get("capsule_stroke", 4)),
                pad=int(settings.get("capsule_pad", 12)),
                end_extension_factor=float(settings.get("capsule_end_extension_factor", 0.50)),
                clearance=float(settings.get("capsule_clearance", 0)),
                center_offset_y=offset_y,
            )
        else:
            draw_solution_lines(
                d,
                placements=placements,
                margin=margin,
                top=top,
                cell=cell,
                rgba=mark_rgba,
                width=int(settings.get("solution_line_width", 3)),
                offset_y=offset_y,
            )

    return img

# =========================
# HTML OUTPUT
# =========================
def build_html_output(grid, placements, settings):
    rows = len(grid)
    cols = len(grid[0]) if rows else 0

    grid_data = ["".join(row) for row in grid]
    solution_words = [info["coords"] for word, info in placements.items()]

    grid_json = json.dumps(grid_data)
    solution_json = json.dumps(solution_words)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Interactive Word Find</title>
</head>
<body>

<!-- puzzle -->
<style>
  .wf-wrap {{
    --cell: 42px;
    --cols: {cols};
    --rows: {rows};

    width: 100%;
    padding: 10px;
    background: transparent;
    color: #111;
    font-family: Arial, Helvetica, sans-serif;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    align-items: center;
  }}

  .wf-wrap,
  .wf-wrap * {{
    box-sizing: border-box;
  }}

  .wf-controls {{
    display: flex;
    justify-content: center;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }}

  .wf-controls button {{
    border: 1px solid #111;
    background: #fff;
    color: #111;
    padding: 6px 10px;
    font-size: 12px;
    line-height: 1.2;
    cursor: pointer;
    border-radius: 6px;
  }}

  .wf-scroll {{
    width: 100%;
    overflow-x: auto;
    display: flex;
    justify-content: center;
    padding-bottom: 6px;
  }}

  .wf-board {{
    position: relative;
    width: calc(var(--cols) * var(--cell));
    height: calc(var(--rows) * var(--cell));
    flex: 0 0 auto;
    touch-action: none;
    user-select: none;
  }}

  .wf-pill-layer {{
    position: absolute;
    inset: 0;
    z-index: 1;
    overflow: visible;
  }}

  .wf-grid {{
    position: absolute;
    inset: 0;
    z-index: 2;
    display: grid;
    grid-template-columns: repeat(var(--cols), var(--cell));
    grid-template-rows: repeat(var(--rows), var(--cell));
    pointer-events: none;
  }}

  .wf-cell {{
    width: var(--cell);
    height: var(--cell);
    border: 0;
    background: transparent;
    color: #111;
    font: 400 clamp(15px, calc(var(--cell) * 0.55), 28px) / 1 Arial, Helvetica, sans-serif;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 0;
    margin: 0;
  }}

  .wf-draw-layer {{
    position: absolute;
    inset: 0;
    z-index: 3;
    background: transparent;
    touch-action: none;
    cursor: crosshair;
  }}

  @media (max-width: 900px) {{
    .wf-scroll {{
      justify-content: flex-start;
    }}
  }}
</style>

<div class="wf-wrap" id="wf-wrap">
  <div class="wf-controls">
    <button type="button" id="wf-clear">Clear All</button>
    <button type="button" id="wf-solution">Show Solution</button>
  </div>

  <div class="wf-scroll">
    <div class="wf-board" id="wf-board">
      <svg class="wf-pill-layer" id="wf-pill-layer"></svg>
      <div class="wf-grid" id="wf-grid" aria-label="Interactive word find puzzle"></div>
      <div class="wf-draw-layer" id="wf-draw-layer" aria-label="Draw word-find pills"></div>
    </div>
  </div>
</div>

<script>
(() => {{
  const gridData = {grid_json};
  const solutionWords = {solution_json};

  const ROWS = gridData.length;
  const COLS = gridData[0] ? gridData[0].length : 0;

  const wrap = document.getElementById("wf-wrap");
  const board = document.getElementById("wf-board");
  const grid = document.getElementById("wf-grid");
  const svg = document.getElementById("wf-pill-layer");
  const drawLayer = document.getElementById("wf-draw-layer");

  let cellSize = 42;
  let isDrawing = false;
  let startCell = null;
  let currentCells = [];
  let previewGroup = null;
  let drawnPills = [];

  function cellsSame(a, b) {{
    if (a.length !== b.length) return false;
    return a.every((cell, i) => cell[0] === b[i][0] && cell[1] === b[i][1]);
  }}

  function reverseCells(cells) {{
    return [...cells].reverse();
  }}

  function isCorrectWord(cells) {{
    return solutionWords.some(solution => {{
      return cellsSame(cells, solution) || cellsSame(cells, reverseCells(solution));
    }});
  }}

  function getCenter(cell) {{
    return {{
      x: cell[1] * cellSize + cellSize / 2,
      y: cell[0] * cellSize + cellSize / 2
    }};
  }}

  function cellFromPointer(e) {{
    const rect = board.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;

    const c = Math.floor(x / cellSize);
    const r = Math.floor(y / cellSize);

    if (r < 0 || r >= ROWS || c < 0 || c >= COLS) return null;

    return {{ r, c }};
  }}

  function getStraightLineCells(start, end) {{
    const dr = end.r - start.r;
    const dc = end.c - start.c;

    let stepR = 0;
    let stepC = 0;

    if (dr === 0 && dc !== 0) {{
      stepC = dc > 0 ? 1 : -1;
    }} else if (dc === 0 && dr !== 0) {{
      stepR = dr > 0 ? 1 : -1;
    }} else if (Math.abs(dr) === Math.abs(dc)) {{
      stepR = dr > 0 ? 1 : -1;
      stepC = dc > 0 ? 1 : -1;
    }} else if (dr === 0 && dc === 0) {{
      return [[start.r, start.c]];
    }} else {{
      return [];
    }}

    const length = Math.max(Math.abs(dr), Math.abs(dc)) + 1;
    const cells = [];

    for (let i = 0; i < length; i++) {{
      cells.push([start.r + stepR * i, start.c + stepC * i]);
    }}

    return cells;
  }}

  function makePill(cells, isPreview = false) {{
    if (!cells.length) return null;

    const start = getCenter(cells[0]);
    const end = getCenter(cells[cells.length - 1]);

    const group = document.createElementNS("http://www.w3.org/2000/svg", "g");
    group.style.opacity = isPreview ? "0.55" : "1";

    const outer = document.createElementNS("http://www.w3.org/2000/svg", "line");
    outer.setAttribute("x1", start.x);
    outer.setAttribute("y1", start.y);
    outer.setAttribute("x2", end.x);
    outer.setAttribute("y2", end.y);
    outer.setAttribute("stroke", "#111");
    outer.setAttribute("stroke-width", Math.max(18, cellSize * 0.82));
    outer.setAttribute("stroke-linecap", "round");

    const inner = document.createElementNS("http://www.w3.org/2000/svg", "line");
    inner.setAttribute("x1", start.x);
    inner.setAttribute("y1", start.y);
    inner.setAttribute("x2", end.x);
    inner.setAttribute("y2", end.y);
    inner.setAttribute("stroke", "#fff");
    inner.setAttribute("stroke-width", Math.max(12, cellSize * 0.68));
    inner.setAttribute("stroke-linecap", "round");

    group.appendChild(outer);
    group.appendChild(inner);

    return group;
  }}

  function drawPreview(cells) {{
    if (previewGroup) {{
      previewGroup.remove();
      previewGroup = null;
    }}

    previewGroup = makePill(cells, true);
    if (previewGroup) svg.appendChild(previewGroup);
  }}

  function addPermanentPill(cells) {{
    if (!isCorrectWord(cells)) return;

    const group = makePill(cells, false);
    if (!group) return;

    drawnPills.push({{
      group,
      cells: cells.map(cell => [...cell])
    }});

    svg.appendChild(group);
  }}

  function startDrawing(e) {{
    e.preventDefault();

    const cell = cellFromPointer(e);
    if (!cell) return;

    isDrawing = true;
    startCell = cell;
    currentCells = [[cell.r, cell.c]];
    drawPreview(currentCells);

    drawLayer.setPointerCapture(e.pointerId);
  }}

  function moveDrawing(e) {{
    if (!isDrawing || !startCell) return;

    e.preventDefault();

    const cell = cellFromPointer(e);
    if (!cell) return;

    const cells = getStraightLineCells(startCell, cell);
    if (!cells.length) return;

    currentCells = cells;
    drawPreview(currentCells);
  }}

  function stopDrawing(e) {{
    if (!isDrawing) return;

    e.preventDefault();

    if (previewGroup) {{
      previewGroup.remove();
      previewGroup = null;
    }}

    addPermanentPill(currentCells);

    isDrawing = false;
    startCell = null;
    currentCells = [];
  }}

  function clearPuzzle() {{
    drawnPills.forEach(item => item.group.remove());
    drawnPills = [];

    if (previewGroup) {{
      previewGroup.remove();
      previewGroup = null;
    }}
  }}

  function showSolution() {{
    clearPuzzle();

    solutionWords.forEach(cells => {{
      const group = makePill(cells, false);
      if (!group) return;

      drawnPills.push({{
        group,
        cells: cells.map(cell => [...cell])
      }});

      svg.appendChild(group);
    }});
  }}

  function buildGrid() {{
    grid.innerHTML = "";

    gridData.forEach((row) => {{
      [...row].forEach((letter) => {{
        const cell = document.createElement("div");
        cell.className = "wf-cell";
        cell.textContent = letter;
        grid.appendChild(cell);
      }});
    }});
  }}

  function redrawPillsAfterResize() {{
    const saved = drawnPills.map(item => item.cells);
    drawnPills.forEach(item => item.group.remove());
    drawnPills = [];
    saved.forEach(cells => addPermanentPill(cells));
  }}

  function fitBoard() {{
    const maxDesktopCell = 42;

    const availableWidth = wrap.clientWidth - 20;

    const controls = wrap.querySelector(".wf-controls");
    const controlsH = controls ? controls.offsetHeight : 0;

    const wrapStyles = getComputedStyle(wrap);
    const padY =
      parseFloat(wrapStyles.paddingTop) +
      parseFloat(wrapStyles.paddingBottom);

    const availableHeight =
      (window.innerHeight || 800) - controlsH - padY - 20;

    const sizeByWidth = Math.floor(availableWidth / COLS);
    const sizeByHeight = Math.floor(availableHeight / ROWS);

    cellSize = Math.min(maxDesktopCell, sizeByWidth, sizeByHeight);
    cellSize = Math.max(16, cellSize);

    wrap.style.setProperty("--cell", `${{cellSize}}px`);

    const boardWidth = cellSize * COLS;
    const boardHeight = cellSize * ROWS;

    svg.setAttribute("viewBox", `0 0 ${{boardWidth}} ${{boardHeight}}`);
    svg.setAttribute("width", boardWidth);
    svg.setAttribute("height", boardHeight);

    redrawPillsAfterResize();
  }}

  drawLayer.addEventListener("pointerdown", startDrawing);
  drawLayer.addEventListener("pointermove", moveDrawing);
  drawLayer.addEventListener("pointerup", stopDrawing);
  drawLayer.addEventListener("pointercancel", stopDrawing);

  document.getElementById("wf-clear").addEventListener("click", clearPuzzle);
  document.getElementById("wf-solution").addEventListener("click", showSolution);

  buildGrid();
  fitBoard();

  window.addEventListener("resize", fitBoard);
}})();
</script>
<!-- /puzzle -->

</body>
</html>"""

# =========================
# SAVE
# =========================
def save_outputs(puzzle_img, key_img, settings, grid=None, placements=None):
    dpi = int(settings["dpi"])
    base = settings["output_basename"]
    out_type = str(settings["output_type"]).strip().upper()

    if out_type == "HTML":
        if grid is None or placements is None:
            raise ValueError("HTML output requires grid and placements.")

        html_file = out_path(settings, f"{base}.html")
        html_file.write_text(
            build_html_output(grid, placements, settings),
            encoding="utf-8"
        )
        print("Saved:", html_file)
        return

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

    raise ValueError('output_type must be "PNG", "PDF", or "HTML"')

# =========================
# MAIN GENERATE
# =========================
def _normalize_letter_pool(settings):
    raw = str(settings.get("letter_set", "") or "").upper()
    seen = set()
    cleaned = []

    for ch in raw:
        if not ch.isalpha():
            continue
        if ch in seen:
            continue
        seen.add(ch)
        cleaned.append(ch)

    letter_pool = "".join(cleaned)

    if not letter_pool:
        letter_pool = string.ascii_uppercase

    return letter_pool

def generate(words_csv, settings=SETTINGS):
    words = clean_words(words_csv.split(","))

    if not words:
        raise ValueError("No words provided.")

    letter_pool = _normalize_letter_pool(settings)

    width = int(settings.get("grid_size_width", settings.get("grid_size", 25)))
    height = int(settings.get("grid_size_height", settings.get("grid_size", 25)))

    for _ in range(settings["max_tries"]):
        grid, placements = make_puzzle(
            words=words,
            width=width,
            height=height,
            seed=settings["seed"],
            letter_pool=letter_pool
        )

        if grid is not None:
            validate_placements(grid, placements)

            puzzle = build_image(grid, None, False, settings, is_key=False)
            key = build_image(grid, placements, True, settings, is_key=True)

            save_outputs(
                puzzle,
                key,
                settings,
                grid=grid,
                placements=placements
            )

            return

        width += 2
        height += 2

    raise RuntimeError("Unable to fit words. Increase grid_size_width/grid_size_height or reduce words.")
