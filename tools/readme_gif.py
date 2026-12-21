"""Assemble the README animation from the frames captured by tests/browser/screenshots.spec.ts.

    python -m tools.readme_gif

Frames come from .local/readme-frames/*.png (1280 x 860). The GIF is scaled to 900 px wide with a 64-colour palette
to stay well under 5 MB, and written to docs/media/demo.gif.
"""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FRAMES = ROOT / ".local" / "readme-frames"
OUT = ROOT / "docs" / "media" / "demo.gif"
WIDTH = 900
HOLD_MS = [1600, 1400, 2600, 2200, 2600, 2200, 2400]


def main() -> None:
    paths = sorted(FRAMES.glob("*.png"))
    if not paths:
        raise SystemExit("No frames: run the screenshots spec first (see its header).")
    frames = []
    for path in paths:
        with Image.open(path) as image:
            rgb = image.convert("RGB")
            height = round(rgb.height * WIDTH / rgb.width)
            frames.append(rgb.resize((WIDTH, height), Image.Resampling.LANCZOS)
                          .quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
    durations = [HOLD_MS[i] if i < len(HOLD_MS) else 2000 for i in range(len(frames))]
    frames[0].save(OUT, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    print(f"{OUT.relative_to(ROOT)}: {len(frames)} frames, {OUT.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
