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
