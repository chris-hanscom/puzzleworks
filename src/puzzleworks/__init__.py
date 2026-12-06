"""Generate printable and interactive puzzles from Python."""

from collections.abc import Mapping
from copy import deepcopy
from importlib import import_module, resources
from typing import NamedTuple

from ._runtime import generation_context, output_directory

__all__ = ["defaults", "generate", "puzzles"]


class _Puzzle(NamedTuple):
    module: str
    entry: str
    formats: tuple[str, ...]
    accepts_settings: bool = True


_PUZZLES = {
    "center-stage": _Puzzle("center_stage", "generate_center_stage", ("png",)),
    "cipher": _Puzzle("cipher", "generate", ("html", "png", "pdf")),
    "compound-path": _Puzzle("compound_path", "generate", ("png",)),
    "criss-cross": _Puzzle("criss_cross", "create_crisscross", ("png", "pdf", "html")),
    "criss-cross-shape": _Puzzle("criss_cross_shape", "create_puzzle", ("png", "pdf")),
    "crossword": _Puzzle("crossword", "generate_crossword", ("png", "pdf"), False),
    "jumble": _Puzzle("jumble", "generate_jumble", ("html", "png")),
    "masyu": _Puzzle("masyu", "generate_masyu", ("png",)),
    "maze": _Puzzle("maze_perfect", "create_maze", ("html", "png"), False),
    "maze-letter": _Puzzle("maze_letter", "generate", ("html", "png", "pdf")),
    "regions": _Puzzle("regions", "main", ("png", "pdf"), False),
    "single-word-search": _Puzzle("single_word_search", "main", ("png",), False),
    "stacked-puzzle": _Puzzle("stacked_puzzle", "generate", ("png", "pdf")),
    "word-find": _Puzzle("word_find", "generate", ("html", "png", "pdf")),
    "word-ladder": _Puzzle("word_ladder", "main", ("html", "png", "both"), False),
    "word-spiral": _Puzzle("word_spiral", "run_puzzle", ("png", "pdf"), False),
}

_COMPOUND_ALIASES = {
    "output_dir": ("output", "output_dir"),
    "output_basename": ("output", "basename"),
    "save_to_desktop": ("output", "save_to_desktop"),
    "dpi": ("output", "dpi"),
    "font_path": ("text", "font_path"),
    "background_color": ("colors", "background"),
    "cell_size": ("grid", "cell_size"),
}
_ALIASES = {
    "masyu": {"seed": "random_seed"},
    "maze": {"cell_size": "cell_px"},
    "word-ladder": {"title_text": "title", "key_title_text": "key_title"},
}


def puzzles() -> dict[str, tuple[str, ...]]:
    """Return the supported puzzle names and their available output formats."""
    return {name: puzzle.formats for name, puzzle in _PUZZLES.items()}


def _resolve(name):
    canonical = name.strip().lower().replace("_", "-")
    if canonical == "maze-perfect":
        canonical = "maze"
    if canonical not in _PUZZLES:
        raise ValueError(f"Unknown puzzle {name!r}. Choose from {', '.join(_PUZZLES)}.")
    puzzle = _PUZZLES[canonical]
    module = import_module(f"._generators.{puzzle.module}", __name__)
    return canonical, puzzle, module


def _defaults(name, puzzle, module):
    options = deepcopy(module.SETTINGS)
    output = options["output"] if name == "compound-path" else options
    output.update(output_dir=None, save_to_desktop=False)
    options["output_type"] = options.get("output_type", puzzle.formats[0]).lower()
    # These generators previously drew from Python's unconfigured global RNG.
    if name in {"criss-cross", "regions", "stacked-puzzle"}:
        options["seed"] = None
    return options


def defaults(name: str) -> dict:
    """Return a fresh copy of one generator's settings."""
    return _defaults(*_resolve(name))


def _merge(target, overrides):
    for key, value in overrides.items():
        if key not in target:
            raise ValueError(f"Unknown setting {key!r}. Use defaults(name) to see the settings.")
        if isinstance(target[key], dict):
            if not isinstance(value, Mapping):
                raise TypeError(f"The {key!r} setting must be a mapping.")
            _merge(target[key], value)
        else:
            target[key] = deepcopy(value)


def _apply(name, target, overrides):
    if name == "compound-path":
        other = {key: value for key, value in overrides.items() if key not in _COMPOUND_ALIASES}
        _merge(target, other)
        for alias, (group, key) in _COMPOUND_ALIASES.items():
            if alias in overrides:
                target[group][key] = deepcopy(overrides[alias])
    else:
        aliases = _ALIASES.get(name, {})
        normal = {aliases.get(key, key): value for key, value in overrides.items()}
        _merge(target, normal)


def generate(name: str, *inputs, settings: Mapping | None = None, **overrides) -> None:
    """Generate a puzzle using its required inputs and write its files to disk."""
    name, puzzle, module = _resolve(name)
    options = _defaults(name, puzzle, module)
    if settings is not None:
        _apply(name, options, settings)
    _apply(name, options, overrides)
    output_type = options["output_type"].strip().lower()
    if output_type not in puzzle.formats:
        raise ValueError(f"{name} supports these output formats: {', '.join(puzzle.formats)}.")
    options["output_type"] = output_type

    output = options["output"] if name == "compound-path" else options
    output["output_dir"] = output_directory(output)
    output["output_dir"].mkdir(parents=True, exist_ok=True)

    def run():
        with generation_context(options):
            entry = getattr(module, puzzle.entry)
            if puzzle.accepts_settings:
                entry(*inputs, settings=options)
            else:
                entry(*inputs)

    if name in {"maze", "criss-cross-shape"}:
        shape = options["shape"].strip().lower()
        if shape == "heart":
            options["shape"] = "mask"
            if name == "maze":
                options["mask_preserve_aspect"] = True
            heart = resources.files(__name__).joinpath("masks", "heart.png")
            with resources.as_file(heart) as path:
                options["mask_path"] = path
                run()
            return
        if options["mask_path"] and "shape" not in (settings or {}) and "shape" not in overrides:
            shape = "mask"
        options["shape"] = shape
    run()
