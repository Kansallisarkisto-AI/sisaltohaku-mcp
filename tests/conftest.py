"""Fail once, clearly, when the async test plugin is missing"""

import pytest

def pytest_configure(config: pytest.Config) -> None:
    if not config.pluginmanager.hasplugin("asyncio"):
        raise pytest.UsageError("these tests need pytest-asyncio in the same environment that runs pytest (try: python -m pip install pytest-asyncio, then python -m pytest)")