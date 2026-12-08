#!/usr/bin/env python3
"""
Triage rough background-removed animal PNGs (RGBA, same size as original photo).

For each PNG it:
  1. Thresholds alpha and finds the animal's bounding box (crops to it)
  2. Measures bbox, silhouette area, fill ratio, semi-transparent edge share
  3. For EACH reference viewport, computes the largest display size that fits
     the cap, where cap = min(max_frac * viewport, --max-css-px clamp)
  4. Checks the source has >= dpr_cap source px per CSS px at that display size
  5. Reports PASS / BORDERLINE / FAIL per viewport and overall (worst case)

Requires: pip install pillow numpy

Usage:
  python triage_cutouts.py cutouts/ --out triage_out
  python triage_cutouts.py cutouts/ --viewports 1280x720 1440x900 1920x1080
  python triage_cutouts.py cutouts/ --max-css-px 0 0        # disable the clamp
  python triage_cutouts.py cutouts/ --target-frac 0.8       # animals shown at 80% of cap

FLAGS
  folder                  (positional, required) Folder of RGBA .png cutouts to triage.
 
  --out DIR               Output folder for triage.csv and cropped/ PNGs.
                          Default: triage_out
 
  --viewports WxH [WxH ...]
                          Reference viewports (CSS px) to evaluate; each gets its own
                          status/ratio/display columns, and the overall status is the
                          worst case across them.
                          Default: 1280x720 1920x1080
                          Example: --viewports 1280x720 1440x900 1920x1080
 
  --max-css-px W H        Absolute clamp on the displayed animal size in CSS px, applied
                          on top of the viewport fractions below. Use 0 0 to disable.
                          Default: 1100 650
                          NOTE: the experiment code must enforce the same clamp.
 
  --max-w-frac F          Max animal bbox width as a fraction of viewport width.
                          Default: 0.85
  --max-h-frac F          Max animal bbox height as a fraction of viewport height.
                          Default: 0.90
                          (cap = min(frac * viewport, --max-css-px clamp); the animal is
                          scaled until the first of width/height hits its cap)
 
  --dpr-cap X             Required source pixels per CSS pixel at the displayed size.
                          Higher = stricter. 1.5 matches the 1-1.5x canvas cap
                          recommended to leave GPU headroom for the gaze model.
                          Default: 1.5
 
  --target-frac F         Evaluate at this fraction of the cap. 1.0 = animal fills the
                          cap (strictest). Use ~0.7-0.8 if area-based scaling will
                          display most animals smaller than the cap.
                          Default: 1.0
 
  --margin M              Width of the BORDERLINE band. An image whose resolution ratio
                          is within M below the requirement is BORDERLINE (it could flip
                          after a better cutout); worse than that is FAIL.
                          Default: 0.15
 
  --alpha-threshold T     Alpha fraction (0-1) above which a pixel counts as "animal"
                          when finding the bbox and area. Ignores faint halo pixels.
                          Keep identical for rough and final (Photoshop) passes.
                          Default: 0.25
 
  --halo-warn F           Warn when the share of semi-transparent pixels exceeds F.
                          Fur is naturally fuzzy, so this only flags outliers; judge
                          dark halos by eye on the mid-gray background.
                          Default: 0.30
 
  --no-save-crops         Do not write cropped PNGs to OUT/cropped/ (CSV only).
 
STATUS VALUES
  PASS        Enough source resolution at every viewport tested.
  BORDERLINE  Slightly short at one or more viewports; recheck after Photoshop.
  FAIL        Clearly too low-resolution at one or more viewports (or empty mask).
 
WARNINGS (appear in the 'warnings' column; they do not change the status)
  no alpha channel        Background not removed.
  touches photo edge      Possible cropped limb/tail/ear; check the original by eye.
  semi-transparent edge   Fuzzy edge share above --halo-warn.
  very low fill ratio     Fill < 0.25: long tail/limbs, or stray pixels in the mask.
 
CSV COLUMNS
  file, status, warnings, photo_w, photo_h, bbox_w, bbox_h, bbox_aspect, area_px,
  sqrt_area, fill_ratio, semi_transparent_frac, then for each viewport:
  display_<WxH> (displayed bbox in CSS px), ratio_<WxH> (>=1 is enough resolution),
  status_<WxH>.

Some details:
    Clamp:
        The display cap is min(85%/90% of viewport, --max-css-px), with a default of 1100×650 CSS px.
        With the clamp on, the 1280×720 and 1920×1080 caps come out nearly identical (1088×648 vs. 1100×650), which is the point of clamping.
    Multiple viewports in one run:
        The default is --viewports 1280x720 1920x1080, and you can add others, e.g. 1440x900 for a MacBook-style 16:10 screen.
    Per-viewport columns in the CSV:
        Each viewport gets display size, resolution ratio, and status.
        The overall status column is the worst case across viewports, and the terminal output shows counts per viewport and overall.
"""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ORDER = {"PASS": 0, "BORDERLINE": 1, "FAIL": 2}


def parse_vp(s):
    w, h = s.lower().split("x")
    return int(w), int(h)


def caps(vp, a):
    cw, ch = a.max_w_frac * vp[0], a.max_h_frac * vp[1]
    if a.max_css_px[0] > 0:
        cw = min(cw, a.max_css_px[0])
    if a.max_css_px[1] > 0:
        ch = min(ch, a.max_css_px[1])
    return cw, ch


def analyze(path, a):
    im = Image.open(path)
    no_alpha = im.mode != "RGBA"
    if no_alpha:
        im = im.convert("RGBA")
    alpha = np.asarray(im)[..., 3]
    H, W = alpha.shape

    mask = alpha > a.alpha_threshold * 255
    if not mask.any():
        return dict(file=path.name, status="FAIL", warnings="empty mask"), None

    rows = np.where(mask.any(axis=1))[0]
    cols = np.where(mask.any(axis=0))[0]
    y0, y1, x0, x1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    bw, bh = int(x1 - x0), int(y1 - y0)

    crop_alpha = alpha[y0:y1, x0:x1]
    area = int(mask[y0:y1, x0:x1].sum())
    fill = area / (bw * bh)
    semi = float(((crop_alpha > 0) & (crop_alpha < 255)).sum() / max(1, (crop_alpha > 0).sum()))

    row = dict(
        file=path.name, photo_w=W, photo_h=H, bbox_w=bw, bbox_h=bh,
        bbox_aspect=round(bw / bh, 3), area_px=area,
        sqrt_area=round(float(np.sqrt(area)), 1),
        fill_ratio=round(fill, 3), semi_transparent_frac=round(semi, 3),
    )

    worst = "PASS"
    for vp in a.viewports:
        tag = f"{vp[0]}x{vp[1]}"
        cw, ch = caps(vp, a)
        s_fit = min(cw / bw, ch / bh)           # CSS px per source px at the cap
        s_target = s_fit * a.target_frac
        ratio = (1.0 / s_target) / a.dpr_cap    # >= 1 means enough resolution
        if ratio >= 1.0:
            st = "PASS"
        elif ratio >= 1.0 - a.margin:
            st = "BORDERLINE"
        else:
            st = "FAIL"
        row[f"display_{tag}"] = f"{round(bw * s_target)}x{round(bh * s_target)}"
        row[f"ratio_{tag}"] = round(ratio, 2)
        row[f"status_{tag}"] = st
        if ORDER[st] > ORDER[worst]:
            worst = st

    warnings = []
    if no_alpha:
        warnings.append("no alpha channel (background not removed?)")
    if x0 == 0 or y0 == 0 or x1 == W or y1 == H:
        warnings.append("animal touches photo edge (possible cropped body part)")
    if semi > a.halo_warn:
        warnings.append(f"semi-transparent edge {semi:.0%}")
    if fill < 0.25:
        warnings.append("very low fill ratio (long tail/limbs or stray pixels?)")

    row["status"] = worst
    row["warnings"] = "; ".join(warnings)
    return row, im.crop((int(x0), int(y0), int(x1), int(y1)))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, default=Path("triage_out"))
    p.add_argument("--viewports", nargs="+", type=parse_vp, default=[(1280, 720), (1920, 1080)],
                   metavar="WxH", help="reference viewports to evaluate (default 1280x720 1920x1080)")
    p.add_argument("--max-css-px", type=int, nargs=2, default=[1100, 650], metavar=("W", "H"),
                   help="absolute clamp on display size in CSS px (0 0 disables)")
    p.add_argument("--max-w-frac", type=float, default=0.85)
    p.add_argument("--max-h-frac", type=float, default=0.90)
    p.add_argument("--dpr-cap", type=float, default=1.5, help="required source px per CSS px")
    p.add_argument("--target-frac", type=float, default=1.0,
                   help="evaluate at this fraction of the cap (1.0 = fill the cap)")
    p.add_argument("--alpha-threshold", type=float, default=0.25,
                   help="alpha fraction (0-1) above which a pixel counts as animal")
    p.add_argument("--margin", type=float, default=0.15, help="borderline band below the requirement")
    p.add_argument("--halo-warn", type=float, default=0.30,
                   help="warn if semi-transparent share exceeds this (fur is naturally fuzzy)")
    p.add_argument("--no-save-crops", action="store_true")
    a = p.parse_args()

    files = sorted(f for f in a.folder.iterdir() if f.suffix.lower() == ".png")
    if not files:
        sys.exit(f"No PNGs found in {a.folder}")
    a.out.mkdir(parents=True, exist_ok=True)
    crop_dir = a.out / "cropped"
    if not a.no_save_crops:
        crop_dir.mkdir(exist_ok=True)

    tags = [f"{w}x{h}" for w, h in a.viewports]
    print("Caps (CSS px): " + ", ".join(
        f"{t} -> {round(caps(vp, a)[0])}x{round(caps(vp, a)[1])}" for t, vp in zip(tags, a.viewports)))
    print(f"Requirement: {a.dpr_cap} source px per CSS px at {a.target_frac:.0%} of cap\n")

    rows = []
    for f in files:
        try:
            row, crop = analyze(f, a)
        except Exception as e:
            row, crop = dict(file=f.name, status="FAIL", warnings=f"error: {e}"), None
        rows.append(row)
        if crop is not None and not a.no_save_crops:
            crop.save(crop_dir / f.name)
        per = " ".join(f"{t}:{row.get(f'status_{t}', '-')[:4]}" for t in tags)
        print(f"{row['status']:<10} {f.name:<30} [{per}] {row.get('warnings', '')}")

    fields = (["file", "status", "warnings", "photo_w", "photo_h", "bbox_w", "bbox_h", "bbox_aspect",
               "area_px", "sqrt_area", "fill_ratio", "semi_transparent_frac"]
              + [f"{k}_{t}" for t in tags for k in ("display", "ratio", "status")])
    with open(a.out / "triage.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})

    print(f"\n{len(rows)} images, overall (worst viewport): "
          + str({s: sum(r['status'] == s for r in rows) for s in ORDER}))
    for t in tags:
        print(f"  {t}: " + str({s: sum(r.get(f'status_{t}') == s for r in rows) for s in ORDER}))
    print(f"CSV: {a.out / 'triage.csv'}")


if __name__ == "__main__":
    main()
