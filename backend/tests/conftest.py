"""Pytest configuration. Async tests run via asyncio_mode = "auto" in pyproject.toml."""

import os

# Importing app.main loads the developer's .env, which never overrides variables that are
# already set. Setting them here keeps real keys, real prices and real LLM calls out of the tests.
os.environ["MASSIVE_API_KEY"] = ""
os.environ["OPENROUTER_API_KEY"] = ""
os.environ["LLM_MOCK"] = "false"
