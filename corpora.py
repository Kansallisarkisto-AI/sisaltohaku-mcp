"""The corpora this server exposes. Everything that needs the list (main.py, /ready, the tests) reads it from here.
"""

import importlib
from types import ModuleType

CORPORA = ["df", "voudintilit", "tuomiokirjat"]
GENERAL = ["overview"]


def corpus_modules() -> list[ModuleType]:
    """Import and return the corpus modules (which registers their tools)."""
    return [importlib.import_module(f"tools.{name}") for name in CORPORA]


def load_all() -> list[ModuleType]:
    """Import every tool module, corpus and general, so all tools are registered. Returns the corpus modules."""
    modules = corpus_modules()
    for name in GENERAL:
        importlib.import_module(f"tools.{name}")
    return modules


def general_tool_names() -> set[str]:
    return {tool for name in GENERAL for tool in importlib.import_module(f"tools.{name}").TOOLS}