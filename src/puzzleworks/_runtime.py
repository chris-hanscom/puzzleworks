from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from random import Random

_settings = ContextVar("puzzleworks_settings")
_rng = ContextVar("puzzleworks_rng")


@contextmanager
def generation_context(settings):
    rng = Random(settings.get("seed", settings.get("random_seed")))
    settings_token = _settings.set(settings)
    rng_token = _rng.set(rng)
    try:
        yield
    finally:
        _rng.reset(rng_token)
        _settings.reset(settings_token)


def current_settings():
    return _settings.get()


def current_rng():
    return _rng.get()


def output_directory(settings):
    configured = settings.get("output_dir")
    if configured is not None:
        directory = Path(configured).expanduser()
    elif settings.get("save_to_desktop"):
        directory = Path.home() / "Desktop"
    else:
        directory = Path("puzzles")
    return directory.resolve()
