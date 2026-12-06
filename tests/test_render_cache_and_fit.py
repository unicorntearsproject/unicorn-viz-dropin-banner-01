"""Banner render cost, fit and reversible reflow (audit 2026-11-27 P2-6,
P2-7, P2-8).

GL tests run offscreen on an EGL standalone context and skip when none can
be made.  A fake ``vj_api`` carries the context and an in-memory runtime
state; no window, no hardware, no network.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip('PIL')
from PIL import Image, ImageDraw  # noqa: E402

_ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('banner_under_test_cache', _ROOT / 'banner_controller.py')
_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _mod
_spec.loader.exec_module(_mod)
BannerController = _mod.BannerController

_W, _H = 1280, 720


class _Audio:
    def __init__(self, beat: float = 0.0) -> None:
        self.bass_n = 0.4
        self.mid_n = 0.4
        self.treble_n = 0.3
        self.beat = beat


class _CtxProxy:
    """Context whose ``screen`` is an offscreen framebuffer."""

    def __init__(self, ctx, fbo) -> None:
        object.__setattr__(self, '_c', ctx)
        object.__setattr__(self, 'screen', fbo)

    def __getattr__(self, name):
        return getattr(self._c, name)

    def __setattr__(self, name, value):
        setattr(self._c, name, value)


class _Api:
    def __init__(self, ctx=None) -> None:
        self.ctx = ctx
        self.state: dict = {}
        self.writes = 0

    def get_runtime_state(self, key, default=None):
        return self.state.get(key, default)

    def set_runtime_state(self, key, value) -> None:
        self.state[key] = value
        self.writes += 1

    def __getattr__(self, name):
        return lambda *a, **k: None


class _App:
    def __init__(self, api: _Api) -> None:
        self.vj_api = api


@pytest.fixture(scope='module')
def gl():
    moderngl = pytest.importorskip('moderngl')
    try:
        ctx = moderngl.create_standalone_context(require=330, backend='egl')
    except Exception as exc:  # no GPU / EGL in this environment
        pytest.skip(f'no offscreen GL context: {exc}')
    ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
    fbo = ctx.simple_framebuffer((_W, _H), components=4)
    yield _CtxProxy(ctx, fbo)
    fbo.release()
    ctx.release()


def _banner(gl, **cfg) -> BannerController:
    return BannerController(_App(_Api(gl)), dict({'enabled': True}, **cfg))


def _count(b: BannerController, name: str) -> list[int]:
    n = [0]
    orig = getattr(b, name)

    def wrapped(*a, **k):
        n[0] += 1
        return orig(*a, **k)

    setattr(b, name, wrapped)
    return n


def _frames(b: BannerController, n: int) -> None:
    for i in range(n):
        audio = _Audio(beat=1.0 if i % 30 == 0 else 0.0)
        b.update(1 / 60, audio)
        b.render_overlay(_W, _H, 1 / 60, audio)


# ------------------------------------------------------------------ P2-6


@pytest.mark.parametrize('beat_color', [True, False])
def test_steady_banner_rasters_only_on_line_change(gl, beat_color: bool) -> None:
    b = _banner(gl, beat_color_enabled=beat_color)
    counters = [
        _count(b, name) for name in ('_build_banner_image', '_build_banner_text_image')
        if hasattr(b, name)
    ]
    _frames(b, 600)
    total = sum(c[0] for c in counters)
    # 600 frames at 60 fps = 10 s = about 2.2 line cycles of 4.6 s each:
    # one background raster plus one per line shown.
    assert total <= 1 + 4, total


def test_open_modal_with_nothing_changing_does_not_rebuild(gl) -> None:
    b = _banner(gl, enabled=False)
    b._show_config = True
    builds = _count(b, '_build_modal_image')
    _frames(b, 120)
    assert builds[0] == 1


def test_modal_rebuilds_when_its_content_changes(gl) -> None:
    b = _banner(gl, enabled=False)
    b._show_config = True
    builds = _count(b, '_build_modal_image')
    _frames(b, 2)
    b._set_font_px(b._font_px + 2)
    _frames(b, 2)
    assert builds[0] == 2


def test_cached_banner_matches_a_fresh_raster_at_full_fade(gl) -> None:
    b = _banner(gl, beat_color_enabled=False)
    b._line_cycle_t = _mod._FADE_S + 0.5          # holding: fade == 1
    gl.screen.use()
    gl.screen.clear(0.0, 0.0, 0.0, 1.0)
    b.render_overlay(_W, _H, 0.0, _Audio())
    shot = np.frombuffer(gl.screen.read(components=3), dtype=np.uint8).reshape(_H, _W, 3)[::-1]
    strip = shot[_H - b._banner_height:]
    line, _ = b._current_line_fade()
    text = np.asarray(b._build_banner_text_image(_W, line))
    lit = text[..., 3] == 255
    assert lit.sum() > 100
    # Fully covered text pixels show the plain (beat color off) text color.
    assert np.abs(strip[lit].astype(int) - (234, 238, 245)).max() <= 2


# ------------------------------------------------------------------ P2-7


def _line_image(b: BannerController, width: int, idx: int, line: str) -> np.ndarray:
    """The rasterized line (text layer; pre-0.14.1 builds drew it into the
    strip image itself)."""
    if hasattr(b, '_build_banner_text_image'):
        return np.asarray(b._build_banner_text_image(width, line))
    b._line_idx = idx
    b._line_cycle_t = _mod._FADE_S + 0.5
    return np.asarray(b._build_banner_image(width))


@pytest.mark.parametrize('width', [1280, 1920])
@pytest.mark.parametrize('font_px', [16, 28, 56])
def test_every_line_fits_inside_the_strip(gl, width: int, font_px: int) -> None:
    b = _banner(gl, font_px=font_px, beat_color_enabled=False)
    # The default text, plus a line of solid glyphs (no gaps for a cut to
    # hide in) at the full max-line length.
    b._text = b._text + '\n' + 'W' * b._max_line_chars
    for idx, line in enumerate(b._display_lines()):
        img = _line_image(b, width, idx, line)
        ink = (img[..., 3] > 0) & (img[..., :3].max(axis=2) > 100)
        ink[:3] = False     # the strip's blue top accent is not text
        cols = np.nonzero(ink.any(axis=0))[0]
        assert cols.size, line
        # Ink stays inside the side padding (no character runs off the edge).
        assert cols.min() >= b._pad_x - 2 and cols.max() <= width - b._pad_x + 2, (line, cols.max())


def test_line_that_fits_keeps_the_configured_font(gl) -> None:
    b = _banner(gl)
    draw = ImageDraw.Draw(Image.new('RGBA', (4, 4)))
    assert b._fit_font(draw, 'short', 1000.0) is b._font


# ------------------------------------------------------------------ P2-8


def test_max_line_down_and_back_restores_the_text(gl) -> None:
    b = _banner(gl)
    original = b._text
    n0 = len(b._display_lines())
    for _ in range(8):
        b._set_max_line_chars(b._max_line_chars - 10)
    assert len(b._display_lines()) > n0
    for _ in range(8):
        b._set_max_line_chars(b._max_line_chars + 10)
    assert b._text == original


def test_operator_line_breaks_survive_a_round_trip(gl) -> None:
    b = _banner(gl)
    b._text = 'Short one\nA second line that is quite a bit longer than twenty chars'
    original = b._text
    b._set_max_line_chars(20)
    b._set_max_line_chars(100)
    assert b._text == original


def test_editing_after_a_reflow_becomes_the_new_source(gl) -> None:
    b = _banner(gl)
    b._set_max_line_chars(20)
    b._text = b._text + '\nnew'
    edited = b._text
    b._set_max_line_chars(100)
    assert b._text == b._enforce_line_cap(edited)


def test_reversible_reflow_survives_a_restart(gl) -> None:
    api = _Api(gl)
    b = BannerController(_App(api), {'enabled': True})
    original = b._text
    b._set_max_line_chars(20)
    b._persist_runtime_state()
    b2 = BannerController(_App(api), {'enabled': True})
    assert b2._max_line_chars == 20
    b2._set_max_line_chars(100)
    assert b2._text == original


def test_per_frame_sprite_box_composes_to_the_full_modal(gl) -> None:
    b = _banner(gl)
    b._color_phase = 3.7
    b._beat = 0.6
    full, mw, _ = b._build_modal_image(_W)
    base, _, _ = b._build_modal_image(_W, sprite=False)
    sx, sy = b._sprite_origin(mw)
    box = (sx, sy, sx + _mod._SPRITE_SIZE + 1, sy + _mod._SPRITE_SIZE + 1)
    sprite = base.crop(box)
    b._draw_config_sprite(ImageDraw.Draw(sprite), mw, origin=(0, 0))
    base.paste(sprite, box)
    assert np.array_equal(np.asarray(full), np.asarray(base))
