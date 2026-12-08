// Smoke test for the production build.
//
// Builds the site (Firebase stubbed out), serves it, and opens it in headless
// Chromium with a fake camera. Passes when saccade.js has loaded its model and
// WASM runtimes from our own origin and the camera preview screen is showing.
// Fails on any off-site request, any 4xx/5xx, or any uncaught page error.
//
//   npm run test:smoke
//
// First time only: npx playwright install chromium
import { fileURLToPath } from "node:url";
import { build, preview } from "vite";
import { chromium } from "playwright";

const configFile = fileURLToPath(new URL("./vite.smoke.config.js", import.meta.url));
const TIMEOUT_MS = 90_000;

// Each pattern must be fetched (status 200) for the test to pass.
const REQUIRED = {
  "eye model": /\/saccade\/eye_embedding\.onnx$/,
  "face landmarker": /\/saccade\/face_landmarker\.task$/,
  "ONNX Runtime wasm": /\/saccade\/ort\/[^/]+\.wasm$/,
  "MediaPipe wasm": /\/saccade\/mediapipe\/[^/]+\.wasm$/,
};
const PREVIEW_TEXT = "Position your head";

await build({ configFile });
const server = await preview({ configFile, preview: { port: 0 } });
const origin = new URL(server.resolvedUrls.local[0]).origin;

const browser = await chromium.launch({
  args: [
    "--use-fake-device-for-media-stream",
    "--use-fake-ui-for-media-stream",
    "--enable-unsafe-swiftshader",
  ],
});
const problems = [];
const seen = new Set();

try {
  const ctx = await browser.newContext({ permissions: ["camera"] });
  const page = await ctx.newPage();

  await page.route("**/*", (route) => {
    const url = route.request().url();
    if (new URL(url).origin !== origin) {
      problems.push(`off-site request: ${url}`);
      return route.abort();
    }
    return route.continue();
  });
  page.on("response", (res) => {
    if (res.status() >= 400) problems.push(`HTTP ${res.status()}: ${res.url()}`);
    for (const [name, re] of Object.entries(REQUIRED)) {
      if (res.status() === 200 && re.test(new URL(res.url()).pathname)) seen.add(name);
    }
  });
  page.on("pageerror", (err) => problems.push(`page error: ${err.message}`));

  await page.goto(origin + "/");

  const deadline = Date.now() + TIMEOUT_MS;
  let previewShown = false;
  while (Date.now() < deadline && problems.length === 0) {
    previewShown = (await page.locator("body").innerText()).includes(PREVIEW_TEXT);
    if (previewShown && seen.size === Object.keys(REQUIRED).length) break;
    await page.waitForTimeout(500);
  }

  for (const name of Object.keys(REQUIRED)) {
    if (!seen.has(name)) problems.push(`never loaded: ${name}`);
  }
  if (!previewShown) problems.push(`camera preview screen never appeared ("${PREVIEW_TEXT}")`);
} finally {
  await browser.close();
  await new Promise((resolve) => server.httpServer.close(resolve));
}

if (problems.length) {
  console.error("✗ smoke test failed:\n  " + problems.join("\n  "));
  process.exit(1);
}
console.log(`✓ smoke test passed: ${[...seen].join(", ")} loaded locally; preview screen shown`);
