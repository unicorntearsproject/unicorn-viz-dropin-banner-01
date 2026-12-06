"""Saved-state robustness and text-editor behavior (audit 2026-11-27 P3-3,
P3-8).

No GL: the controller is built on a mock context, which is enough for state
and text-field code that never draws.  No window, no hardware, no network.
"""
from __future__ import annotations

import importlib.util
import logging
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

pytest.importorskip('PIL')

_ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    'banner_under_test_state', _ROOT / 'banner_controller.py'
)
_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _mod
_spec.loader.exec_module(_mod)
BannerController = _mod.BannerController


class _Api:
    def __init__(self, state: dict | None = None) -> None:
        self.ctx = MagicMock()
        self.state: dict = dict(state or {})

    def get_runtime_state(self, key, default=None):
        return self.state.get(key, default)

    def set_runtime_state(self, key, value) -> None:
        self.state[key] = value

    def __getattr__(self, name):
        return lambda *a, **k: None


class _App:
    def __init__(self, api: _Api) -> None:
        self.vj_api = api


def _banner(state: dict | None = None, **cfg) -> BannerController:
    return BannerController(_App(_Api({'banner': state} if state else None)), cfg)


# ------------------------------------------------------------------ P3-3


@pytest.mark.parametrize('key', ['max_line_chars', 'font_px', 'alpha'])
def test_non_numeric_saved_value_keeps_configured_value(key, caplog) -> None:
    configured = {'max_line_chars': 60, 'font_px': 30, 'alpha': 0.7}
    with caplog.at_level(logging.WARNING):
        b = _banner({key: 'oops', 'text': 'Hello'}, **configured)
    assert b._text == 'Hello'
    assert b._max_line_chars == 60
    assert b._font_px == 30
    assert b._alpha == pytest.approx(0.7)
    assert any(key in r.getMessage() for r in caplog.records)


def test_numeric_saved_values_still_apply() -> None:
    b = _banner({'max_line_chars': 50, 'font_px': '40', 'alpha': 0.5})
    assert (b._max_line_chars, b._font_px, b._alpha) == (50, 40, 0.5)


# ------------------------------------------------------------------ P3-8: editor


def _editor(text: str, max_line_chars: int = 80) -> BannerController:
    b = _banner(text=text, max_line_chars=max_line_chars)
    b._cursor = len(b._text)
    b._sel_start = None
    return b


def test_insert_at_cursor_and_backspace() -> None:
    b = _editor('Hello')
    b._tf_insert(' world')
    assert b._text == 'Hello world'
    b._tf_delete_before()
    assert b._text == 'Hello worl'
    assert b._cursor == len(b._text)


def test_insert_drops_control_characters_but_keeps_newline() -> None:
    b = _editor('A')
    b._tf_insert('\x07B\nC')
    assert b._text == 'AB\nC'


def test_insert_past_line_cap_is_dropped_and_flashes() -> None:
    b = _editor('x' * 20, max_line_chars=20)
    b._tf_insert('yz')
    assert b._text == 'x' * 20
    assert b._cap_flash_t > 0.0
    b._tf_insert('\nyz')
    assert b._text == 'x' * 20 + '\nyz'


def test_selection_replace_and_selected_text() -> None:
    b = _editor('one two three')
    b._tf_move_doc_home()
    b._tf_move_word_right(select=True)
    assert b._tf_selected_text().strip() == 'one'
    b._tf_insert('ONE ')
    assert b._text.startswith('ONE ')
    assert b._text.endswith('two three')


def test_select_all_then_delete_after_clears() -> None:
    b = _editor('abc')
    b._tf_select_all()
    b._tf_delete_after()
    assert b._text == ''
    assert b._cursor == 0


def test_delete_word_before() -> None:
    b = _editor('alpha beta')
    b._tf_delete_word_before()
    assert b._text.rstrip() == 'alpha'


def test_home_end_and_vertical_moves_stay_in_bounds() -> None:
    b = _editor('ab\ncdef')
    b._tf_move_home()
    assert b._cursor == 3
    b._tf_move_up()
    assert 0 <= b._cursor <= 2
    b._tf_move_end()
    assert b._cursor == 2
    b._tf_move_down()
    assert 3 <= b._cursor <= len(b._text)
    b._tf_move_doc_end()
    assert b._cursor == len(b._text)
    b._tf_move_right()
    assert b._cursor == len(b._text)
    b._tf_move_doc_home()
    b._tf_move_left()
    assert b._cursor == 0
