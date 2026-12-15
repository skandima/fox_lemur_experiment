# fox_lemur_experiment
## Development

```
cp .env.example .env.local   # then fill in the Firebase API key (never committed)
npm install
npm run dev          # local dev server; use this to quickly test based on local files
npm run build        # production build in dist/ (this folder is what gets deployed)
npm run preview      # serve dist/ locally; use this to test the actual dist/ bundle
```

## Smoke test

```
npx playwright install chromium   # first time only
npm run test:smoke
```

Builds the site with Firebase stubbed out (so it never touches real data), opens it in headless Chromium with a fake camera, and checks that saccade.js loads its model and WASM files from our own server, with no CDN requests, and reaches the camera preview screen.

## Gaze heatmaps

One heatmap per stimulus image, pooling every trial's gaze samples, drawn over the image as participants saw it. Output: `analysis/gaze_heatmaps/` (one PNG per image + `_contact_sheet.png`).

```
python3 -m venv .venv
.venv/bin/pip install -r scripts/requirements.txt
```

Download a service account key (Firebase console → Project settings → Service accounts → Generate new private key) and save it as `secrets/firebase-service-account.json`. It has full admin access to the database, so never commit or share it (`secrets/` is gitignored).

```
.venv/bin/python scripts/gaze_heatmaps.py --fetch                 # download fresh data, then plot
.venv/bin/python scripts/gaze_heatmaps.py --since 2026-12-01      # re-plot from the local copy, skipping old dev data
.venv/bin/python scripts/gaze_heatmaps.py --help                  # filters: condition, correct/incorrect, smoothing, ...
```

Downloaded data is cached in `data/responses.json` (gitignored: it's participant data).
