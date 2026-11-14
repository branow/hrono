"""A fresh install prints no Python warning when it compiles the package."""

import warnings
from pathlib import Path

SRC = Path(__file__).parent.parent / "src"


def test_no_source_file_compiles_with_a_warning() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for path in SRC.rglob("*.py"):
            compile(path.read_text("utf-8"), str(path), "exec")
