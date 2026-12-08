import { defineConfig } from "vite";
import { viteStaticCopy } from "vite-plugin-static-copy";

// saccade.js fetches its model and WASM runtimes at init(). By default those
// come from jsDelivr / Google Storage; we copy them out of node_modules and
// serve them ourselves so the experiment has no third-party runtime requests.
// face_landmarker.task isn't on npm, so it lives in public/saccade/.
// The URLs are wired up in saccadeAssets() in experiment.js.
export default defineConfig({
  base: "./", // relative URLs so dist/ works from any subpath
  plugins: [
    viteStaticCopy({
      targets: [
        { src: "images/processed", dest: "images" },
        {
          src: "node_modules/@saccadejs/core/models/eye_embedding.onnx",
          dest: "saccade",
          rename: { stripBase: true },
        },
        {
          src: [
            "node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.*",
            "node_modules/onnxruntime-web/dist/ort.bundle.min.mjs",
          ],
          dest: "saccade/ort",
          rename: { stripBase: true },
        },
        { src: "node_modules/@mediapipe/tasks-vision/wasm/*", dest: "saccade/mediapipe", rename: { stripBase: true } },
      ],
    }),
  ],
});
