import json
from pathlib import Path
from typing import List, Tuple, Union, Optional, Set

from PIL import Image, ImageDraw, ImageFont

from .._runtime import current_settings, output_directory

# =============================================================================
# SETTINGS
# =============================================================================
SETTINGS = {
    "output_basename": "word_ladder",
    "dpi": 300,

    # Output: "PNG", "HTML", or "BOTH"
    "output_type": "HTML",

    "background_color": "transparent",   # "white", "transparent", "#RRGGBB", or (R,G,B) or (R,G,B,A)

    "font_path": None,             # e.g. "C:/Windows/Fonts/arial.ttf" (recommended)
    "font_size": 40,
    "title": "",                   # optional (PNG only)
    "key_title": "",               # optional (PNG only)

    "box_size": 62,
    "box_gap": 6,
    "gap_between_words": 50,       # space between word rows

    "shade_changed_letter": True,  # key only (except last word)
    "changed_fill": (230, 230, 230),

    "show_arrows": True,
    "arrow_len": 28,               # shorter arrow height
}

ColorType = Union[str, Tuple[int, int, int], Tuple[int, int, int, int]]


# =============================================================================
# Utilities
# =============================================================================
def _parse_background(bg: ColorType) -> Tuple[str, Tuple[int, int, int, int]]:
    """Return ("RGBA", fill_rgba)."""
    def rgb_to_rgba(rgb3):
        return (rgb3[0], rgb3[1], rgb3[2], 255)

    if isinstance(bg, tuple):
        if len(bg) == 3:
            return "RGBA", rgb_to_rgba(bg)
        if len(bg) == 4:
            return "RGBA", bg
        raise ValueError("background_color tuple must be (R,G,B) or (R,G,B,A)")

    if isinstance(bg, str):
        s = bg.strip().lower()
        if s == "transparent":
            return "RGBA", (0, 0, 0, 0)
        if s == "white":
            return "RGBA", (255, 255, 255, 255)
        if s.startswith("#") and len(s) == 7:
            r = int(s[1:3], 16)
            g = int(s[3:5], 16)
            b = int(s[5:7], 16)
            return "RGBA", (r, g, b, 255)
        raise ValueError('background_color must be "white", "transparent", "#RRGGBB", or a tuple')
    raise ValueError("background_color must be str or tuple")


def _rgba_to_css(fill: Tuple[int, int, int, int]) -> str:
    r, g, b, a = fill
    if a == 255:
        return f"rgb({r}, {g}, {b})"
    if a == 0:
        return "transparent"
    alpha = round(a / 255, 4)
    return f"rgba({r}, {g}, {b}, {alpha})"


def _out_dir() -> Path:
    settings = current_settings()
    return output_directory(settings)


def _load_font(size: int) -> ImageFont.ImageFont:
    settings = current_settings()
    fp = settings.get("font_path")
    if fp:
        return ImageFont.truetype(fp, size=size)
    for candidate in ["arial.ttf", "Arial.ttf", "DejaVuSans.ttf"]:
        try:
            return ImageFont.truetype(candidate, size=size)
        except Exception:
            pass
    return ImageFont.load_default()


def _parse_ladder(ladder_input: Union[str, List[str]]) -> List[str]:
    if isinstance(ladder_input, list):
        words = [str(w).strip().upper() for w in ladder_input if str(w).strip()]
    elif isinstance(ladder_input, str):
        words = [w.strip().upper() for w in ladder_input.split(",") if w.strip()]
    else:
        raise ValueError("ladder_input must be a comma-separated string or list of words.")

    if len(words) < 2:
        raise ValueError("Need at least 2 words in the ladder.")

    L = len(words[0])
    if any(len(w) != L for w in words):
        raise ValueError("All words must be the same length.")
    if any(not w.isalpha() for w in words):
        raise ValueError("Words must contain letters only (A-Z).")

    for a, b in zip(words, words[1:]):
        diffs = sum(1 for x, y in zip(a, b) if x != y)
        if diffs != 1:
            raise ValueError(f'Adjacent words must differ by exactly 1 letter. "{a}" -> "{b}" differs by {diffs}.')
    return words


def _diff_index(a: str, b: str) -> int:
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return -1


def _word_width(word_len: int) -> int:
    settings = current_settings()
    box = settings["box_size"]
    gap = settings["box_gap"]
    return word_len * box + (word_len - 1) * gap


def _draw_box(draw: ImageDraw.ImageDraw, x1: int, y1: int, x2: int, y2: int,
              fill, outline=(0, 0, 0), width: int = 3, radius: int = 8):
    try:
        draw.rounded_rectangle((x1, y1, x2, y2), radius=radius, fill=fill, outline=outline, width=width)
    except Exception:
        draw.rectangle((x1, y1, x2, y2), fill=fill, outline=outline, width=width)


def _center_text_in_box(draw: ImageDraw.ImageDraw, ch: str, font: ImageFont.ImageFont,
                        box_x1: int, box_y1: int, box_x2: int, box_y2: int) -> Tuple[int, int]:
    tb = draw.textbbox((0, 0), ch, font=font)
    tw = tb[2] - tb[0]
    th = tb[3] - tb[1]

    bw = box_x2 - box_x1
    bh = box_y2 - box_y1

    tx = box_x1 + (bw - tw) // 2 - tb[0]
    ty = box_y1 + (bh - th) // 2 - tb[1]
    return tx, ty


def _draw_word_boxes(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    word: str,
    font: ImageFont.ImageFont,
    filled: bool,
    bg_is_transparent: bool,
    highlight_indices: Optional[Set[int]] = None
):
    settings = current_settings()
    highlight_indices = highlight_indices or set()

    box = settings["box_size"]
    gap = settings["box_gap"]
    stroke = 3
    radius = 8

    for i, ch in enumerate(word):
        x1 = x0 + i * (box + gap)
        y1 = y0
        x2 = x1 + box
        y2 = y1 + box

        fill = None if bg_is_transparent else (255, 255, 255)
        if i in highlight_indices:
            fill = settings["changed_fill"]

        _draw_box(draw, x1, y1, x2, y2, fill=fill, outline=(0, 0, 0), width=stroke, radius=radius)

        if filled:
            tx, ty = _center_text_in_box(draw, ch, font, x1, y1, x2, y2)
            draw.text((tx, ty), ch, font=font, fill=(0, 0, 0))


def _draw_down_arrow(draw: ImageDraw.ImageDraw, x: int, y_top: int, length: int):
    y_bottom = y_top + length
    draw.line((x, y_top, x, y_bottom), fill=(0, 0, 0), width=4)
    head = 10
    draw.polygon([(x, y_bottom), (x - head, y_bottom - head), (x + head, y_bottom - head)], fill=(0, 0, 0))


def _make_image(words: List[str], is_key: bool) -> Image.Image:
    settings = current_settings()
    title_text = settings["key_title"] if is_key else settings["title"]

    _, fill = _parse_background(settings["background_color"])
    bg_is_transparent = (fill[3] == 0)

    font = _load_font(settings["font_size"])
    title_font = _load_font(max(settings["font_size"], 44))

    pad = 70
    box = settings["box_size"]
    gap_words = settings["gap_between_words"]

    word_len = len(words[0])
    ww = _word_width(word_len)

    title_h = 0
    if title_text:
        tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
        dtmp = ImageDraw.Draw(tmp)
        tb = dtmp.textbbox((0, 0), title_text, font=title_font)
        title_h = (tb[3] - tb[1]) + 20

    total_h = len(words) * box + (len(words) - 1) * gap_words
    W = pad * 2 + ww
    H = pad * 2 + title_h + total_h

    img = Image.new("RGBA", (W, H), fill)
    draw = ImageDraw.Draw(img)

    if title_text:
        tb = draw.textbbox((0, 0), title_text, font=title_font)
        tw = tb[2] - tb[0]
        tx = (W - tw) // 2 - tb[0]
        ty = pad - tb[1]
        draw.text((tx, ty), title_text, font=title_font, fill=(0, 0, 0))

    content_y0 = pad + title_h
    x0 = pad
    center_x = x0 + ww // 2

    last_idx = len(words) - 1

    for idx, w in enumerate(words):
        y0 = content_y0 + idx * (box + gap_words)

        filled = True if is_key else (idx == 0 or idx == last_idx)

        highlight = set()
        if is_key and settings["shade_changed_letter"] and 0 < idx < last_idx:
            di = _diff_index(words[idx - 1], words[idx])
            if di >= 0:
                highlight.add(di)

        _draw_word_boxes(
            draw=draw,
            x0=x0,
            y0=y0,
            word=w,
            font=font,
            filled=filled,
            bg_is_transparent=bg_is_transparent,
            highlight_indices=highlight if (is_key and settings["shade_changed_letter"]) else None,
        )

        if settings["show_arrows"] and idx < last_idx:
            gap_top = y0 + box
            arrow_h = min(settings["arrow_len"], max(0, gap_words - 16))
            arrow_start = gap_top + (gap_words - arrow_h) // 2
            _draw_down_arrow(draw, center_x, arrow_start, arrow_h)

    return img


def _save_png(img: Image.Image, path: Path):
    settings = current_settings()
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG", dpi=(settings["dpi"], settings["dpi"]))


# =============================================================================
# HTML OUTPUT
# =============================================================================
def _build_html(words: List[str]) -> str:
    settings = current_settings()
    _, fill = _parse_background(settings["background_color"])
    background_css = _rgba_to_css(fill)

    word_length = len(words[0])
    puzzle_data = []
    last_idx = len(words) - 1

    for idx, word in enumerate(words):
        if idx == 0 or idx == last_idx:
            puzzle_data.append({"type": "fixed", "word": word})
        else:
            puzzle_data.append({"type": "editable", "word": ""})

    solved_steps = words[:]

    puzzle_data_js = json.dumps(puzzle_data, indent=6)
    solved_steps_js = json.dumps(solved_steps, indent=6)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Interactive Criss Cross / Word Ladder Puzzle</title>
</head>
<body>

<!-- puzzle -->
<style>
  .puzzle-wrap {{
    --line: #111;
    --cell-size: 52px;
    --cell-radius: 8px;
    --letter-size: clamp(16px, calc(var(--cell-size) * 0.46), 28px);
    --arrow-size: clamp(18px, calc(var(--cell-size) * 0.45), 28px);

    width: 100%;
    height: auto;
    padding: 10px 8px 8px;
    background: {background_css};
    font-family: Arial, Helvetica, sans-serif;
    color: #111;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: flex-start;
    overflow-x: hidden;
  }}

  .puzzle-wrap,
  .puzzle-wrap * {{
    box-sizing: border-box;
  }}

  .puzzle-controls {{
    width: 100%;
    display: flex;
    justify-content: center;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }}

  .puzzle-controls button {{
    border: 1px solid #111;
    background: #fff;
    color: #111;
    padding: 6px 10px;
    font-size: 12px;
    line-height: 1.2;
    cursor: pointer;
    border-radius: 6px;
  }}

  .puzzle-controls button:hover,
  .puzzle-controls button:focus-visible {{
    background: #f7f7f7;
  }}

  .puzzle-stage {{
    width: 100%;
    display: flex;
    flex-direction: column;
    align-items: center;
  }}

  .ladder-row {{
    display: grid;
    grid-template-columns: repeat({word_length}, var(--cell-size));
    gap: 6px;
    justify-content: center;
    align-items: center;
  }}

  .ladder-arrow {{
    height: var(--arrow-size);
    display: flex;
    align-items: center;
    justify-content: center;
    margin: 2px 0;
    line-height: 1;
    user-select: none;
  }}

  .ladder-arrow svg {{
    width: var(--arrow-size);
    height: var(--arrow-size);
    display: block;
  }}

  .ladder-cell {{
    width: var(--cell-size);
    height: var(--cell-size);
    position: relative;
    border: 2px solid var(--line);
    border-radius: var(--cell-radius);
    background: #fff;
    overflow: hidden;
  }}

  .ladder-cell.is-changed {{
    background: #e6e6e6;
  }}

  .ladder-cell input,
  .ladder-fixed {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    border: 0;
    outline: 0;
    background: transparent;
    text-align: center;
    text-transform: uppercase;
    font-size: var(--letter-size);
    line-height: 1;
    font-weight: 500;
    color: #111;
    padding: 0;
    margin: 0;
    font-family: Arial, Helvetica, sans-serif;
  }}

  .ladder-cell input:focus {{
    background: rgba(242, 247, 255, 0.9);
  }}

  .ladder-cell.is-fixed .ladder-fixed {{
    display: flex;
    align-items: center;
    justify-content: center;
    user-select: none;
  }}

  @media (max-width: 600px) {{
    .puzzle-wrap {{
      padding: 8px 6px 14px;
    }}

    .puzzle-controls {{
      margin-bottom: 8px;
      gap: 6px;
    }}

    .puzzle-controls button {{
      padding: 5px 9px;
      font-size: 11px;
    }}

    .ladder-row {{
      gap: 5px;
    }}
  }}
</style>

<div class="puzzle-wrap">
  <div class="puzzle-controls">
    <button type="button" id="puzzle-clear">Clear</button>
    <button type="button" id="puzzle-solution">Show Solved</button>
  </div>

  <div class="puzzle-stage" id="puzzle-stage" aria-label="Interactive word ladder puzzle">
    <!-- rows injected by script -->
  </div>
</div>

<script>
  (() => {{
    const puzzleData = {puzzle_data_js};

    const solvedSteps = {solved_steps_js};

    const WORD_LENGTH = {word_length};

    const stage = document.getElementById('puzzle-stage');
    const inputMap = new Map();
    const editableInputs = [];

    function keyFor(row, col) {{
      return `${{row}}-${{col}}`;
    }}

    function focusCell(row, col) {{
      const input = inputMap.get(keyFor(row, col));
      if (input) {{
        input.focus();
        input.select();
      }}
    }}

    function updateCellSize() {{
      const wrap = document.querySelector('.puzzle-wrap');
      const controls = document.querySelector('.puzzle-controls');
      const wrapStyle = getComputedStyle(wrap);

      const horizontalPadding =
        parseFloat(wrapStyle.paddingLeft) + parseFloat(wrapStyle.paddingRight);

      const verticalPadding =
        parseFloat(wrapStyle.paddingTop) + parseFloat(wrapStyle.paddingBottom);

      const controlsHeight = controls ? controls.offsetHeight : 0;

      const availableWidth = Math.max(220, wrap.clientWidth - horizontalPadding);
      const availableHeight = Math.max(
        260,
        window.innerHeight - verticalPadding - controlsHeight - 16
      );

      const rowGap = 6 * (WORD_LENGTH - 1);
      const widthCell = Math.floor((availableWidth - rowGap) / WORD_LENGTH);

      const totalArrowHeight = 24 * (puzzleData.length - 1);
      const totalVerticalGaps = 4 * (puzzleData.length - 1);
      const heightCell = Math.floor((availableHeight - totalArrowHeight - totalVerticalGaps) / puzzleData.length);

      const cellSize = Math.max(26, Math.min(52, widthCell, heightCell));
      wrap.style.setProperty('--cell-size', `${{cellSize}}px`);
    }}

    function createArrow() {{
      const arrow = document.createElement('div');
      arrow.className = 'ladder-arrow';
      arrow.setAttribute('aria-hidden', 'true');
      arrow.innerHTML = `
        <svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true" focusable="false">
          <path d="M44 10h12v46h16L50 82 28 56h16z" fill="#111"/>
        </svg>
      `;
      return arrow;
    }}

    function createFixedCell(letter) {{
      const cell = document.createElement('div');
      cell.className = 'ladder-cell is-fixed';

      const span = document.createElement('div');
      span.className = 'ladder-fixed';
      span.textContent = letter;

      cell.appendChild(span);
      return cell;
    }}

    function createEditableCell(rowIndex, colIndex) {{
      const cell = document.createElement('div');
      cell.className = 'ladder-cell';

      const input = document.createElement('input');
      input.type = 'text';
      input.inputMode = 'text';
      input.maxLength = 1;
      input.autocomplete = 'off';
      input.spellcheck = false;
      input.setAttribute('aria-label', `Row ${{rowIndex + 1}}, Column ${{colIndex + 1}}`);
      input.dataset.row = rowIndex;
      input.dataset.col = colIndex;

      input.addEventListener('input', (e) => {{
        const cleaned = e.target.value.toUpperCase().replace(/[^A-Z]/g, '');
        e.target.value = cleaned.slice(0, 1);

        const cell = e.target.parentElement;
        if (cell) {{
          cell.classList.remove('is-changed');
        }}

        if (e.target.value) {{
          const next = inputMap.get(keyFor(rowIndex, colIndex + 1));
          if (next) {{
            next.focus();
            next.select();
          }}
        }}
      }});

      input.addEventListener('keydown', (e) => {{
        const row = Number(e.target.dataset.row);
        const col = Number(e.target.dataset.col);

        if (e.key === 'ArrowLeft') {{
          e.preventDefault();
          focusCell(row, col - 1);
        }} else if (e.key === 'ArrowRight') {{
          e.preventDefault();
          focusCell(row, col + 1);
        }} else if (e.key === 'ArrowUp') {{
          e.preventDefault();
          focusCell(row - 1, col);
        }} else if (e.key === 'ArrowDown') {{
          e.preventDefault();
          focusCell(row + 1, col);
        }} else if (e.key === 'Backspace') {{
          const cell = e.target.parentElement;
          if (cell) {{
            cell.classList.remove('is-changed');
          }}

          if (e.target.value === '') {{
            e.preventDefault();
            const prev = inputMap.get(keyFor(row, col - 1));
            if (prev) {{
              prev.value = '';
              const prevCell = prev.parentElement;
              if (prevCell) {{
                prevCell.classList.remove('is-changed');
              }}
              prev.focus();
            }}
          }}
        }} else if (e.key === ' ' || e.key === 'Spacebar') {{
          e.preventDefault();
        }}
      }});

      input.addEventListener('paste', (e) => {{
        e.preventDefault();
        const pasted = (e.clipboardData || window.clipboardData)
          .getData('text')
          .toUpperCase()
          .replace(/[^A-Z]/g, '');

        if (!pasted) return;

        const chars = pasted.slice(0, WORD_LENGTH - colIndex).split('');
        chars.forEach((char, i) => {{
          const target = inputMap.get(keyFor(rowIndex, colIndex + i));
          if (target) {{
            target.value = char;
            const cell = target.parentElement;
            if (cell) {{
              cell.classList.remove('is-changed');
            }}
          }}
        }});

        const finalCol = Math.min(WORD_LENGTH - 1, colIndex + chars.length - 1);
        focusCell(rowIndex, finalCol);
      }});

      cell.appendChild(input);
      inputMap.set(keyFor(rowIndex, colIndex), input);
      editableInputs.push(input);

      return cell;
    }}

    function buildPuzzle() {{
      stage.innerHTML = '';
      inputMap.clear();
      editableInputs.length = 0;

      puzzleData.forEach((row, rowIndex) => {{
        const rowEl = document.createElement('div');
        rowEl.className = 'ladder-row';

        const letters = (row.word || '').padEnd(WORD_LENGTH, ' ').slice(0, WORD_LENGTH).split('');

        for (let col = 0; col < WORD_LENGTH; col++) {{
          if (row.type === 'fixed') {{
            rowEl.appendChild(createFixedCell(letters[col].trim()));
          }} else {{
            rowEl.appendChild(createEditableCell(rowIndex, col));
          }}
        }}

        stage.appendChild(rowEl);

        if (rowIndex < puzzleData.length - 1) {{
          stage.appendChild(createArrow());
        }}
      }});

      if (editableInputs[0]) {{
        editableInputs[0].focus();
      }}
    }}

    function clearPuzzle() {{
      editableInputs.forEach(input => {{
        input.value = '';
        const cell = input.parentElement;
        if (cell) {{
          cell.classList.remove('is-changed');
        }}
      }});

      if (editableInputs[0]) {{
        editableInputs[0].focus();
      }}
    }}

    function showSolved() {{
      puzzleData.forEach((row, rowIndex) => {{
        if (row.type !== 'editable') return;

        const word = (solvedSteps[rowIndex] || '').padEnd(WORD_LENGTH, ' ').slice(0, WORD_LENGTH);
        const prevWord = (solvedSteps[rowIndex - 1] || '').padEnd(WORD_LENGTH, ' ').slice(0, WORD_LENGTH);

        [...word].forEach((char, colIndex) => {{
          const input = inputMap.get(keyFor(rowIndex, colIndex));
          if (input) {{
            input.value = char.trim();

            const cell = input.parentElement;
            if (cell) {{
              if (char !== prevWord[colIndex]) {{
                cell.classList.add('is-changed');
              }} else {{
                cell.classList.remove('is-changed');
              }}
            }}
          }}
        }});
      }});
    }}

    document.getElementById('puzzle-clear').addEventListener('click', clearPuzzle);
    document.getElementById('puzzle-solution').addEventListener('click', showSolved);

    updateCellSize();
    buildPuzzle();

    window.addEventListener('resize', updateCellSize);
  }})();
</script>
<!-- /puzzle -->

</body>
</html>
"""
    return html


def _save_html(html: str, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")


# =============================================================================
# Main
# =============================================================================
def main(ladder_input: Union[str, List[str]]):
    settings = current_settings()
    words = _parse_ladder(ladder_input)

    out = _out_dir()
    base = (settings["output_basename"] or "word_ladder").strip()

    puzzle_path = out / f"{base}_puzzle.png"
    key_path = out / f"{base}_key.png"
    html_path = out / f"{base}.html"

    output_type = str(settings.get("output_type", "PNG")).strip().upper()

    if output_type not in {"PNG", "HTML", "BOTH"}:
        raise ValueError('SETTINGS["output_type"] must be "PNG", "HTML", or "BOTH".')

    saved = []

    if output_type in {"PNG", "BOTH"}:
        puzzle_img = _make_image(words, is_key=False)
        key_img = _make_image(words, is_key=True)

        _save_png(puzzle_img, puzzle_path)
        _save_png(key_img, key_path)

        saved.append(puzzle_path)
        saved.append(key_path)

    if output_type in {"HTML", "BOTH"}:
        html = _build_html(words)
        _save_html(html, html_path)
        saved.append(html_path)

    print("Saved:")
    for path in saved:
        print(" -", path)
    print(f"Start: {words[0]}   End: {words[-1]}   Steps: {len(words)}")
