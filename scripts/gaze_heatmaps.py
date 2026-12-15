"""
Per-image gaze heatmaps from the experiment's Firestore `responses`.

For every stimulus image, pools the gaze samples from all trials that showed it,
maps them from screen pixels onto the image, and draws a smoothed density map
over the grayscale image. Writes one PNG per image plus a contact sheet.

Setup (once):
    python3 -m venv .venv
    .venv/bin/pip install -r scripts/requirements.txt
    # Firebase console -> Project settings -> Service accounts ->
    # "Generate new private key", saved as secrets/firebase-service-account.json

Usage:
    .venv/bin/python scripts/gaze_heatmaps.py --fetch       # download fresh data, then plot
    .venv/bin/python scripts/gaze_heatmaps.py               # plot from the cached download
    .venv/bin/python scripts/gaze_heatmaps.py --since 2026-12-01 --condition between
    .venv/bin/python scripts/gaze_heatmaps.py --help        # all options

How samples land on the image:
    Each trial row stores `stimulus_rect`, the square stimulus container in
    viewport pixels. The image is drawn inside it with `object-fit: contain`
    (scaled to fit, centered), so a gaze point (x, y) maps to image pixels via
    the image's natural size. Samples outside the drawn image are dropped and
    counted as "off-image".

Weighting:
    Every trial counts equally: a trial's samples share a total weight of 1,
    so a slow response doesn't outweigh a fast one.
"""

import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
DEFAULT_CREDENTIALS = REPO / "secrets" / "firebase-service-account.json"
DEFAULT_CACHE = REPO / "data" / "responses.json"
DEFAULT_OUT = REPO / "analysis" / "gaze_heatmaps"

GRID_LONG_SIDE = 400  # density grid resolution (long side, cells)

# Sequential single-hue ramp (light -> dark blue). Low density is also made
# transparent, so the image shows through where people rarely looked.
BLUE_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
DENSITY_CMAP = LinearSegmentedColormap.from_list("gaze_blue", BLUE_RAMP)
PAGE_GRAY = (128, 128, 128)  # experiment page background (styles.css: #808080)
TEXT_INK = "#222222"
MUTED_INK = "#666666"


def rel(path: Path) -> str:
    """Path relative to the repo when inside it, for friendlier messages."""
    try:
        return str(path.resolve().relative_to(REPO))
    except ValueError:
        return str(path)


# ---------------------------------------------------------------- data


def fetch_responses(credentials: Path, cache: Path) -> list[dict]:
    """Download every document in `responses` with admin access; cache as JSON."""
    if not credentials.exists():
        sys.exit(
            f"No service account key at {credentials}.\n"
            "Firebase console -> Project settings -> Service accounts -> "
            "Generate new private key, and save it there (it's gitignored)."
        )
    import firebase_admin
    from firebase_admin import credentials as fb_credentials, firestore

    app = firebase_admin.initialize_app(fb_credentials.Certificate(str(credentials)))
    try:
        rows = []
        for doc in firestore.client(app).collection("responses").stream():
            rows.append({"_id": doc.id, **doc.to_dict()})
    finally:
        firebase_admin.delete_app(app)

    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(rows, default=str))
    print(f"Fetched {len(rows)} trial rows -> {rel(cache)}")
    return rows


def load_responses(cache: Path) -> list[dict]:
    if not cache.exists():
        sys.exit(f"No cached data at {cache}. Run with --fetch first.")
    return json.loads(cache.read_text())


def keep_row(row: dict, args) -> bool:
    if not row.get("image") or not row.get("gaze") or not row.get("stimulus_rect"):
        return False
    if args.condition and row.get("condition") not in args.condition:
        return False
    if args.correct == "correct" and row.get("correct") is not True:
        return False
    if args.correct == "incorrect" and row.get("correct") is not False:
        return False
    if args.since and (row.get("timestamp") or "") < args.since:
        return False
    return True


# ---------------------------------------------------------------- geometry


def contain_transform(rect: dict, img_w: int, img_h: int):
    """Screen px -> image px for an image drawn with object-fit: contain in rect."""
    cw, ch = rect["width"], rect["height"]
    scale = min(cw / img_w, ch / img_h)  # screen px per image px
    off_x = rect["left"] + (cw - img_w * scale) / 2
    off_y = rect["top"] + (ch - img_h * scale) / 2
    return scale, off_x, off_y


def gaussian_blur(grid: np.ndarray, sigma: float) -> np.ndarray:
    """Separable Gaussian blur with zero padding (mass near edges falls off)."""
    if sigma <= 0:
        return grid
    radius = max(1, int(math.ceil(3 * sigma)))
    x = np.arange(-radius, radius + 1)
    kernel = np.exp(-(x**2) / (2 * sigma**2))
    kernel /= kernel.sum()
    out = np.apply_along_axis(lambda r: np.convolve(r, kernel, mode="same"), 1, grid)
    return np.apply_along_axis(lambda c: np.convolve(c, kernel, mode="same"), 0, out)


def image_density(rows: list[dict], img_w: int, img_h: int, args):
    """Accumulate one image's trials into a smoothed density grid."""
    g = GRID_LONG_SIDE / max(img_w, img_h)  # grid cells per image px
    gw, gh = max(1, round(img_w * g)), max(1, round(img_h * g))
    grid = np.zeros((gh, gw))
    total = on_image = 0
    scales = []

    for row in rows:
        scale, off_x, off_y = contain_transform(row["stimulus_rect"], img_w, img_h)
        scales.append(scale)
        samples = [s for s in row["gaze"] if s.get("t", 0) >= args.skip_ms]
        if not samples:
            continue
        weight = 1.0 / len(samples)  # each trial sums to 1
        for s in samples:
            total += 1
            u = (s["x"] - off_x) / scale  # image px
            v = (s["y"] - off_y) / scale
            if 0 <= u < img_w and 0 <= v < img_h:
                on_image += 1
                grid[min(gh - 1, int(v * g)), min(gw - 1, int(u * g))] += weight

    # Kernel width is given in screen px (gaze error lives on the screen);
    # convert with this image's typical on-screen scale.
    sigma_grid = args.sigma_px / float(np.median(scales)) * g if scales else 0
    density = gaussian_blur(grid, sigma_grid)
    return density, total, on_image


# ---------------------------------------------------------------- drawing


def overlay_rgba(density: np.ndarray) -> np.ndarray:
    """Density -> RGBA overlay: blue ramp, alpha rising with density."""
    peak = density.max()
    norm = density / peak if peak > 0 else density
    rgba = DENSITY_CMAP(norm)
    # Fade in from fully clear just above zero, with no hard edge.
    rgba[..., 3] = np.clip((norm - 0.03) / 0.97, 0, 1) ** 0.7 * 0.85
    return rgba


def draw_panel(ax, gray: np.ndarray, density: np.ndarray, img_w: int, img_h: int):
    extent = (0, img_w, img_h, 0)
    ax.imshow(gray, cmap="gray", vmin=0, vmax=255, extent=extent, interpolation="bilinear")
    ax.imshow(overlay_rgba(density), extent=extent, interpolation="bilinear")
    ax.set_xlim(0, img_w)
    ax.set_ylim(img_h, 0)
    ax.set_axis_off()


def stats_line(n_trials: int, total: int, on_image: int) -> str:
    off = 100 * (1 - on_image / total) if total else 0
    return f"n = {n_trials} trials · {total} samples · {off:.0f}% off-image"


def save_single(path: Path, title: str, subtitle: str, gray, density, img_w, img_h, dpi):
    aspect = img_h / img_w
    # Fixed-inch header and footer, so text never collides with the image.
    w_in, img_in = 6.0, 6.0 * 0.92 * aspect
    header_in, footer_in = 0.95, 0.75
    h_in = header_in + img_in + footer_in
    fig = plt.figure(figsize=(w_in, h_in))
    ax = fig.add_axes((0.04, footer_in / h_in, 0.92, img_in / h_in))
    draw_panel(ax, gray, density, img_w, img_h)
    fig.text(0.04, 1 - 0.18 / h_in, title, color=TEXT_INK, fontsize=12, weight="bold", va="top")
    fig.text(0.04, 1 - 0.45 / h_in, subtitle, color=MUTED_INK, fontsize=8.5, va="top", linespacing=1.5)

    cax = fig.add_axes((0.25, 0.42 / h_in, 0.50, 0.09 / h_in))
    sm = plt.cm.ScalarMappable(cmap=DENSITY_CMAP, norm=plt.Normalize(0, 1))
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal", ticks=[0, 0.5, 1])
    cb.outline.set_visible(False)
    cb.ax.tick_params(colors=MUTED_INK, labelsize=8, length=0)
    cb.set_label("relative gaze density (image max = 1)", color=MUTED_INK, fontsize=8)

    fig.savefig(path, dpi=dpi, facecolor="white")
    plt.close(fig)


def save_contact_sheet(path: Path, panels: list[dict], caption: str, dpi: int):
    cols = min(4, len(panels))
    rows = math.ceil(len(panels) / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(3.2 * cols, 3.4 * rows + 0.8), squeeze=False)
    for ax in axes.flat:
        ax.set_axis_off()
    for ax, p in zip(axes.flat, panels):
        draw_panel(ax, p["gray"], p["density"], p["w"], p["h"])
        ax.set_title(
            f"{p['name']}\n{p['n_trials']} trials · {p['on_image']} on-image samples",
            color=TEXT_INK, fontsize=8, pad=4,
        )
    fig.suptitle(caption, color=MUTED_INK, fontsize=9, y=0.995)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path, dpi=dpi, facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- main


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fetch", action="store_true", help="download fresh data from Firestore first")
    ap.add_argument("--credentials", type=Path, default=DEFAULT_CREDENTIALS, help="service account key JSON")
    ap.add_argument("--cache", type=Path, default=DEFAULT_CACHE, help="local copy of the responses (JSON)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder for PNGs")
    ap.add_argument("--condition", action="append", help="only this condition (repeatable): between, within_fox, within_lemur")
    ap.add_argument("--correct", choices=["all", "correct", "incorrect"], default="all", help="filter by response accuracy")
    ap.add_argument("--since", help="only trials on/after this ISO date, e.g. 2026-12-01 (drops old dev data)")
    ap.add_argument("--skip-ms", type=float, default=0, help="drop samples in the first N ms of each trial")
    ap.add_argument("--sigma-px", type=float, default=40, help="smoothing kernel SD in screen px (default 40)")
    ap.add_argument("--dpi", type=int, default=150)
    args = ap.parse_args()

    rows = fetch_responses(args.credentials, args.cache) if args.fetch else load_responses(args.cache)
    kept = [r for r in rows if keep_row(r, args)]
    by_image = defaultdict(list)
    for r in kept:
        by_image[r["image"]].append(r)
    print(f"{len(kept)} of {len(rows)} trial rows have gaze data and pass filters; {len(by_image)} images")

    args.out.mkdir(parents=True, exist_ok=True)
    filters = [f"{args.correct} responses" if args.correct != "all" else "all responses"]
    if args.since:
        filters.append(f"since {args.since}")
    if args.skip_ms:
        filters.append(f"first {args.skip_ms:g} ms dropped")
    filters.append(f"σ = {args.sigma_px:g} screen px")
    filter_text = " · ".join(filters)

    panels, missing = [], []
    for image_path in sorted(by_image):
        file = REPO / image_path
        if not file.exists():
            missing.append(image_path)
            continue
        img = Image.open(file)
        img_w, img_h = img.size
        # Transparent backgrounds sit on the page's gray, as participants saw them.
        backdrop = Image.new("RGBA", img.size, PAGE_GRAY + (255,))
        gray = np.asarray(Image.alpha_composite(backdrop, img.convert("RGBA")).convert("L"))
        trials = by_image[image_path]
        density, total, on_image = image_density(trials, img_w, img_h, args)

        name = file.stem
        conditions = sorted({t.get("condition") or "?" for t in trials})
        save_single(
            args.out / f"{name}.png",
            title=name,
            subtitle=f"{stats_line(len(trials), total, on_image)}\ncondition: {', '.join(conditions)} · {filter_text}",
            gray=gray, density=density, img_w=img_w, img_h=img_h, dpi=args.dpi,
        )
        panels.append(dict(name=name, gray=gray, density=density, w=img_w, h=img_h,
                           n_trials=len(trials), on_image=on_image))

    if panels:
        cond = f"condition: {', '.join(args.condition)}" if args.condition else "all conditions"
        caption = (f"Gaze density per image ({cond} · {filter_text}). "
                   "Each panel is scaled to its own maximum; compare where, not how much.")
        save_contact_sheet(args.out / "_contact_sheet.png", panels, caption, args.dpi)
        print(f"Wrote {len(panels)} heatmaps + _contact_sheet.png -> {rel(args.out)}/")
    if missing:
        print(f"Skipped {len(missing)} images not found in the repo (renamed or deleted?):")
        for m in missing:
            print(f"  {m}")


if __name__ == "__main__":
    main()
