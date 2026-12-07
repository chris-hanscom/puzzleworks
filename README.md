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

## Puzzle examples

Select an image to view it full size or choose a puzzle name to see its settings.

<table>
  <tr>
    <td align="center">
      <a href="screenshots/maze.webp"><img src="screenshots/maze.webp" width="216" alt="Solved maze in the shape of the contiguous United States"></a><br>
      <a href="#maze">Maze</a>
    </td>
    <td align="center">
      <a href="screenshots/word-find.webp"><img src="screenshots/word-find.webp" width="180" alt="Word search answer key with words circled horizontally, vertically, and diagonally"></a><br>
      <a href="#word-find">Word Find</a>
    </td>
    <td align="center">
      <a href="screenshots/masyu.webp"><img src="screenshots/masyu.webp" width="180" alt="Masyu answer key showing a closed loop through black and white circles"></a><br>
      <a href="#masyu">Masyu</a>
    </td>
  </tr>
  <tr>
    <td align="center">
      <a href="screenshots/center-stage.webp"><img src="screenshots/center-stage.webp" width="216" alt="Center Stage word puzzle with a shaded three-by-three center"></a><br>
      <a href="#center-stage">Center Stage</a>
    </td>
    <td align="center">
      <a href="screenshots/region-numbers.webp"><img src="screenshots/region-numbers.webp" width="180" alt="Numbered logic grid with several regions shaded"></a><br>
      <a href="#regions">Regions</a>
    </td>
    <td align="center">
      <a href="screenshots/word-spiral.webp"><img src="screenshots/word-spiral.webp" width="180" alt="Numbered blank word spiral"></a><br>
      <a href="#word-spiral">Word Spiral</a>
    </td>
  </tr>
  <tr>
    <td align="center">
      <a href="screenshots/cipher.webp"><img src="screenshots/cipher.webp" width="216" alt="HTML cryptogram with encoded letters, answer boxes, and solution controls"></a><br>
      <a href="#cipher">Cipher</a>
    </td>
    <td align="center">
      <a href="screenshots/path-phrase.webp"><img src="screenshots/path-phrase.webp" width="216" alt="HTML letter maze with marked endpoints and phrase boxes beneath the grid"></a><br>
      <a href="#maze-letter">Maze Letter (Path Phrase)</a>
    </td>
    <td align="center">
      <a href="screenshots/ladder.webp"><img src="screenshots/ladder.webp" width="94" alt="HTML word ladder from CREAM to BLEND with empty intermediate rows"></a><br>
      <a href="#word-ladder">Word Ladder</a>
    </td>
  </tr>
</table>

## Create a puzzle

```python
from puzzleworks import generate

generate(
    "maze",
    shape="heart",
    output_type="png",
    output_dir="my_puzzles",
    output_basename="heart_maze",
    seed=42,
)
```

This writes `heart_maze.png` and `heart_maze_solved.png` to `my_puzzles/`. For a standalone interactive version, choose `output_type="html"` and open the resulting file in a browser.

## Use your own mask

Maze and Shaped Criss-Cross accept a black silhouette on a white background. Pass `shape="mask"` and `mask_path="your_shape.png"`. They each expose `mask_threshold` and `mask_invert` for other mask images. Maze also supports `mask_preserve_aspect=True` for custom masks. The built-in heart preserves its proportions by default. The included mask file is under `src/puzzleworks/masks/heart.png`.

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

| Setting | Accepted values | Default | What it controls |
| --- | --- | --- | --- |
| `output_type` | [Choices by puzzle](#generators) | Varies by puzzle | Output format |
| `output_basename` | Filename stem without extension | Varies by puzzle | Base name used for generated files |
| `output_dir` | Path string, `Path`, or `None` | `None` | Files go to `./puzzles/` unless you choose a directory or enable `save_to_desktop`. |
| `save_to_desktop` | `True` or `False` | `False` | Saves to your Desktop when `output_dir` is `None`. |
| `dpi` | Positive integer | `300` | Print resolution in dots per inch |

Check each generator's table for its seed setting and other options. Compound Path accepts the shared settings as top-level overrides and also exposes nested settings groups.

## Generators

Pass the listed inputs to `generate()` in order after the puzzle name. Select a puzzle name to jump to its settings. Call `puzzles()` to get the names and formats in Python.

| Puzzle name | Inputs | Supported formats | Default format |
| --- | --- | --- | --- |
| [`center-stage`](#center-stage) | Three five-letter across words, three five-letter down words, nine-letter center answer | PNG | `png` |
| [`cipher`](#cipher) | Phrase | HTML, PNG, PDF | `html` |
| [`compound-path`](#compound-path) | List of comma-separated paths. Add `*` after a word to hide it in the puzzle. | PNG | `png` |
| [`criss-cross`](#criss-cross) | List of `(word, clue)` pairs | PNG, PDF, HTML | `png` |
| [`criss-cross-shape`](#criss-cross-shape) | List of `(word, clue)` pairs forming a closed chain | PNG, PDF | `png` |
| [`crossword`](#crossword) | Word list configured through `wordlist_path` | PNG, PDF | `png` |
| [`jumble`](#jumble) | Comma-separated words, solution phrase | HTML, PNG | `html` |
| [`masyu`](#masyu) | None | PNG | `png` |
| [`maze`](#maze) | None | HTML, PNG | `html` |
| [`maze-letter`](#maze-letter) | Phrase | HTML, PNG, PDF | `html` |
| [`regions`](#regions) | None | PNG, PDF | `png` |
| [`single-word-search`](#single-word-search) | Word to find | PNG | `png` |
| [`stacked-puzzle`](#stacked-puzzle) | Comma-separated words, target phrase | PNG, PDF | `png` |
| [`word-find`](#word-find) | Comma-separated words | HTML, PNG, PDF | `html` |
| [`word-ladder`](#word-ladder) | A list or comma-separated sequence of words differing by one letter at each step | HTML, PNG, or both | `html` |
| [`word-spiral`](#word-spiral) | Inward `(word, clue)` pairs, outward `(word, clue)` pairs. Their concatenated answers must read in opposite directions. | PNG, PDF | `png` |

## Settings reference

Each table shows the values a setting accepts and the default returned by `defaults(name)`. Colors use 0–255 for each RGB or RGBA channel. Numeric sizes are in pixels where marked. Output format names are case-insensitive.

### center-stage

A compact word puzzle with three five-letter answers across and three down. The puzzle shows their outer letters and leaves the shaded 3×3 center blank. The supplied nine-letter word appears above the grid and gives solvers the letters to place in the center.

Typography scales with the grid cell size. `title_cell_scale` controls cell size in the title row, while `title_font_scale` controls the letters in that row.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_basename` | Filename stem without extension | `'center_stage'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `cell_size` | Integer (px) | `120` |
| `outer_margin` | Integer (px) | `100` |
| `title_gap` | Integer (px) | `100` |
| `title_cell_scale` | Number | `0.75` |
| `title_font_scale` | Number | `0.48` |
| `title_cells_bold` | `True` or `False` | `True` |
| `title_cell_gap` | Integer (px) | `8` |
| `letter_font_scale` | Number | `0.55` |
| `outer_letters_bold` | `True` or `False` | `False` |
| `center_letters_bold` | `True` or `False` | `True` |
| `grid_line_width` | Integer (px) | `4` |
| `cell_corner_radius_ratio` | Number | `0.12` |
| `background_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `'#FFFFFF'` |
| `grid_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `(0, 0, 0)` |
| `letter_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `(0, 0, 0)` |
| `title_color` | RGB tuple | `(85, 10, 15)` |
| `shade_fill_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `(210, 220, 230)` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |
| `output_type` | `'png'` | `'png'` |

### cipher

Turn a phrase into a cryptogram that solvers decode letter by letter. Pick a random substitution, a Caesar shift, or Atbash, or let the generator choose. Reveal a few coded letters to make the puzzle easier.

`prefill_letter_qty` counts distinct coded letters. Revealing one letter can fill several boxes. The `show_hints` setting controls the footer on PNG and PDF answer keys.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_type` | `'html'`, `'png'` or `'pdf'` | `'html'` |
| `output_basename` | Filename stem without extension | `'cipher_puzzle'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `title_text` | Text string | `''` |
| `key_title_text` | Text string | `''` |
| `cipher_type` | `'substitution'`, `'caesar'`, `'atbash'`, or `'random'` | `'substitution'` |
| `caesar_shift` | Integer shift (wraps every 26 letters) or `None` to choose randomly | `None` |
| `seed` | Integer or `None` for a fresh random run | `None` |
| `prefill_letter_qty` | Integer | `0` |
| `box_size` | Integer (px) | `60` |
| `box_gap` | Integer (px) | `10` |
| `space_width` | Integer (px) | `40` |
| `punct_width` | Integer (px) | `18` |
| `cipher_to_box_gap` | Integer (px) | `10` |
| `line_gap` | Integer (px) | `42` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `title_font_size` | Integer (px) | `92` |
| `cipher_font_size` | Integer (px) | `44` |
| `answer_font_size` | Integer (px) | `44` |
| `hint_font_size` | Integer (px) | `32` |
| `background_color` | `#RRGGBB` or RGB tuple (RGB list also accepted), or `'transparent'` for PNG | `'#ffffff'` |
| `text_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `(0, 0, 0)` |
| `box_outline` | `#RRGGBB` or RGB tuple | `(0, 0, 0)` |
| `box_outline_width` | Integer (px) | `2` |
| `show_hints` | `True` or `False` | `True` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |

### compound-path

Arrange words in a grid and use arrows to show paths between them. A path such as `snow, ball, park` connects adjacent words to form compounds such as “snowball” and “ballpark.” Words in the middle of a path and words marked with `*` are hidden on the puzzle.

Dotted names in the table show the nesting inside `settings`. For example, pass `settings={"grid": {"rows": 5}}` to change the row count while keeping the other grid defaults. Top-level aliases are listed below the table.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output.basename` | Filename stem without extension | `'compound_grid'` |
| `output.dpi` | Positive integer (dots per inch) | `300` |
| `output.output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `output.save_to_desktop` | `True` or `False` | `False` |
| `grid.rows` | Integer | `4` |
| `grid.cols` | Integer | `4` |
| `grid.cell_size` | Integer (px) | `300` |
| `grid.cell_gap` | Integer (px) | `58` |
| `grid.gap_multiplier` | Number | `1.45` |
| `grid.outer_margin` | Integer (px) | `120` |
| `grid.cell_w_scale` | Number | `1.55` |
| `grid.cell_h_scale` | Number | `0.85` |
| `cells.corner_radius_ratio` | Number | `0.18` |
| `cells.border_width` | Integer (px) | `12` |
| `cells.given_fill` | `#RRGGBB` | `'#1F3F6B'` |
| `cells.normal_fill` | `#RRGGBB` | `'#bcbcbc'` |
| `colors.background` | `#RRGGBB` | `'#ececec'` |
| `colors.gold_border` | `#RRGGBB` | `'#C9A227'` |
| `colors.arrow` | `#RRGGBB` | `'#1f2937'` |
| `colors.text_normal` | `#RRGGBB` | `'#0F172A'` |
| `colors.text_given` | `#RRGGBB` | `'#FFFFFF'` |
| `text.font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `text.font_scale` | Number | `0.26` |
| `text.bold` | `True` or `False` | `True` |
| `text.padding_ratio` | Number | `0.1` |
| `arrows.line_width` | Integer (px) | `12` |
| `arrows.tail_extra` | Integer (px) | `3` |
| `arrows.head_length` | Integer (px) | `72` |
| `arrows.head_half` | Integer (px) | `36` |
| `arrows.end_overlap` | Integer (px) | `18` |
| `arrows.start_offset` | Integer (px) | `0` |
| `output_type` | `'png'` | `'png'` |

| Alternative setting name | Setting | Accepted values | Default |
| --- | --- | --- | --- |
| `output_dir` | `output.output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `output_basename` | `output.basename` | Filename stem without extension | `'compound_grid'` |
| `save_to_desktop` | `output.save_to_desktop` | `True` or `False` | `False` |
| `dpi` | `output.dpi` | Positive integer (dots per inch) | `300` |
| `font_path` | `text.font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `background_color` | `colors.background` | `#RRGGBB` | `'#ececec'` |
| `cell_size` | `grid.cell_size` | Integer (px) | `300` |

### criss-cross

Build a crossword-style puzzle from your own answers and clues. The generator fits answers together at shared letters and writes across and down clues. An optional hidden answer marks letters in the completed grid for a final word or phrase.

`portrait_ratio` and `landscape_ratio` are target height-to-width ratios. Use `clues_filename` to choose where to write the clues.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_type` | `'png'`, `'pdf'` or `'html'` | `'png'` |
| `output_basename` | Filename stem without extension | `'crisscross'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `title_text` | Text string | `''` |
| `key_title_text` | Text string | `''` |
| `cell_size` | Integer (px) | `60` |
| `margin` | Integer (px) | `50` |
| `border_width` | Integer (px) | `2` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `letter_font_size` | Integer (px) | `34` |
| `title_font_scale` | Number | `1.2` |
| `number_font_size` | Integer (px) | `14` |
| `background_color` | `#RRGGBB`, RGB or RGBA tuple, or `'transparent'` | `'#ffffff'` |
| `max_attempts` | Integer | `400` |
| `placement_tries_per_word` | Integer | `10000` |
| `trim_empty_border` | `True` or `False` | `True` |
| `clues_filename` | Filename, Path string or `Path`, or `None` for the generated name | `None` |
| `layout_bias` | `'portrait'`, `'landscape'`, `'square'`, or `'none'` | `'square'` |
| `portrait_ratio` | Number | `1.35` |
| `landscape_ratio` | Number | `0.75` |
| `bias_strength` | Number | `3.0` |
| `hide_numbers` | `True` or `False` | `False` |
| `hidden_word` | Text string | `''` |
| `final_word_box_size` | Positive integer (px) or `None` to use the cell size | `None` |
| `final_word_box_gap` | Integer (px) | `6` |
| `final_word_space_width` | Number | `0.55` |
| `final_word_border_width` | Positive integer (px) or `None` to use the grid border width | `None` |
| `final_word_padding_top` | Integer (px) | `90` |
| `final_word_padding_bottom` | Integer (px) | `30` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |
| `seed` | Integer or `None` for a fresh random run | `None` |

### criss-cross-shape

Fit a closed chain of clue answers around a circle, square, heart, or custom silhouette. Each answer ends with the first letter of the next answer, including the last-to-first link. An optional final strip uses letters from the shaded boxes.

Supply `mask_path` for a custom image. Set `descrambled_word` to add the final answer strip.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_type` | `'png'` or `'pdf'` | `'png'` |
| `output_basename` | Filename stem without extension | `'cross_shape'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `canvas_size_px` | Integer (px) | `2000` |
| `margin_px` | Integer (px) | `90` |
| `background_color` | `#RRGGBB` | `'#ffffff'` |
| `title_text` | Text string | `''` |
| `key_title_text` | Text string | `''` |
| `shape` | `'circle'`, `'square'`, `'heart'`, or `'mask'` | `'circle'` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `hide_numbers` | `True` or `False` | `False` |
| `number_fill` | `#RRGGBB` | `'#e6e6e6'` |
| `circle_inner_ratio` | Number from 0.25 to 0.95 | `0.9` |
| `circle_start_angle_deg` | Angle in degrees | `-90` |
| `circle_letter_radius_factor` | Number | `0.6` |
| `square_gap_px` | Integer (px) | `0` |
| `square_pad_px` | Integer (px) | `20` |
| `mask_path` | Image path string or `Path`, or `None` without a custom mask | `None` |
| `mask_invert` | `True` or `False` | `False` |
| `mask_threshold` | Integer from 0 to 255, or `None` to choose automatically | `None` |
| `descrambled_word` | Text string | `''` |
| `center_instruction_text` | Text string | `'(solve by descrambling the letters in the greyed boxes)'` |
| `center_space_width_factor` | Number | `0.5` |
| `center_instruction_font_scale` | Integer | `2` |
| `final_strip_height_ratio` | Number | `0.8` |
| `final_strip_padding_px` | Integer (px) | `80` |
| `final_strip_instruction_font_scale` | Number | `1.1` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |

### crossword

Generate a numbered, rotationally symmetric crossword grid from a word list. A scored list can favor familiar entries during filling. The outputs are a blank grid and a filled answer key.

For a standard grid, provide a text file with a large set of entries of varied lengths through `wordlist_path`. Use one `WORD` or `WORD;SCORE` per line. `min_word_len` controls the minimum slot length, while `min_word_length` and `max_word_length` filter dictionary entries.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_type` | `'png'` or `'pdf'` | `'png'` |
| `output_basename` | Filename stem without extension | `'crossword'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `grid_size` | Integer | `15` |
| `seed` | Integer or `None` for a fresh random run | `7` |
| `target_black_ratio` | Number from 0 to 1 | `0.16` |
| `min_word_len` | Integer | `3` |
| `max_pattern_tries` | Integer | `400` |
| `max_fill_steps` | Integer | `250000` |
| `wordlist_path` | Text file path string or `Path`, or `None` to try a system word list | `None` |
| `min_word_length` | Integer | `3` |
| `max_word_length` | Integer | `15` |
| `allow_apostrophe` | `True` or `False` | `False` |
| `allow_hyphen` | `True` or `False` | `False` |
| `unique_words_only` | `True` or `False` | `True` |
| `score_enabled` | `True` or `False` | `True` |
| `score_high_bias` | Number from 0 to 1 | `0.82` |
| `score_mix_low_prob` | Number from 0 to 1 | `0.12` |
| `score_exponent` | Number | `2.2` |
| `candidate_cap` | Integer | `250` |
| `cell_size` | Integer (px) | `48` |
| `margin` | Integer (px) | `24` |
| `border_width` | Integer (px) | `5` |
| `line_width` | Integer (px) | `2` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `number_font_size` | Integer (px) | `14` |
| `letter_font_size` | Integer (px) | `26` |
| `background_color` | `#RRGGBB`, Pillow color name, or RGB tuple, or `'transparent'` for PNG | `'#ffffff'` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |

### jumble

Scramble a set of words for solvers to put back in order. Circled positions in the solved words supply the letters for a final phrase. Choose a phrase whose letters can be drawn from the supplied words.

`min_circled_per_word` and `max_circled_per_word` bound the number of letters selected from each word for the final phrase.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_basename` | Filename stem without extension | `'jumble'` |
| `output_type` | `'html'` or `'png'` | `'html'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `background_color` | `#RRGGBB`, RGB or RGBA tuple, or `'transparent'` or `'white'` | `'transparent'` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `seed` | Integer or `None` for a fresh random run | `None` |
| `margin` | Integer (px) | `60` |
| `row_gap` | Integer (px) | `34` |
| `key_solution_gap` | Integer (px) | `80` |
| `key_outer_margin` | Integer (px) | `80` |
| `cell_size` | Integer (px) | `52` |
| `border_width` | Integer (px) | `2` |
| `stack_indent` | Nonnegative integer (px) or `None` to use the cell size | `None` |
| `scramble_pad_x` | Integer (px) | `18` |
| `scramble_pad_y` | Integer (px) | `14` |
| `solution_cell` | Positive integer (px) or `None` to use the cell size | `None` |
| `solution_group_gap` | Integer (px) | `40` |
| `scramble_font_size` | Integer (px) | `44` |
| `answer_font_size` | Integer (px) | `36` |
| `text_color` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple | `(0, 0, 0, 255)` |
| `line_color` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple | `(0, 0, 0, 255)` |
| `min_circled_per_word` | Integer | `1` |
| `max_circled_per_word` | Integer | `3` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |

### masyu

Create a pearl puzzle where solvers draw one closed loop through every black and white circle. The loop turns at a black circle and goes straight through a white circle, with additional turn and straight rules in the neighboring cells. PuzzleWorks also renders the answer loop.

`min_loop_fraction` sets the minimum share of grid cells the loop should visit. `circle_density_on_loop`, `black_ratio`, and `min_total_circles` control the mix and number of clues.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_basename` | Filename stem without extension | `'masyu'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `rows` | Integer | `10` |
| `cols` | Integer | `10` |
| `cell_size` | Integer (px) | `150` |
| `outer_margin` | Integer (px) | `60` |
| `aa_scale` | Integer | `3` |
| `background_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `'#FFFFFF'` |
| `title_text` | Text string | `''` |
| `title_gap` | Integer (px) | `40` |
| `title_font_scale` | Number | `0.55` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `grid_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `(0, 0, 0)` |
| `grid_line_width` | Integer (px) | `3` |
| `outer_border_width` | Integer (px) | `10` |
| `circle_radius_ratio` | Number | `0.28` |
| `circle_outline_width` | Integer (px) | `6` |
| `black_circle_fill` | `#RRGGBB`, Pillow color name, or RGB tuple | `(0, 0, 0)` |
| `white_circle_fill` | `#RRGGBB`, Pillow color name, or RGB tuple | `(255, 255, 255)` |
| `solution_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `(140, 140, 140)` |
| `solution_width` | Integer (px) | `12` |
| `random_seed` | Integer or `None` for a fresh random run | `None` |
| `max_loop_attempts` | Integer | `50000` |
| `min_loop_fraction` | Number from 0 to 1 | `0.75` |
| `circle_density_on_loop` | Number from 0 to 1 | `0.22` |
| `black_ratio` | Number from 0 to 1 | `0.4` |
| `min_total_circles` | Integer | `12` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |
| `output_type` | `'png'` | `'png'` |

| Alternative setting name | Setting | Accepted values | Default |
| --- | --- | --- | --- |
| `seed` | `random_seed` | Integer or `None` for a fresh random run | `None` |

### maze

Create a maze with a single route from start to finish. Use a rectangle, circle, triangle, built-in heart, or your own silhouette, and choose depth-first search or Prim’s algorithm. PNG output includes a separate solved image, and HTML opens as a playable maze in a browser.

`maze_density` adjusts the tendency to turn. `prim_branching` controls branching when using Prim’s algorithm. Supply `mask_path` for a custom image. The built-in heart preserves its proportions.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `width_px` | Integer (px) | `2000` |
| `height_px` | Integer (px) | `2000` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `output_basename` | Filename stem without extension | `'maze'` |
| `output_type` | `'html'` or `'png'` | `'html'` |
| `background_color` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple, `'transparent'`, `'none'`, `'clear'`, or `None` | `'#ffffff'` |
| `cell_px` | Positive integer (px) or `None` to size automatically | `40` |
| `margin_px` | Integer (px) | `60` |
| `maze_density` | Number from 0 to 1 | `0.3` |
| `seed` | Integer or `None` for a fresh random run | `None` |
| `generator` | `'dfs'` or `'prim'` | `'dfs'` |
| `prim_branching` | Number from 0 to 1 | `0.25` |
| `shape` | `'rect'`, `'circle'`, `'triangle'`, `'heart'`, or `'mask'` | `'circle'` |
| `circle_radius_frac` | Number | `0.95` |
| `triangle_inset_frac` | Fraction from 0 up to 0.5, excluding 0.5 | `0.08` |
| `wall_thickness` | Integer (px) | `6` |
| `solution_thickness` | Integer (px) | `10` |
| `wall_color` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple, `'transparent'`, `'none'`, `'clear'`, or `None` | `'black'` |
| `solution_color` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple, `'transparent'`, `'none'`, `'clear'`, or `None` | `'#777777'` |
| `show_start_end_markers` | `True` or `False` | `True` |
| `start_color` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple, `'transparent'`, `'none'`, `'clear'`, or `None` | `'#666666'` |
| `finish_color` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple, `'transparent'`, `'none'`, `'clear'`, or `None` | `'#666666'` |
| `marker_radius_scale` | Number | `0.42` |
| `marker_outline_width` | Integer (px) | `3` |
| `open_outer_walls` | `True` or `False` | `True` |
| `show_legend` | `True` or `False` | `True` |
| `legend_height_px` | Nonnegative integer (px) or `None` to size automatically | `None` |
| `legend_font_size_px` | Integer (px) | `36` |
| `mask_path` | Image path string or `Path`, or `None` without a custom mask | `None` |
| `mask_threshold` | Integer from 0 to 255 | `140` |
| `mask_invert` | `True` or `False` | `False` |
| `mask_preserve_aspect` | `True` or `False` | `False` |
| `mask_samples` | Positive integer for samples per axis | `5` |
| `mask_coverage` | Number from 0 to 1 | `0.55` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |

Existing scripts can continue to use `maze-perfect` as an alias for `maze`.

| Alternative setting name | Setting | Accepted values | Default |
| --- | --- | --- | --- |
| `cell_size` | `cell_px` | Positive integer (px) or `None` to size automatically | `40` |

### maze-letter

Hide a phrase along a path through a grid of letters. Solvers follow the route from start to finish and copy the letters into phrase boxes. Print output includes a phrase worksheet, and the HTML version is playable in a browser.

Set `prefill_letter_qty=0` to leave the phrase boxes blank. `letter_fill_ratio` and `letter_fit_chars` control how letters are fitted inside grid cells.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_type` | `'html'`, `'png'` or `'pdf'` | `'html'` |
| `output_basename` | Filename stem without extension | `'path_phrase_puzzle'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `grid_size` | Integer | `20` |
| `cell_size` | Integer (px) | `48` |
| `cell_gap` | Integer (px) | `0` |
| `title_text` | Text string | `''` |
| `key_title_text` | Text string | `''` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `letter_fill_ratio` | Number from 0 to 1 | `0.5` |
| `letter_fit_chars` | Nonempty text used to measure letter sizes | `'MWQEZ'` |
| `background_color` | `#RGB`, `#RRGGBB`, RGB tuple or list | `'#FFFFFF'` |
| `grid_line_color` | `#RGB`, `#RRGGBB`, RGB tuple or list | `(0, 0, 0)` |
| `letter_color` | `#RGB`, `#RRGGBB`, RGB tuple or list | `(0, 0, 0)` |
| `solution_cell_fill` | `#RGB`, `#RRGGBB`, RGB tuple or list | `(235, 235, 235)` |
| `show_start_marker` | `True` or `False` | `True` |
| `show_end_marker` | `True` or `False` | `True` |
| `marker_color` | `#RGB`, `#RRGGBB`, RGB tuple or list | `(0, 0, 0)` |
| `marker_stroke` | Integer (px) | `3` |
| `marker_inset_ratio` | Number | `0.06` |
| `blocks_box_size` | Integer (px) | `42` |
| `blocks_box_gap` | Integer (px) | `10` |
| `blocks_word_gap` | Integer (px) | `34` |
| `blocks_line_gap` | Integer (px) | `40` |
| `prefill_letter_qty` | Integer | `8` |
| `outer_margin_x` | Integer (px) | `80` |
| `top_margin` | Integer (px) | `50` |
| `below_legend_margin` | Integer | `35` |
| `gap_between_key_grid_and_blocks` | Integer (px) | `10` |
| `seed` | Integer or `None` for a fresh random run | `None` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |

### regions

Divide a numbered grid into connected regions. Each region contains cells with the same number, and its cell count matches that number. Reveal some completed regions as hints or enable the uniqueness check.

Set `require_unique_solution=True` to run the uniqueness check. `max_generation_attempts` limits the number of candidate puzzles, while `solver_time_limit_s` and `solver_node_limit` bound each solver attempt.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_type` | `'png'` or `'pdf'` | `'png'` |
| `output_basename` | Filename stem without extension | `'region_numbers'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `title_text` | Text string | `''` |
| `key_title_text` | Text string | `''` |
| `title_font_size` | Integer (px) | `44` |
| `grid_w` | Integer | `10` |
| `grid_h` | Integer | `10` |
| `cell_size` | Integer (px) | `70` |
| `margin` | Integer (px) | `60` |
| `border_width` | Integer (px) | `2` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `font_preference` | List of font names in order of preference | `['Calibri', 'calibri', 'Arial', 'arial']` |
| `numbers_bold` | `True` or `False` | `True` |
| `number_font_size` | Integer (px) | `38` |
| `background_color` | `#RRGGBB`, RGB or RGBA tuple, or `'transparent'` | `'#ffffff'` |
| `grid_line_color` | `#RRGGBB` or RGB or RGBA tuple | `'#111111'` |
| `number_color` | `#RRGGBB` or RGB or RGBA tuple | `'#111111'` |
| `key_border_color` | `#RRGGBB` or RGB or RGBA tuple | `'#111111'` |
| `key_region_alpha` | Integer from 0 (transparent) to 255 (opaque) | `70` |
| `region_size_min` | Integer | `2` |
| `region_size_max` | Integer | `8` |
| `grow_straightness` | Number from 0 to 1 | `0.55` |
| `prefer_expand_into_open` | Number from 0 to 1 | `0.75` |
| `numbers_jitter_px` | Integer (px) | `0` |
| `key_show_region_borders` | `True` or `False` | `True` |
| `key_show_numbers` | `True` or `False` | `True` |
| `prefill_region_count` | Integer | `5` |
| `require_unique_solution` | `True` or `False` | `False` |
| `max_generation_attempts` | Integer | `500` |
| `solver_time_limit_s` | Number | `8.0` |
| `solver_node_limit` | Integer | `350000` |
| `count_solutions_up_to` | Integer | `2` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |
| `seed` | Integer or `None` for a fresh random run | `None` |

### single-word-search

Hide one target word in a grid built from that word’s own letters. You set how many times the word should appear, and the answer key marks the occurrences.

Set `hidden_word_qty` to choose how many times the supplied word appears. `max_tries` and `repair_steps` bound the search for a grid with the requested count.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_basename` | Filename stem without extension | `'single_word_grid'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `grid_size_width` | Integer | `35` |
| `grid_size_height` | Integer | `45` |
| `cell_size` | Integer (px) | `48` |
| `cell_gap` | Integer (px) | `0` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `letter_fill_ratio` | Number from 0 to 1 | `0.55` |
| `letter_fit_chars` | Nonempty text used to measure letter sizes | `'MWQEZ'` |
| `background_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `'#FFFFFF'` |
| `letter_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `(0, 0, 0)` |
| `solution_circle_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `(220, 0, 0)` |
| `solution_circle_width` | Integer (px) | `4` |
| `solution_circle_inset_ratio` | Number | `0.08` |
| `seed` | Integer or `None` for a fresh random run | `None` |
| `max_tries` | Integer | `200000` |
| `repair_steps` | Integer | `20000` |
| `hidden_word_qty` | Integer | `1` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |
| `output_type` | `'png'` | `'png'` |

### stacked-puzzle

Arrange words in rows so one letter from each row lines up in a shaded column. Those letters reveal the supplied phrase directly or after unscrambling. The puzzle can show a scrambled word beside each row as a clue.

`include_scrambled_words` controls whether the scrambled rows appear, and `hide_scramble_on_key` controls whether those rows are hidden on the answer key. `scramble_final_word` changes the row order so the shaded letters can be unscrambled into the target phrase.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_type` | `'png'` or `'pdf'` | `'png'` |
| `output_basename` | Filename stem without extension | `'stacked_puzzle'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `title_text` | Text string | `''` |
| `key_title_text` | Text string | `''` |
| `cell_size` | Integer (px) | `80` |
| `margin` | Integer (px) | `40` |
| `border_width` | Integer (px) | `2` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `font_size` | Integer | `52` |
| `title_font_scale` | Number | `1.2` |
| `number_font_scale` | Number | `0.45` |
| `background_color` | `#RRGGBB`, RGB or RGBA tuple, or `'transparent'` | `'transparent'` |
| `shade_column_color` | `#RRGGBB`, Pillow color name, or RGB tuple | `(200, 200, 200)` |
| `include_scrambled_words` | `True` or `False` | `True` |
| `scramble_gap` | Integer (px) | `25` |
| `scramble_font_scale` | Number | `0.6` |
| `scramble_brackets` | `True` or `False` | `True` |
| `hide_scramble_on_key` | `True` or `False` | `True` |
| `scramble_final_word` | `True` or `False` | `True` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |
| `seed` | Integer or `None` for a fresh random run | `None` |

### word-find

Hide several words in a letter grid and fill the unused cells with a chosen alphabet. The print key can mark each answer with a line or capsule, and the HTML version lets solvers select words in the browser.

`letter_set` controls the filler letters. `answer_key_style` applies to the PNG and PDF key.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `grid_size_width` | Integer | `35` |
| `grid_size_height` | Integer | `25` |
| `cell_size` | Integer (px) | `60` |
| `margin` | Integer (px) | `40` |
| `title_text` | Text string | `''` |
| `key_title_text` | Text string | `''` |
| `seed` | Integer or `None` for a fresh random run | `None` |
| `max_tries` | Integer | `12` |
| `font_size` | Integer | `34` |
| `include_borders` | `True` or `False` | `False` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `black_white_puzzle` | `True` or `False` | `True` |
| `solution_line_width` | Integer (px) | `4` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `output_type` | `'html'`, `'png'` or `'pdf'` | `'html'` |
| `output_basename` | Filename stem without extension | `'wordfind'` |
| `answer_key_style` | `'CAPSULE'` or `'LINE'` | `'CAPSULE'` |
| `capsule_width` | Integer (px) | `44` |
| `capsule_stroke` | Integer (px) | `4` |
| `capsule_pad` | Integer (px) | `12` |
| `capsule_end_extension_factor` | Number | `0.5` |
| `capsule_clearance` | Integer (px) | `6` |
| `capsule_center_offset_y` | Signed number (px) | `2` |
| `background_color` | `#RRGGBB`, RGB or RGBA tuple, or `'transparent'` | `'#ffffff'` |
| `letter_set` | String of filler letters, or `''` for A–Z | `''` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |

### word-ladder

Build a ladder puzzle from a supplied chain of equal-length words that change by one letter per step. The first and last words are shown, and solvers fill in the words between them. The PNG key can shade the changed letters.

`output_type="both"` writes the HTML puzzle and the PNG puzzle and key. `title` and `key_title` apply to PNG output, including the PNG files produced in `both` mode.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_basename` | Filename stem without extension | `'word_ladder'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `output_type` | `'html'`, `'png'` or `'both'` | `'html'` |
| `background_color` | `#RRGGBB`, RGB or RGBA tuple, or `'transparent'` or `'white'` | `'transparent'` |
| `font_path` | Font file path or font name, or `None` for the fallback | `None` |
| `font_size` | Integer | `40` |
| `title` | Text string | `''` |
| `key_title` | Text string | `''` |
| `box_size` | Integer (px) | `62` |
| `box_gap` | Integer (px) | `6` |
| `gap_between_words` | Integer (px) | `50` |
| `shade_changed_letter` | `True` or `False` | `True` |
| `changed_fill` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple | `(230, 230, 230)` |
| `show_arrows` | `True` or `False` | `True` |
| `arrow_len` | Integer (px) | `28` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |

| Alternative setting name | Setting | Accepted values | Default |
| --- | --- | --- | --- |
| `title_text` | `title` | Text string | `''` |
| `key_title_text` | `key_title` | Text string | `''` |

### word-spiral

Place two sets of clue answers in a spiral, one read inward and the other read outward. The two concatenated answer strings must be exact reverses. The generator writes a blank spiral, a solved spiral, and a clue file.

A negative `letter_radial_bias` moves letters toward the inner arc.

| Setting | Accepted values | Default |
| --- | --- | --- |
| `output_type` | `'png'` or `'pdf'` | `'png'` |
| `output_basename` | Filename stem without extension | `'spiral_string'` |
| `dpi` | Positive integer (dots per inch) | `300` |
| `page_width_px` | Integer (px) | `2100` |
| `page_height_px` | Integer (px) | `2100` |
| `background_color` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple | `'#ffffff'` |
| `outer_mid_radius` | Integer (px) | `930` |
| `inner_mid_radius` | Integer (px) | `230` |
| `cell_thickness_px` | Integer (px) | `210` |
| `loop_spacing_px` | Integer (px) | `260` |
| `gap_px` | Integer (px) | `5` |
| `start_angle_deg` | Angle in degrees | `-90` |
| `direction` | `1` counterclockwise or `-1` clockwise | `1` |
| `cell_fill` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple | `(255, 255, 255)` |
| `cell_outline` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple | `(0, 0, 0)` |
| `cell_outline_width` | Integer | `7` |
| `font_path` | Font file path or font name, or `None` for the fallback | `'Arial'` |
| `letter_font_max_size` | Integer (px) | `320` |
| `letter_radial_bias` | Number. A negative value moves letters toward the inner arc. | `-0.12` |
| `letter_fill_w` | Number from 0 to 1 | `0.74` |
| `letter_fill_h` | Number from 0 to 1 | `0.78` |
| `number_font_size` | Integer (px) | `48` |
| `number_inward_px` | Integer (px) | `32` |
| `number_safe_pad_px` | Integer (px) | `6` |
| `text_color` | `#RRGGBB`, Pillow color name, or RGB or RGBA tuple | `(0, 0, 0)` |
| `output_dir` | Path string or `Path`, or `None` for the standard output location | `None` |
| `save_to_desktop` | `True` or `False` | `False` |

## License

PuzzleWorks is released under the MIT License. See the included `LICENSE` file.
