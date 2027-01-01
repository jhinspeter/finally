"""The background import of litellm. `_load_acompletion` is faked, so nothing is imported."""

import threading

import pytest

from app.chat import llm, preload_llm


@pytest.fixture
def loads(monkeypatch):
    """Live mode with a key. Records the thread of each load; set `error` to make it fail."""

    class Loads(list):
        error = None

    loads = Loads()

    def load():
        loads.append(threading.current_thread())
        if loads.error:
            raise loads.error

    monkeypatch.setattr(llm, "_load_acompletion", load)
    monkeypatch.setenv("LLM_MOCK", "false")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    return loads


def preload_and_wait():
    before = set(threading.enumerate())
    preload_llm()
    for thread in set(threading.enumerate()) - before:
        thread.join(timeout=5)


def test_started_with_a_key(loads):
    preload_and_wait()
    [thread] = loads
    assert thread is not threading.current_thread()
    assert thread.daemon


def test_skipped_in_mock_mode(loads, monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    preload_and_wait()
    assert loads == []


def test_skipped_without_a_key(loads, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    preload_and_wait()
    assert loads == []


def test_failure_is_only_logged(loads, caplog):
    loads.error = ImportError("broken install")
    preload_and_wait()
    assert "Could not preload litellm" in caplog.text
