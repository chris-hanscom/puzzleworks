# PuzzleWorks

Create printable and interactive mazes, crosswords, word searches, and more. PuzzleWorks includes 16 generators with a shared Python API and PNG, PDF, and HTML output.

## Install

PuzzleWorks requires Python 3.10 or newer. Install the latest release from [PyPI](https://pypi.org/project/puzzleworks/) or browse the [release history](https://pypi.org/project/puzzleworks/#history).

```sh
python -m pip install puzzleworks
```

To install from a checkout, run this command from the directory containing `pyproject.toml`.

```sh
python -m pip install .
```

## Create a puzzle

```python
from puzzleworks import generate

generate(
    "maze-perfect",
    shape="heart",
    output_type="png",
    output_dir="my_puzzles",
    output_basename="heart_maze",
    seed=42,
)
```

This writes `heart_maze.png` and `heart_maze_solved.png` to `my_puzzles/`. For a standalone interactive version, choose `output_type="html"` and open the resulting file in a browser.

## Use your own mask

Perfect Maze and Shaped Criss-Cross accept a black silhouette on a white background. Pass `shape="mask"` and `mask_path="your_shape.png"`. They each expose `mask_threshold` and `mask_invert` for other mask images. Perfect Maze also supports `mask_preserve_aspect=True` for custom masks. The built-in heart preserves its proportions by default. The included mask file is under `src/puzzleworks/masks/heart.png`.

```python
entries = [
    ("DOME", "Capitol topper"),
    ("EQUATOR", "It keeps north and south apart"),
    ("ROTUNDA", "A round room"),
    ("ARC", "A curved line"),
    ("CRESCENT", "A phase of the Moon"),
    ("TORQUE", "A twisting force"),
    ("EQUATION", "A statement of equality"),
    ("NODE", "A connection point"),
    ("EQUINOXES", "Days when day and night are nearly equal"),
    ("SEGMENT", "A portion cut off"),
    ("TRAJECTORY", "A flight path"),
    ("YAWED", "Turned off course"),
]

generate("criss-cross-shape", entries, shape="heart", output_basename="heart_chain")
```

In a Shaped Criss-Cross, each answer ends with the next answer's first letter, including the last answer and the first.

## Settings

Use `defaults(name)` to see the settings a generator starts with, or jump to the [settings reference](#settings-reference) below. Pass just the options you want to change. A keyword override takes precedence over the same option in the `settings` dictionary.

```python
from pprint import pprint
from puzzleworks import defaults, generate

pprint(defaults("word-find"))

print_settings = dict(output_type="png", dpi=300, output_dir="my_puzzles")
generate(
    "word-find",
    "horse, barn, arena, trail",
    settings=print_settings,
    output_basename="barn_words",
    grid_size_width=12,
    grid_size_height=12,
    seed=12,
)
```

### Settings shared by all generators

| Setting | Default | What it controls |
| --- | --- | --- |
| `output_type` | [Varies by puzzle](#generators) | Output format. The generator table lists the supported choices. |
| `output_basename` | Varies by puzzle | Base name used for generated files. See the puzzle's settings table for its default. |
| `output_dir` | `None` | Files go to `./puzzles/` unless you choose a directory or enable `save_to_desktop`. |
| `save_to_desktop` | `False` | Set to `True` to save to your Desktop when `output_dir` is `None`. |
| `dpi` | `300` | Resolution used for print output. |

Check each generator's table for its seed setting and other options. Compound Path accepts the shared settings as top-level overrides and also exposes nested settings groups.

## Generators

Pass the listed inputs to `generate()` in order after the puzzle name. Select a puzzle name to jump to its settings. Call `puzzles()` to get the names and formats in Python.

| Puzzle name | Inputs | Supported formats | Default format |
| --- | --- | --- | --- |
| [`center-stage`](#center-stage) | Across word list, down word list, center word | PNG | `png` |
| [`cipher`](#cipher) | Phrase | HTML, PNG, PDF | `html` |
| [`compound-path`](#compound-path) | List of comma-separated paths. Add `*` after a word to hide it in the puzzle. | PNG | `png` |
| [`criss-cross`](#criss-cross) | List of `(word, clue)` pairs | PNG, PDF, HTML | `png` |
| [`criss-cross-shape`](#criss-cross-shape) | List of `(word, clue)` pairs forming a closed chain | PNG, PDF | `png` |
| [`crossword`](#crossword) | Word list configured through `wordlist_path` | PNG, PDF | `png` |
| [`jumble`](#jumble) | Comma-separated words, solution phrase | HTML, PNG | `html` |
| [`masyu`](#masyu) | None | PNG | `png` |
| [`maze-letter`](#maze-letter) | Phrase | HTML, PNG, PDF | `html` |
| [`maze-perfect`](#maze-perfect) | None | HTML, PNG | `html` |
| [`regions`](#regions) | None | PNG, PDF | `png` |
| [`single-word-search`](#single-word-search) | Word to find | PNG | `png` |
| [`stacked-puzzle`](#stacked-puzzle) | Comma-separated words, target phrase | PNG, PDF | `png` |
| [`word-find`](#word-find) | Comma-separated words | HTML, PNG, PDF | `html` |
| [`word-ladder`](#word-ladder) | A list or comma-separated sequence of words differing by one letter at each step | HTML, PNG, or both | `html` |
| [`word-spiral`](#word-spiral) | Inward `(word, clue)` pairs, outward `(word, clue)` pairs. Their concatenated answers must read in opposite directions. | PNG, PDF | `png` |

## Settings reference

Each table lists the exact setting names and default values returned by `defaults(name)`. Values use Python syntax, including `None`, `True`, and `False`. Where a generator supports alternate names, both names set the same option. The available formats for each generator are listed above. Format names are case-insensitive when passed to `generate()`.

### center-stage

Typography scales with the grid cell size. `title_cell_scale` controls cell size in the title row, while `title_font_scale` controls the letters in that row.

| Setting | Default |
| --- | --- |
| `output_basename` | `'center_stage'` |
| `dpi` | `300` |
| `cell_size` | `120` |
| `outer_margin` | `100` |
| `title_gap` | `100` |
| `title_cell_scale` | `0.75` |
| `title_font_scale` | `0.48` |
| `title_cells_bold` | `True` |
| `title_cell_gap` | `8` |
| `letter_font_scale` | `0.55` |
| `outer_letters_bold` | `False` |
| `center_letters_bold` | `True` |
| `grid_line_width` | `4` |
| `cell_corner_radius_ratio` | `0.12` |
| `background_color` | `'#FFFFFF'` |
| `grid_color` | `(0, 0, 0)` |
| `letter_color` | `(0, 0, 0)` |
| `title_color` | `(85, 10, 15)` |
| `shade_fill_color` | `(210, 220, 230)` |
| `font_path` | `None` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |
| `output_type` | `'png'` |

### cipher

Choose `substitution`, `caesar`, `atbash`, or `random` for `cipher_type`. Set an explicit `caesar_shift` for a fixed shift. `prefill_letter_qty` counts distinct coded letters, so revealing one can fill several boxes. The `show_hints` setting controls the footer on PNG and PDF answer keys.

| Setting | Default |
| --- | --- |
| `output_type` | `'html'` |
| `output_basename` | `'cipher_puzzle'` |
| `dpi` | `300` |
| `title_text` | `''` |
| `key_title_text` | `''` |
| `cipher_type` | `'substitution'` |
| `caesar_shift` | `None` |
| `seed` | `None` |
| `prefill_letter_qty` | `0` |
| `box_size` | `60` |
| `box_gap` | `10` |
| `space_width` | `40` |
| `punct_width` | `18` |
| `cipher_to_box_gap` | `10` |
| `line_gap` | `42` |
| `font_path` | `None` |
| `title_font_size` | `92` |
| `cipher_font_size` | `44` |
| `answer_font_size` | `44` |
| `hint_font_size` | `32` |
| `background_color` | `'#ffffff'` |
| `text_color` | `(0, 0, 0)` |
| `box_outline` | `(0, 0, 0)` |
| `box_outline_width` | `2` |
| `show_hints` | `True` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |

### compound-path

Dotted names in the table show the nesting inside `settings`. For example, pass `settings={"grid": {"rows": 5}}` to change the row count while keeping the other grid defaults. Top-level aliases are listed below the table.

| Setting | Default |
| --- | --- |
| `output.basename` | `'compound_grid'` |
| `output.dpi` | `300` |
| `output.output_dir` | `None` |
| `output.save_to_desktop` | `False` |
| `grid.rows` | `4` |
| `grid.cols` | `4` |
| `grid.cell_size` | `300` |
| `grid.cell_gap` | `58` |
| `grid.gap_multiplier` | `1.45` |
| `grid.outer_margin` | `120` |
| `grid.cell_w_scale` | `1.55` |
| `grid.cell_h_scale` | `0.85` |
| `cells.corner_radius_ratio` | `0.18` |
| `cells.border_width` | `12` |
| `cells.given_fill` | `'#1F3F6B'` |
| `cells.normal_fill` | `'#bcbcbc'` |
| `colors.background` | `'#ececec'` |
| `colors.gold_border` | `'#C9A227'` |
| `colors.arrow` | `'#1f2937'` |
| `colors.text_normal` | `'#0F172A'` |
| `colors.text_given` | `'#FFFFFF'` |
| `text.font_path` | `None` |
| `text.font_scale` | `0.26` |
| `text.bold` | `True` |
| `text.padding_ratio` | `0.1` |
| `arrows.line_width` | `12` |
| `arrows.tail_extra` | `3` |
| `arrows.head_length` | `72` |
| `arrows.head_half` | `36` |
| `arrows.end_overlap` | `18` |
| `arrows.start_offset` | `0` |
| `output_type` | `'png'` |

| Alternative setting name | Setting |
| --- | --- |
| `output_dir` | `output.output_dir` |
| `output_basename` | `output.basename` |
| `save_to_desktop` | `output.save_to_desktop` |
| `dpi` | `output.dpi` |
| `font_path` | `text.font_path` |
| `background_color` | `colors.background` |
| `cell_size` | `grid.cell_size` |

### criss-cross

Choose `portrait`, `landscape`, `square`, or `none` for `layout_bias`. `portrait_ratio` and `landscape_ratio` are target height-to-width ratios. `clues_filename` accepts a filename or a path.

| Setting | Default |
| --- | --- |
| `output_type` | `'png'` |
| `output_basename` | `'crisscross'` |
| `dpi` | `300` |
| `title_text` | `''` |
| `key_title_text` | `''` |
| `cell_size` | `60` |
| `margin` | `50` |
| `border_width` | `2` |
| `font_path` | `None` |
| `letter_font_size` | `34` |
| `title_font_scale` | `1.2` |
| `number_font_size` | `14` |
| `background_color` | `'#ffffff'` |
| `max_attempts` | `400` |
| `placement_tries_per_word` | `10000` |
| `trim_empty_border` | `True` |
| `clues_filename` | `None` |
| `layout_bias` | `'square'` |
| `portrait_ratio` | `1.35` |
| `landscape_ratio` | `0.75` |
| `bias_strength` | `3.0` |
| `hide_numbers` | `False` |
| `hidden_word` | `''` |
| `final_word_box_size` | `None` |
| `final_word_box_gap` | `6` |
| `final_word_space_width` | `0.55` |
| `final_word_border_width` | `None` |
| `final_word_padding_top` | `90` |
| `final_word_padding_bottom` | `30` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |
| `seed` | `None` |

### criss-cross-shape

Choose `circle`, `square`, `heart`, or `mask` for `shape`. For a custom mask, supply `mask_path`. `mask_threshold=None` selects a threshold automatically. Set `descrambled_word` to add the final answer strip.

| Setting | Default |
| --- | --- |
| `output_type` | `'png'` |
| `output_basename` | `'cross_shape'` |
| `dpi` | `300` |
| `canvas_size_px` | `2000` |
| `margin_px` | `90` |
| `background_color` | `'#ffffff'` |
| `title_text` | `''` |
| `key_title_text` | `''` |
| `shape` | `'circle'` |
| `font_path` | `None` |
| `hide_numbers` | `False` |
| `number_fill` | `'#e6e6e6'` |
| `circle_inner_ratio` | `0.9` |
| `circle_start_angle_deg` | `-90` |
| `circle_letter_radius_factor` | `0.6` |
| `square_gap_px` | `0` |
| `square_pad_px` | `20` |
| `mask_path` | `None` |
| `mask_invert` | `False` |
| `mask_threshold` | `None` |
| `descrambled_word` | `''` |
| `center_instruction_text` | `'(solve by descrambling the letters in the greyed boxes)'` |
| `center_space_width_factor` | `0.5` |
| `center_instruction_font_scale` | `2` |
| `final_strip_height_ratio` | `0.8` |
| `final_strip_padding_px` | `80` |
| `final_strip_instruction_font_scale` | `1.1` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |

### crossword

For a standard grid, provide a text file with a large set of entries of varied lengths through `wordlist_path`. Use one `WORD` or `WORD;SCORE` per line. `min_word_len` controls the minimum slot length, while `min_word_length` and `max_word_length` filter dictionary entries.

| Setting | Default |
| --- | --- |
| `output_type` | `'png'` |
| `output_basename` | `'crossword'` |
| `dpi` | `300` |
| `grid_size` | `15` |
| `seed` | `7` |
| `target_black_ratio` | `0.16` |
| `min_word_len` | `3` |
| `max_pattern_tries` | `400` |
| `max_fill_steps` | `250000` |
| `wordlist_path` | `None` |
| `min_word_length` | `3` |
| `max_word_length` | `15` |
| `allow_apostrophe` | `False` |
| `allow_hyphen` | `False` |
| `unique_words_only` | `True` |
| `score_enabled` | `True` |
| `score_high_bias` | `0.82` |
| `score_mix_low_prob` | `0.12` |
| `score_exponent` | `2.2` |
| `candidate_cap` | `250` |
| `cell_size` | `48` |
| `margin` | `24` |
| `border_width` | `5` |
| `line_width` | `2` |
| `font_path` | `None` |
| `number_font_size` | `14` |
| `letter_font_size` | `26` |
| `background_color` | `'#ffffff'` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |

### jumble

`min_circled_per_word` and `max_circled_per_word` bound the number of letters selected from each word for the final phrase.

| Setting | Default |
| --- | --- |
| `output_basename` | `'jumble'` |
| `output_type` | `'html'` |
| `dpi` | `300` |
| `background_color` | `'transparent'` |
| `font_path` | `None` |
| `seed` | `None` |
| `margin` | `60` |
| `row_gap` | `34` |
| `key_solution_gap` | `80` |
| `key_outer_margin` | `80` |
| `cell_size` | `52` |
| `border_width` | `2` |
| `stack_indent` | `None` |
| `scramble_pad_x` | `18` |
| `scramble_pad_y` | `14` |
| `solution_cell` | `None` |
| `solution_group_gap` | `40` |
| `scramble_font_size` | `44` |
| `answer_font_size` | `36` |
| `text_color` | `(0, 0, 0, 255)` |
| `line_color` | `(0, 0, 0, 255)` |
| `min_circled_per_word` | `1` |
| `max_circled_per_word` | `3` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |

### masyu

`min_loop_fraction` sets the minimum share of grid cells the loop should visit. `circle_density_on_loop`, `black_ratio`, and `min_total_circles` control the mix and number of clues.

| Setting | Default |
| --- | --- |
| `output_basename` | `'masyu'` |
| `dpi` | `300` |
| `rows` | `10` |
| `cols` | `10` |
| `cell_size` | `150` |
| `outer_margin` | `60` |
| `aa_scale` | `3` |
| `background_color` | `'#FFFFFF'` |
| `title_text` | `''` |
| `title_gap` | `40` |
| `title_font_scale` | `0.55` |
| `font_path` | `None` |
| `grid_color` | `(0, 0, 0)` |
| `grid_line_width` | `3` |
| `outer_border_width` | `10` |
| `circle_radius_ratio` | `0.28` |
| `circle_outline_width` | `6` |
| `black_circle_fill` | `(0, 0, 0)` |
| `white_circle_fill` | `(255, 255, 255)` |
| `solution_color` | `(140, 140, 140)` |
| `solution_width` | `12` |
| `random_seed` | `None` |
| `max_loop_attempts` | `50000` |
| `min_loop_fraction` | `0.75` |
| `circle_density_on_loop` | `0.22` |
| `black_ratio` | `0.4` |
| `min_total_circles` | `12` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |
| `output_type` | `'png'` |

| Alternative setting name | Setting |
| --- | --- |
| `seed` | `random_seed` |

### maze-letter

Set `prefill_letter_qty=0` to leave the phrase boxes blank. `letter_fill_ratio` and `letter_fit_chars` control how letters are fitted inside grid cells.

| Setting | Default |
| --- | --- |
| `output_type` | `'html'` |
| `output_basename` | `'path_phrase_puzzle'` |
| `dpi` | `300` |
| `grid_size` | `20` |
| `cell_size` | `48` |
| `cell_gap` | `0` |
| `title_text` | `''` |
| `key_title_text` | `''` |
| `font_path` | `None` |
| `letter_fill_ratio` | `0.5` |
| `letter_fit_chars` | `'MWQEZ'` |
| `background_color` | `'#FFFFFF'` |
| `grid_line_color` | `(0, 0, 0)` |
| `letter_color` | `(0, 0, 0)` |
| `solution_cell_fill` | `(235, 235, 235)` |
| `show_start_marker` | `True` |
| `show_end_marker` | `True` |
| `marker_color` | `(0, 0, 0)` |
| `marker_stroke` | `3` |
| `marker_inset_ratio` | `0.06` |
| `blocks_box_size` | `42` |
| `blocks_box_gap` | `10` |
| `blocks_word_gap` | `34` |
| `blocks_line_gap` | `40` |
| `prefill_letter_qty` | `8` |
| `outer_margin_x` | `80` |
| `top_margin` | `50` |
| `below_legend_margin` | `35` |
| `gap_between_key_grid_and_blocks` | `10` |
| `seed` | `None` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |

### maze-perfect

Choose `rect`, `circle`, `triangle`, `heart`, or `mask` for `shape`, and `dfs` or `prim` for `generator`. `maze_density` tunes the DFS maze and `prim_branching` tunes the Prim maze. For a custom mask, supply `mask_path`. The built-in heart preserves its aspect ratio automatically.

| Setting | Default |
| --- | --- |
| `width_px` | `2000` |
| `height_px` | `2000` |
| `dpi` | `300` |
| `output_basename` | `'maze'` |
| `output_type` | `'html'` |
| `background_color` | `'#ffffff'` |
| `cell_px` | `40` |
| `margin_px` | `60` |
| `maze_density` | `0.3` |
| `seed` | `None` |
| `generator` | `'dfs'` |
| `prim_branching` | `0.25` |
| `shape` | `'circle'` |
| `circle_radius_frac` | `0.95` |
| `triangle_inset_frac` | `0.08` |
| `wall_thickness` | `6` |
| `solution_thickness` | `10` |
| `wall_color` | `'black'` |
| `solution_color` | `'#777777'` |
| `show_start_end_markers` | `True` |
| `start_color` | `'#666666'` |
| `finish_color` | `'#666666'` |
| `marker_radius_scale` | `0.42` |
| `marker_outline_width` | `3` |
| `open_outer_walls` | `True` |
| `show_legend` | `True` |
| `legend_height_px` | `None` |
| `legend_font_size_px` | `36` |
| `mask_path` | `None` |
| `mask_threshold` | `140` |
| `mask_invert` | `False` |
| `mask_preserve_aspect` | `False` |
| `mask_samples` | `5` |
| `mask_coverage` | `0.55` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |

| Alternative setting name | Setting |
| --- | --- |
| `cell_size` | `cell_px` |

### regions

Set `require_unique_solution=True` to run the uniqueness check. `max_generation_attempts` limits the number of candidate puzzles, while `solver_time_limit_s` and `solver_node_limit` bound each solver attempt.

| Setting | Default |
| --- | --- |
| `output_type` | `'png'` |
| `output_basename` | `'region_numbers'` |
| `dpi` | `300` |
| `title_text` | `''` |
| `key_title_text` | `''` |
| `title_font_size` | `44` |
| `grid_w` | `10` |
| `grid_h` | `10` |
| `cell_size` | `70` |
| `margin` | `60` |
| `border_width` | `2` |
| `font_path` | `None` |
| `font_preference` | `['Calibri', 'calibri', 'Arial', 'arial']` |
| `numbers_bold` | `True` |
| `number_font_size` | `38` |
| `background_color` | `'#ffffff'` |
| `grid_line_color` | `'#111111'` |
| `number_color` | `'#111111'` |
| `key_border_color` | `'#111111'` |
| `key_region_alpha` | `70` |
| `region_size_min` | `2` |
| `region_size_max` | `8` |
| `grow_straightness` | `0.55` |
| `prefer_expand_into_open` | `0.75` |
| `numbers_jitter_px` | `0` |
| `key_show_region_borders` | `True` |
| `key_show_numbers` | `True` |
| `prefill_region_count` | `5` |
| `require_unique_solution` | `False` |
| `max_generation_attempts` | `500` |
| `solver_time_limit_s` | `8.0` |
| `solver_node_limit` | `350000` |
| `count_solutions_up_to` | `2` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |
| `seed` | `None` |

### single-word-search

Set `hidden_word_qty` to choose how many times the supplied word appears. `max_tries` and `repair_steps` bound the search for a grid with the requested count.

| Setting | Default |
| --- | --- |
| `output_basename` | `'single_word_grid'` |
| `dpi` | `300` |
| `grid_size_width` | `35` |
| `grid_size_height` | `45` |
| `cell_size` | `48` |
| `cell_gap` | `0` |
| `font_path` | `None` |
| `letter_fill_ratio` | `0.55` |
| `letter_fit_chars` | `'MWQEZ'` |
| `background_color` | `'#FFFFFF'` |
| `letter_color` | `(0, 0, 0)` |
| `solution_circle_color` | `(220, 0, 0)` |
| `solution_circle_width` | `4` |
| `solution_circle_inset_ratio` | `0.08` |
| `seed` | `None` |
| `max_tries` | `200000` |
| `repair_steps` | `20000` |
| `hidden_word_qty` | `1` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |
| `output_type` | `'png'` |

### stacked-puzzle

`include_scrambled_words` controls whether the scrambled rows appear, and `hide_scramble_on_key` controls whether those rows are hidden on the answer key. `scramble_final_word` changes the row order so the shaded letters can be unscrambled into the target phrase.

| Setting | Default |
| --- | --- |
| `output_type` | `'png'` |
| `output_basename` | `'stacked_puzzle'` |
| `dpi` | `300` |
| `title_text` | `''` |
| `key_title_text` | `''` |
| `cell_size` | `80` |
| `margin` | `40` |
| `border_width` | `2` |
| `font_path` | `None` |
| `font_size` | `52` |
| `title_font_scale` | `1.2` |
| `number_font_scale` | `0.45` |
| `background_color` | `'transparent'` |
| `shade_column_color` | `(200, 200, 200)` |
| `include_scrambled_words` | `True` |
| `scramble_gap` | `25` |
| `scramble_font_scale` | `0.6` |
| `scramble_brackets` | `True` |
| `hide_scramble_on_key` | `True` |
| `scramble_final_word` | `True` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |
| `seed` | `None` |

### word-find

`letter_set` sets the filler alphabet. An empty value uses A–Z. For PNG and PDF answer keys, choose `CAPSULE` or `LINE` for `answer_key_style`.

| Setting | Default |
| --- | --- |
| `grid_size_width` | `35` |
| `grid_size_height` | `25` |
| `cell_size` | `60` |
| `margin` | `40` |
| `title_text` | `''` |
| `key_title_text` | `''` |
| `seed` | `None` |
| `max_tries` | `12` |
| `font_size` | `34` |
| `include_borders` | `False` |
| `font_path` | `None` |
| `black_white_puzzle` | `True` |
| `solution_line_width` | `4` |
| `dpi` | `300` |
| `output_type` | `'html'` |
| `output_basename` | `'wordfind'` |
| `answer_key_style` | `'CAPSULE'` |
| `capsule_width` | `44` |
| `capsule_stroke` | `4` |
| `capsule_pad` | `12` |
| `capsule_end_extension_factor` | `0.5` |
| `capsule_clearance` | `6` |
| `capsule_center_offset_y` | `2` |
| `background_color` | `'#ffffff'` |
| `letter_set` | `''` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |

### word-ladder

`output_type="both"` writes the HTML puzzle and the PNG puzzle and key. `title` and `key_title` apply to PNG output, including the PNG files produced in `both` mode.

| Setting | Default |
| --- | --- |
| `output_basename` | `'word_ladder'` |
| `dpi` | `300` |
| `output_type` | `'html'` |
| `background_color` | `'transparent'` |
| `font_path` | `None` |
| `font_size` | `40` |
| `title` | `''` |
| `key_title` | `''` |
| `box_size` | `62` |
| `box_gap` | `6` |
| `gap_between_words` | `50` |
| `shade_changed_letter` | `True` |
| `changed_fill` | `(230, 230, 230)` |
| `show_arrows` | `True` |
| `arrow_len` | `28` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |

| Alternative setting name | Setting |
| --- | --- |
| `title_text` | `title` |
| `key_title_text` | `key_title` |

### word-spiral

`direction=1` draws counterclockwise and `direction=-1` draws clockwise. A negative `letter_radial_bias` moves letters toward the inner arc.

| Setting | Default |
| --- | --- |
| `output_type` | `'png'` |
| `output_basename` | `'spiral_string'` |
| `dpi` | `300` |
| `page_width_px` | `2100` |
| `page_height_px` | `2100` |
| `background_color` | `'#ffffff'` |
| `outer_mid_radius` | `930` |
| `inner_mid_radius` | `230` |
| `cell_thickness_px` | `210` |
| `loop_spacing_px` | `260` |
| `gap_px` | `5` |
| `start_angle_deg` | `-90` |
| `direction` | `1` |
| `cell_fill` | `(255, 255, 255)` |
| `cell_outline` | `(0, 0, 0)` |
| `cell_outline_width` | `7` |
| `font_path` | `'Arial'` |
| `letter_font_max_size` | `320` |
| `letter_radial_bias` | `-0.12` |
| `letter_fill_w` | `0.74` |
| `letter_fill_h` | `0.78` |
| `number_font_size` | `48` |
| `number_inward_px` | `32` |
| `number_safe_pad_px` | `6` |
| `text_color` | `(0, 0, 0)` |
| `output_dir` | `None` |
| `save_to_desktop` | `False` |

## License

PuzzleWorks is released under the MIT License. See the included `LICENSE` file.
