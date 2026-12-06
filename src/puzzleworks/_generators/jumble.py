import re
import math
import json
import html
from pathlib import Path
from typing import List, Tuple, Optional, Dict
from collections import Counter
from itertools import combinations
from PIL import Image, ImageDraw, ImageFont, ImageChops

from .._runtime import current_rng, current_settings, output_directory

# ============================================================
# SETTINGS
# ============================================================
SETTINGS = {
    "output_basename": "jumble",
    "output_type": "html",            # "png" or "html"
    "dpi": 300,
    "background_color": "transparent",   # "white", "transparent", "#RRGGBB", or (R,G,B)
    "font_path": None,               # e.g. "C:/Windows/Fonts/arial.ttf"
    "seed": None,                    # set None for random each run

    # Print layout and circled-letter rules
    "margin": 60,
    "row_gap": 34,
    "key_solution_gap": 80,
    "key_outer_margin": 80,
    "cell_size": 52,
    "border_width": 2,
    "stack_indent": None,
    "scramble_pad_x": 18,
    "scramble_pad_y": 14,
    "solution_cell": None,
    "solution_group_gap": 40,
    "scramble_font_size": 44,
    "answer_font_size": 36,
    "text_color": (0, 0, 0, 255),
    "line_color": (0, 0, 0, 255),
    "min_circled_per_word": 1,
    "max_circled_per_word": 3,
}

# ============================================================
# PATH HELPERS
# ============================================================
def get_output_dir(settings) -> Path:
    return output_directory(settings)

def out_path(settings, filename: str) -> Path:
    d = get_output_dir(settings)
    d.mkdir(parents=True, exist_ok=True)
    return d / filename

# ============================================================
# TEXT / FONT HELPERS
# ============================================================
def clean_words(words: List[str]) -> List[str]:
    return [w.strip().replace(" ", "").upper() for w in words if w.strip()]

def normalize_solution_phrase(solution: str) -> Tuple[str, List[int]]:
    """
    Accepts a phrase like "Touch It" (or "Touch it!"), returns:
      - sol_norm: letters-only string, spaces removed (e.g. "TOUCHIT")
      - group_lengths: per-word lengths (e.g. [5,2]) to draw a gap for spaces
    """
    if solution is None:
        solution = ""

    raw_groups = [g for g in re.split(r"\s+", solution.strip().upper()) if g]
    groups = [re.sub(r"[^A-Z]", "", g) for g in raw_groups]
    groups = [g for g in groups if g]

    sol_norm = "".join(groups)
    group_lengths = [len(g) for g in groups]

    if not sol_norm:
        raise ValueError("Solution phrase must contain at least one A–Z letter.")
    return sol_norm, group_lengths

# ============================================================
# ✅ OPTION A: DERANGEMENT-BIASED SCRAMBLE (better-looking scrambles)
# ============================================================
def scramble_word(word: str, attempts: int = 300) -> str:
    """
    Scramble that *favors* moving letters away from their original positions.
    - Rejects exact original.
    - Penalizes fixed positions and adjacent "unchanged" pairs.
    - Always returns something (safe fallback).
    """
    letters = list(word)
    n = len(letters)

    if n <= 2:
        rev = word[::-1]
        return rev if rev != word else word

    original = letters[:]

    def score(arr: List[str]) -> float:
        fixed = sum(1 for i in range(n) if arr[i] == original[i])
        adjacent = sum(
            1 for i in range(n - 1)
            if arr[i] == original[i] and arr[i + 1] == original[i + 1]
        )
        return fixed * 10 + adjacent * 5

    best = None
    best_s = float("inf")

    for _ in range(attempts):
        arr = original[:]
        current_rng().shuffle(arr)
        if arr == original:
            continue
        s = score(arr)
        if s < best_s:
            best_s = s
            best = arr
            if best_s == 0:
                break

    if best is None:
        arr = original[::-1]
        if arr == original:
            current_rng().shuffle(arr)
        best = arr

    return "".join(best)

def load_fonts(path: Optional[str]):
    settings = current_settings()
    def load(size):
        if path:
            return ImageFont.truetype(path, size)
        for name in ("arial.ttf", "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
            try:
                return ImageFont.truetype(name, size)
            except Exception:
                continue
        return ImageFont.load_default()

    return {
        "scramble": load(settings["scramble_font_size"]),
        "answer": load(settings["answer_font_size"]),
    }

def parse_background(bg):
    if isinstance(bg, str):
        if bg.lower() == "transparent":
            return (0, 0, 0, 0), "RGBA"
        if bg.lower() == "white":
            return (255, 255, 255, 255), "RGBA"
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

# ============================================================
# DRAWING UTILITIES
# ============================================================
def draw_centered_text(draw: ImageDraw.ImageDraw, x0, y0, x1, y1, text, font):
    settings = current_settings()
    draw.text(((x0 + x1) / 2, (y0 + y1) / 2), text, font=font, fill=settings["text_color"], anchor="mm")

def circle_bbox(cx0, cy0, size):
    settings = current_settings()
    pad = max(1, (settings["border_width"] + 1) // 2)
    return (cx0 + pad, cy0 + pad, cx0 + size - pad, cy0 + size - pad)

def draw_smooth_circle(base, bbox):
    settings = current_settings()
    scale = 3
    x0, y0, x1, y1 = bbox
    w = (x1 - x0) * scale
    h = (y1 - y0) * scale
    tmp = Image.new("RGBA", (w + 6, h + 6), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    d.ellipse([3, 3, w + 3, h + 3], outline=settings["line_color"], width=max(1, settings["border_width"] * scale))
    tmp = tmp.resize((x1 - x0, y1 - y0), Image.LANCZOS)
    base.alpha_composite(tmp, (x0, y0))

# ============================================================
# CONSISTENT CONTENT BBOX (ALWAYS ALPHA-BASED)
# ============================================================
def content_bbox_alpha(img: Image.Image) -> Optional[Tuple[int, int, int, int]]:
    img_rgba = img.convert("RGBA")
    alpha = img_rgba.split()[3]
    return alpha.getbbox()

def compose_key_exact_gap(rows_img: Image.Image, sol_img: Image.Image, gap: int) -> Image.Image:
    rb = content_bbox_alpha(rows_img) or (0, 0, rows_img.width, rows_img.height)
    sb = content_bbox_alpha(sol_img) or (0, 0, sol_img.width, sol_img.height)

    r_x0, r_y0, r_x1, r_y1 = rb
    s_x0, s_y0, s_x1, s_y1 = sb

    r_w, r_h = (r_x1 - r_x0), (r_y1 - r_y0)
    s_w, s_h = (s_x1 - s_x0), (s_y1 - s_y0)

    out_w = max(r_w, s_w)
    out_h = r_h + gap + s_h
    out = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))

    r_dx = (out_w - r_w) // 2 - r_x0
    r_dy = 0 - r_y0
    out.alpha_composite(rows_img.convert("RGBA"), (r_dx, r_dy))

    s_dx = (out_w - s_w) // 2 - s_x0
    s_dy = r_h + gap - s_y0
    out.alpha_composite(sol_img.convert("RGBA"), (s_dx, s_dy))

    return out

# ============================================================
# ✅ NEW: OUTER MARGIN WRAPPER (KEY ONLY)
# ============================================================
def add_outer_margin(img: Image.Image, margin: int) -> Image.Image:
    if margin <= 0:
        return img
    w, h = img.size
    out = Image.new("RGBA", (w + margin * 2, h + margin * 2), (0, 0, 0, 0))
    out.alpha_composite(img, (margin, margin))
    return out

# ============================================================
# SCRAMBLE BOX: grid-snapped but tight to text
# ============================================================
def snapped_scramble_box(word_len: int, scrambled_text: str, draw: ImageDraw.ImageDraw, font: ImageFont.ImageFont):
    settings = current_settings()
    answer_w = word_len * settings["cell_size"]
    text_w = int(draw.textlength(scrambled_text, font=font))
    desired = text_w + 2 * settings["scramble_pad_x"]
    box_w = int(math.ceil(desired / settings["cell_size"]) * settings["cell_size"])
    box_w = min(box_w, answer_w)

    text_h = draw.textbbox((0, 0), "A", font=font)[3]
    top_h = int(text_h + 2 * settings["scramble_pad_y"])
    return box_w, top_h

# ============================================================
# CIRCLE ASSIGNMENT (robust, order-free)
# ============================================================
def all_circle_choices_for_word(word: str) -> Dict[int, List[Tuple[List[int], Counter, float]]]:
    settings = current_settings()
    n = len(word)
    center = (n - 1) / 2
    out: Dict[int, List[Tuple[List[int], Counter, float]]] = {}
    max_k = min(settings["max_circled_per_word"], n)

    for k in range(settings["min_circled_per_word"], max_k + 1):
        choices = []
        for idxs in combinations(range(n), k):
            idxs = list(idxs)
            counts = Counter(word[i] for i in idxs)
            score = sum(abs(i - center) for i in idxs)
            choices.append((idxs, counts, score))
        choices.sort(key=lambda t: t[2])
        out[k] = choices

    return out

def can_cover(a: Counter, b: Counter) -> bool:
    return all(a.get(ch, 0) >= cnt for ch, cnt in b.items())

def subtract_counter(a: Counter, b: Counter):
    for ch, cnt in b.items():
        a[ch] -= cnt
        if a[ch] <= 0:
            del a[ch]

def assign_circles_order_free(words: List[str], sol_norm: str) -> List[List[int]]:
    settings = current_settings()
    n = len(words)
    L = len(sol_norm)

    if L < n * settings["min_circled_per_word"]:
        raise ValueError("Solution has too few letters for the minimum circled letters per word.")
    if L > n * settings["max_circled_per_word"]:
        raise ValueError("Solution has too many letters for the maximum circled letters per word.")

    remaining = Counter(sol_norm)

    all_letters = Counter("".join(words))
    if not can_cover(all_letters, remaining):
        missing = []
        for ch, cnt in remaining.items():
            have = all_letters.get(ch, 0)
            if have < cnt:
                missing.append(f"{ch}×{cnt - have}")
        raise ValueError("Some solution letters are not available across the provided words: " + ", ".join(missing))

    choices_per_word = [all_circle_choices_for_word(w) for w in words]

    word_order = list(range(n))
    word_order.sort(key=lambda i: sum(remaining.get(ch, 0) for ch in set(words[i])))

    picks: List[Optional[List[int]]] = [None] * n

    def rec(t: int) -> bool:
        words_left = n - t
        letters_left = sum(remaining.values())

        if letters_left < words_left * settings["min_circled_per_word"]:
            return False
        if letters_left > words_left * settings["max_circled_per_word"]:
            return False

        if t == n:
            return letters_left == 0

        wi = word_order[t]
        for k in range(settings["min_circled_per_word"], min(settings["max_circled_per_word"], len(words[wi])) + 1):
            if k > letters_left:
                continue

            after_letters = letters_left - k
            after_words = words_left - 1

            if after_words > 0:
                if after_letters < after_words * settings["min_circled_per_word"]:
                    continue
                if after_letters > after_words * settings["max_circled_per_word"]:
                    continue
            else:
                if after_letters != 0:
                    continue

            for idxs, used_counts, _score in choices_per_word[wi][k]:
                if not can_cover(remaining, used_counts):
                    continue

                subtract_counter(remaining, used_counts)
                picks[wi] = idxs

                if rec(t + 1):
                    return True

                remaining.update(used_counts)
                picks[wi] = None

        return False

    if not rec(0):
        raise ValueError(
            "Could not assign circled letters to match the solution.\n"
            "Even though order doesn't matter, some letters may not be placeable with 1–3 per word."
        )

    return [p if p is not None else [] for p in picks]

# ============================================================
# DRAW PAGES (ALWAYS DRAW ON TRANSPARENT FOR CONSISTENT LAYOUT)
# ============================================================
def draw_rows(words, scrambled, circled_indices, fonts, show_letters):
    settings = current_settings()
    stack_indent = settings["stack_indent"]
    if stack_indent is None:
        stack_indent = settings["cell_size"]
    tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)

    sample_h = td.textbbox((0, 0), "A", font=fonts["scramble"])[3]
    top_h = int(sample_h + 2 * settings["scramble_pad_y"])

    max_w = max(stack_indent + len(w) * settings["cell_size"] for w in words)
    w_img = int(settings["margin"] * 2 + max_w)
    h_img = int(settings["margin"] * 2 + len(words) * (top_h + settings["cell_size"]) + (len(words) - 1) * settings["row_gap"])

    img = Image.new("RGBA", (w_img, h_img), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    y = settings["margin"]
    for w, s, idxs in zip(words, scrambled, circled_indices):
        ax = settings["margin"] + stack_indent

        box_w, top_h_row = snapped_scramble_box(len(w), s, d, fonts["scramble"])

        x0 = ax
        y0 = y
        x1 = x0 + box_w
        y1 = y0 + top_h_row

        d.rectangle([x0, y0, x1, y1], outline=settings["line_color"], width=settings["border_width"])
        draw_centered_text(d, x0, y0, x1, y1, s, fonts["scramble"])

        ay = y1
        idx_set = set(idxs)

        for i, ch in enumerate(w):
            cx0 = ax + i * settings["cell_size"]
            cy0 = ay
            cx1 = cx0 + settings["cell_size"]
            cy1 = cy0 + settings["cell_size"]

            d.rectangle([cx0, cy0, cx1, cy1], outline=settings["line_color"], width=settings["border_width"])

            if i in idx_set:
                draw_smooth_circle(img, circle_bbox(cx0, cy0, settings["cell_size"]))

            if show_letters:
                draw_centered_text(d, cx0, cy0, cx1, cy1, ch, fonts["answer"])

        y = ay + settings["cell_size"] + settings["row_gap"]

    return img

def draw_solution(sol_norm, group_lengths, fonts, show_letters):
    settings = current_settings()
    solution_cell = settings["solution_cell"]
    if solution_cell is None:
        solution_cell = settings["cell_size"]
    total_cells = sum(group_lengths)
    width = int(settings["margin"] * 2 + total_cells * solution_cell + (len(group_lengths) - 1) * settings["solution_group_gap"])
    height = int(settings["margin"] * 2 + solution_cell)

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    x = settings["margin"]
    idx = 0
    for gi, gl in enumerate(group_lengths):
        if gi > 0:
            x += settings["solution_group_gap"]
        for _ in range(gl):
            cx0 = x
            cy0 = settings["margin"]
            cx1 = cx0 + solution_cell
            cy1 = cy0 + solution_cell

            d.rectangle([cx0, cy0, cx1, cy1], outline=settings["line_color"], width=settings["border_width"])
            draw_smooth_circle(img, circle_bbox(cx0, cy0, solution_cell))

            if show_letters:
                draw_centered_text(d, cx0, cy0, cx1, cy1, sol_norm[idx], fonts["answer"])

            idx += 1
            x += solution_cell

    return img

# ============================================================
# FINAL BACKGROUND APPLICATION
# ============================================================
def apply_user_background(img: Image.Image, bg_rgba: Tuple[int, int, int, int]) -> Image.Image:
    img = img.convert("RGBA")
    if bg_rgba[3] == 0:
        return img
    bg = Image.new("RGBA", img.size, bg_rgba)
    bg.alpha_composite(img)
    return bg

# ============================================================
# SAVE
# ============================================================
def save_png(img: Image.Image, settings, filename: str):
    dpi = int(settings.get("dpi", 300))
    img.save(out_path(settings, filename), dpi=(dpi, dpi))

def save_text(text: str, settings, filename: str):
    path = out_path(settings, filename)
    path.write_text(text, encoding="utf-8")
    return path

# ============================================================
# HTML OUTPUT
# ============================================================
def split_solution_groups(sol_norm: str, group_lengths: List[int]) -> List[str]:
    groups = []
    i = 0
    for gl in group_lengths:
        groups.append(sol_norm[i:i + gl])
        i += gl
    return groups

def build_jumble_html(words: List[str], scrambled: List[str], circled_indices: List[List[int]], sol_norm: str, group_lengths: List[int]) -> str:
    solution_groups = split_solution_groups(sol_norm, group_lengths)

    word_rows_html = []
    answers = {}

    for wi, (word, scramble, circled) in enumerate(zip(words, scrambled, circled_indices), start=1):
        answers[f"word{wi}"] = word
        circled_set = set(circled)

        cells = []
        for ci in range(len(word)):
            cell_class = "cell circled" if ci in circled_set else "cell"
            cells.append(
                f'<div class="{cell_class}"><input maxlength="1" data-group="word{wi}" data-index="{ci}"></div>'
            )

        word_rows_html.append(
            "\n".join([
                '        <div class="wordrow">',
                f'          <div class="scramble">{html.escape(scramble)}</div>',
                '          <div class="letters">',
                *[f"            {c}" for c in cells],
                '          </div>',
                '        </div>'
            ])
        )

    final_groups_html = []
    for gi, group in enumerate(solution_groups, start=1):
        answers[f"final{gi}"] = group
        cells = []
        for ci in range(len(group)):
            cells.append(
                f'<div class="fcell"><input maxlength="1" data-group="final{gi}" data-index="{ci}"></div>'
            )

        final_groups_html.append(
            "\n".join([
                '            <div class="finalgroup">',
                *[f"              {c}" for c in cells],
                '            </div>'
            ])
        )

    answers_json = json.dumps(answers, ensure_ascii=False)
    order_json = json.dumps(list(answers.keys()), ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Interactive Jumble Puzzle</title>
</head>
<body style="margin:0;background:transparent;">
<!-- puzzle -->
<div id="cp-jumble-wrap">
  <style>
    #cp-jumble-wrap{{
      --b:#1f1f1f; --m:#666; --p:rgba(255,255,255,.94); --f:"Trebuchet MS","Segoe UI",Arial,sans-serif;
      --cell:32px; --fcell:34px; --word:31px; --input:20px; --final:21px;
      max-width:800px; margin:0 auto; font-family:var(--f); color:#111; background:transparent;
    }}
    #cp-jumble-wrap *{{box-sizing:border-box}}
    #cp-jumble-wrap .jp{{padding:10px; background:transparent}}
    #cp-jumble-wrap .top{{display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px 12px; margin-bottom:10px}}
    #cp-jumble-wrap .title{{margin:0; font-size:14px; line-height:1.35; max-width:520px}}
    #cp-jumble-wrap .actions{{display:flex; flex-wrap:wrap; gap:6px}}
    #cp-jumble-wrap button{{
      border:2px solid var(--b); background:#fff; color:#111; padding:7px 10px; border-radius:999px;
      cursor:pointer; font:inherit; font-size:12px; line-height:1;
    }}
    #cp-jumble-wrap .layout{{display:grid; grid-template-columns:minmax(0,1fr) minmax(260px,.92fr); gap:16px; align-items:start}}
    #cp-jumble-wrap .right{{display:flex; flex-direction:column; gap:12px}}
    #cp-jumble-wrap .wordrow{{margin-bottom:14px}}
    #cp-jumble-wrap .scramble{{
      display:inline-block; min-width:140px; border:2px solid var(--b); background:var(--p);
      padding:5px 10px 6px; font-size:var(--word); line-height:1; text-transform:uppercase;
    }}
    #cp-jumble-wrap .letters,#cp-jumble-wrap .finalgroup{{display:flex; gap:0; flex-wrap:nowrap}}
    #cp-jumble-wrap .cell,#cp-jumble-wrap .fcell{{
      position:relative; background:rgba(255,255,255,.94); border:2px solid var(--b); border-right:none;
    }}
    #cp-jumble-wrap .cell{{width:var(--cell); height:38px; flex:0 0 var(--cell)}}
    #cp-jumble-wrap .fcell{{width:var(--fcell); height:38px; flex:0 0 var(--fcell)}}
    #cp-jumble-wrap .cell:last-child,#cp-jumble-wrap .fcell:last-child{{border-right:2px solid var(--b)}}
    #cp-jumble-wrap input{{
      width:100%; height:100%; border:none; outline:none; background:transparent; text-align:center;
      text-transform:uppercase; font-family:var(--f); color:#111; padding:0; position:relative; z-index:2;
    }}
    #cp-jumble-wrap .cell input{{font-size:var(--input)}}
    #cp-jumble-wrap .fcell input{{font-size:var(--final)}}
    #cp-jumble-wrap .circled:after,#cp-jumble-wrap .fcell:after{{
      content:""; position:absolute; width:23px; height:23px; border:2px solid var(--b); border-radius:50%;
      top:50%; left:50%; transform:translate(-50%,-50%); pointer-events:none; z-index:1;
    }}
    #cp-jumble-wrap .cartoon{{background:var(--p); padding:2px}}
    #cp-jumble-wrap .slot{{
      min-height:220px; border-radius:14px; background:rgba(255,255,255,.55);
      display:flex; align-items:center; justify-content:center; text-align:center; padding:0px; overflow:hidden;
      color:var(--m); font-size:15px; line-height:1.35;
    }}
    #cp-jumble-wrap .slot img,#cp-jumble-wrap .slot figure,#cp-jumble-wrap .slot .wp-block-image{{
      max-width:100%; width:100%; margin:0;
    }}
    #cp-jumble-wrap .slot img{{display:block; height:auto; border-radius:8px}}
    #cp-jumble-wrap .answer p{{margin:0 0 10px; font-size:14px; line-height:1.35}}
    #cp-jumble-wrap .final{{display:flex; flex-wrap:wrap; gap:10px 18px; align-items:center}}
    #cp-jumble-wrap .note{{margin-top:10px; font-size:11px; color:var(--m); line-height:1.35}}
    @media (max-width:760px){{
      #cp-jumble-wrap .layout{{grid-template-columns:1fr}}
      #cp-jumble-wrap .left{{order:1}}
      #cp-jumble-wrap .right{{order:2}}
    }}
    @media (max-width:520px){{
      #cp-jumble-wrap{{--cell:28px; --fcell:30px; --word:25px; --input:17px; --final:18px}}
      #cp-jumble-wrap .jp{{padding:8px}}
      #cp-jumble-wrap .title,#cp-jumble-wrap .answer p{{font-size:13px}}
      #cp-jumble-wrap .cell,#cp-jumble-wrap .fcell{{height:34px}}
      #cp-jumble-wrap .circled:after,#cp-jumble-wrap .fcell:after{{width:20px; height:20px}}
      #cp-jumble-wrap .slot{{min-height:180px; font-size:14px}}
    }}
  </style>

  <div class="jp">
    <div class="top">
      <p class="title">Unscramble these Jumbles, one letter to each square, to form words. Then arrange the circled letters to form the surprise answer suggested by the cartoon.</p>
      <div class="actions">
        <button id="jp-show-solution" type="button">Show Solution</button>
        <button id="jp-clear-board" type="button">Clear Board</button>
      </div>
    </div>

    <div class="layout">
      <div class="left">
{chr(10).join(word_rows_html)}
      </div>

      <div class="right">
        <div class="cartoon">
          <div class="slot">
            add your image here
          </div>
        </div>

        <div class="answer">
          <p>Now arrange the circled letters to form the surprise answer, as suggested by the cartoon.</p>
          <div class="final">
{chr(10).join(final_groups_html)}
          </div>
        </div>
      </div>
    </div>
  </div>

  <script>
    (function () {{
      const wrap = document.getElementById("cp-jumble-wrap");
      if (!wrap || wrap.dataset.init) return;
      wrap.dataset.init = "1";

      const answers = {answers_json};
      const order = {order_json};
      const $ = (sel, el = wrap) => Array.from(el.querySelectorAll(sel));
      const group = g => $('input[data-group="' + g + '"]');
      const clean = v => (v || "").replace(/[^a-z]/gi, "").toUpperCase().slice(0,1);
      const move = (input, dir) => {{
        const g = input.dataset.group, list = group(g), i = +input.dataset.index + dir;
        if (list[i]) return list[i].focus(), list[i].select();
        const gi = order.indexOf(g) + dir;
        if (order[gi]) {{
          const next = group(order[gi]);
          if (next.length) {{
            const target = dir > 0 ? next[0] : next[next.length - 1];
            target.focus(); target.select();
          }}
        }}
      }};

      const inputs = $("input");
      inputs.forEach(input => {{
        input.addEventListener("input", function () {{
          this.value = clean(this.value);
          if (this.value) move(this, 1);
        }});
        input.addEventListener("keydown", function (e) {{
          if (e.key === "Backspace" && !this.value) {{ e.preventDefault(); move(this, -1); }}
          if (e.key === "ArrowLeft") {{ e.preventDefault(); move(this, -1); }}
          if (e.key === "ArrowRight") {{ e.preventDefault(); move(this, 1); }}
          if (e.key === " ") e.preventDefault();
        }});
        input.addEventListener("paste", function (e) {{
          e.preventDefault();
          const letters = ((e.clipboardData || window.clipboardData).getData("text") || "").replace(/[^a-z]/gi, "").toUpperCase().split("");
          let cur = this;
          letters.forEach(letter => {{
            if (!cur) return;
            cur.value = letter;
            const list = group(cur.dataset.group), i = +cur.dataset.index;
            cur = list[i + 1] || null;
          }});
          if (cur) cur.focus();
        }});
      }});

      wrap.querySelector("#jp-show-solution").addEventListener("click", () => {{
        Object.keys(answers).forEach(g => group(g).forEach((input, i) => input.value = answers[g][i] || ""));
      }});

      wrap.querySelector("#jp-clear-board").addEventListener("click", () => {{
        inputs.forEach(i => i.value = "");
        if (inputs[0]) inputs[0].focus();
      }});

      if (inputs[0]) inputs[0].focus();
    }})();
  </script>
</div>
<!-- /puzzle -->
</body>
</html>
"""

# ============================================================
# MAIN
# ============================================================
def generate_jumble(words_csv: str, solution_phrase: str, settings=SETTINGS):
    seed = settings.get("seed", None)
    if seed is not None:
        current_rng().seed(seed)

    words = clean_words(words_csv.split(","))
    current_rng().shuffle(words)

    sol_norm, group_lengths = normalize_solution_phrase(solution_phrase)

    circled_indices = assign_circles_order_free(words, sol_norm)
    scrambled = [scramble_word(w) for w in words]

    output_type = str(settings.get("output_type", "png")).strip().lower()
    base = settings.get("output_basename", "jumble")

    if output_type == "html":
        html_text = build_jumble_html(words, scrambled, circled_indices, sol_norm, group_lengths)
        html_file = save_text(html_text, settings, f"{base}.html")
        print("Saved:", html_file)
        return

    fonts = load_fonts(settings.get("font_path"))

    user_bg_rgba, _mode = parse_background(settings.get("background_color", "white"))

    puzzle = draw_rows(words, scrambled, circled_indices, fonts, show_letters=False)
    solution_img = draw_solution(sol_norm, group_lengths, fonts, show_letters=False)

    key_rows = draw_rows(words, scrambled, circled_indices, fonts, show_letters=True)
    key_solution = draw_solution(sol_norm, group_lengths, fonts, show_letters=True)
    key = compose_key_exact_gap(key_rows, key_solution, settings["key_solution_gap"])

    key = add_outer_margin(key, settings["key_outer_margin"])

    puzzle_out = apply_user_background(puzzle, user_bg_rgba)
    solution_out = apply_user_background(solution_img, user_bg_rgba)
    key_out = apply_user_background(key, user_bg_rgba)

    save_png(puzzle_out, settings, f"{base}.png")
    save_png(solution_out, settings, f"{base}_solution.png")
    save_png(key_out, settings, f"{base}_key.png")

    print("Saved:", out_path(settings, f"{base}.png"))
    print("Saved:", out_path(settings, f"{base}_solution.png"))
    print("Saved:", out_path(settings, f"{base}_key.png"))
