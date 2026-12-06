# PuzzleWorks

PuzzleWorks generates printable and interactive puzzles from Python. It includes 16 generators with a shared interface and a built-in heart mask for Perfect Maze and Shaped Criss-Cross.

## Install

Python 3.10 or newer is required. After the package is published to PyPI, install it with:

```sh
python -m pip install puzzleworks
```

From the directory containing `pyproject.toml`, run:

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

Use `defaults(name)` to see every setting for a generator. The returned dictionary is a fresh copy. Pass a partial settings dictionary, keyword overrides, or both. A keyword override takes precedence over the same option in the dictionary.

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

- Use `output_dir`, `output_basename`, `output_type`, and `dpi` across generators. DPI applies to print output. Files go into `./puzzles/` by default. Set `save_to_desktop=True` to use your Desktop. An explicit `output_dir` takes precedence.
- The original per-generator setting names are available, including grouped settings in Compound Path. Compound Path also accepts shared options like `output_basename` at the top level. For nested overrides, passing `{"grid": {"rows": 5}}` keeps the other grid settings at their defaults.
- Randomized generators accept `seed`. Masyu still accepts `random_seed`, and Word Ladder still accepts `title` and `key_title` alongside `title_text` and `key_title_text`. Perfect Maze accepts both `cell_size` and the original `cell_px`.
- Set `wordlist_path` for Crossword. Use a text file with one word or `WORD;SCORE` per line. Standard grids need a large list with words of varied lengths. The repository does not bundle a full word list.

## Generators

Pass the listed inputs to `generate()` in order after the puzzle name. Call `puzzles()` to get the names and formats in Python.

| Puzzle name | Inputs | Output formats |
| --- | --- | --- |
| `center-stage` | Across word list, down word list, center word | PNG |
| `cipher` | Phrase | HTML, PNG, PDF |
| `compound-path` | List of comma-separated paths. Add `*` after a word to hide it in the puzzle. | PNG |
| `criss-cross` | List of `(word, clue)` pairs | PNG, PDF, HTML |
| `criss-cross-shape` | List of `(word, clue)` pairs forming a closed chain | PNG, PDF |
| `crossword` | Word list configured through `wordlist_path` | PNG, PDF |
| `jumble` | Comma-separated words, solution phrase | HTML, PNG |
| `masyu` | None | PNG |
| `maze-letter` | Phrase | HTML, PNG, PDF |
| `maze-perfect` | None | HTML, PNG |
| `regions` | None | PNG, PDF |
| `single-word-search` | Word to find | PNG |
| `stacked-puzzle` | Comma-separated words, target phrase | PNG, PDF |
| `word-find` | Comma-separated words | HTML, PNG, PDF |
| `word-ladder` | A list or comma-separated sequence of words differing by one letter at each step | HTML, PNG, or both |
| `word-spiral` | Inward `(word, clue)` pairs, outward `(word, clue)` pairs. Their concatenated answers must read in opposite directions. | PNG, PDF |

## License

PuzzleWorks is released under the MIT License. See the included `LICENSE` file.
