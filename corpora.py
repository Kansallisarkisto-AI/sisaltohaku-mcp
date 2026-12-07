"""The corpora this server exposes. Everything that needs the list (main.py, /ready, the tests) reads it from here.

Adding a corpus takes three things:
    1. tools/<name>.py   its tools, plus INDEX, UNIT, YEAR_FIELDS and REQUIRES (see tools/df.py). It may also declare
                         LISTED_VALUES and COUNT_MISSING: fields whose values, or whose missing values, describe_collections
                         then reports live from the index.
    2. prompts.py        an entry in COLLECTIONS (title, tools, description, time_period, whatever else the experts say) and a
                         description for each of its tools in TOOLS
    3. its name in CORPORA below

Modules in GENERAL serve the server as a whole rather than one corpus (describe_collections). Each declares TOOLS.
"""

import importlib
from types import ModuleType

CORPORA = ["df", "voudintilit", "tuomiokirjat", "perukirjat", "ortodoksiset_kirkonkirjat"]
GENERAL = ["overview"]


def corpus_modules() -> list[ModuleType]:
    """Import and return the corpus modules (which registers their tools)."""
    return [importlib.import_module(f"tools.{name}") for name in CORPORA]


def load_all() -> list[ModuleType]:
    """Import every tool module, corpus and general, so all tools are registered. Returns the corpus modules. Safe to call again."""
    modules = corpus_modules()
    for name in GENERAL:
        importlib.import_module(f"tools.{name}")
    return modules


def general_tool_names() -> set[str]:
    return {tool for name in GENERAL for tool in importlib.import_module(f"tools.{name}").TOOLS}