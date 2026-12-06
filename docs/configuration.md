# banner-01 Configuration

Owner: Drop-in Maintainers
Status: active
Last updated: 2026-12-05

## Purpose

Reference for banner drop-in configuration keys.

## Config Block

```toml
[banner]
enabled = true
text = "Welcome to Unicorn Viz"
max_line_chars = 100
font_px = 28
beat_color_enabled = true
alpha = 0.88
```

## Keys

- `enabled` (bool): startup visibility state.
- `text` (str): banner content. `\n` starts a new line in the fade cycle;
  one line is shown at a time. Lines longer than `max_line_chars` are
  word-wrapped to fit at load time, same as while typing.
- `max_line_chars` (int): hard character cap per line, enforced live while
  typing in the config modal's editor.  Lowering it in the modal rewraps
  over-long lines; raising it again restores the text as you last typed it
  (line breaks included), also after a restart.
- `font_px` (int): font size in pixels.  A line too wide for the window is
  drawn in a smaller size so it fits, rather than cut off at the edge.
- `beat_color_enabled` (bool): enable beat-reactive text color cycling.
- `alpha` (float): strip opacity.

## Valid Ranges

- `max_line_chars`: clamped to `20` - `200`
- `font_px`: clamped to `16` - `56`
- `alpha`: clamped to `0.35` - `1.0`

## Related Docs

- ../README.md
- operations.md
- integration.md
- troubleshooting.md
