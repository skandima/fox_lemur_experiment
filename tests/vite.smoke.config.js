import { fileURLToPath } from "node:url";
import base from "../vite.config.js";

const stub = (name) => fileURLToPath(new URL(`./stubs/${name}`, import.meta.url));

// The real build, with Firebase swapped for stubs and output kept out of dist/.
export default {
  ...base,
  root: fileURLToPath(new URL("..", import.meta.url)),
  resolve: {
    alias: [
      { find: /^\.\/firebase\.js$/, replacement: stub("firebase.js") },
      { find: /^firebase\/firestore$/, replacement: stub("firestore.js") },
    ],
  },
  build: { outDir: "dist-smoke", emptyOutDir: true },
  logLevel: "warn",
};
