// Dev-only panel for tuning gaze smoothing live, without reloading (and so
// without recalibrating). Only loaded by `npm run dev`; see experiment.js.
// When you like the feel, copy the numbers into gazeSettings in experiment.js.

export function mountGazePanel(jsPsych, settings) {
  const panel = document.createElement("div");
  panel.innerHTML = `
    <style>
      #gaze-panel {
        position: fixed; top: 8px; right: 8px; z-index: 2147483647;
        padding: 10px 12px; border-radius: 8px;
        background: rgba(0, 0, 0, 0.75); color: #fff;
        font: 12px/1.4 ui-monospace, monospace; text-align: left;
        user-select: none;
      }
      #gaze-panel label { display: block; margin-top: 6px; }
      #gaze-panel input { width: 160px; vertical-align: middle; }
      #gaze-panel .rate { opacity: 0.7; margin-top: 6px; }
    </style>
    <div id="gaze-panel">
      <b>gaze tuning (dev only)</b>
      <label>smoothingFrames <span data-out="smoothingFrames"></span><br>
        <input type="range" min="1" max="10" step="1" data-key="smoothingFrames">
      </label>
      <label>easeMs <span data-out="easeMs"></span><br>
        <input type="range" min="0" max="150" step="5" data-key="easeMs">
      </label>
      <div class="rate">predictions: <span data-out="rate">–</span> Hz</div>
    </div>`;

  const apply = (key, value) => {
    settings[key] = value;
    panel.querySelector(`[data-out="${key}"]`).textContent = value;
    if (key === "smoothingFrames") {
      // Takes effect on the tracker immediately (null until the camera starts;
      // the initial value is passed to the extension in experiment.js anyway).
      jsPsych.extensions.saccade.getTracker()?.setSmoothingFrames(value);
    }
  };

  for (const input of panel.querySelectorAll("input")) {
    const key = input.dataset.key;
    input.value = settings[key];
    apply(key, settings[key]);
    input.addEventListener("input", () => apply(key, Number(input.value)));
    // Hand focus back so the D/K keys still reach the trial.
    input.addEventListener("change", () => input.blur());
  }

  // Live prediction rate, to see whether the tracker is keeping up.
  let count = 0;
  let subscribed = false;
  setInterval(() => {
    if (!subscribed && jsPsych.extensions.saccade.getTracker()) {
      jsPsych.extensions.saccade.onGazeUpdate(() => count++);
      subscribed = true;
    }
    if (subscribed) panel.querySelector('[data-out="rate"]').textContent = count;
    count = 0;
  }, 1000);

  // On <html>, not <body>: jsPsych owns <body> and redraws its contents.
  // Still visible in fullscreen, since fullscreen is entered on <html>.
  document.documentElement.appendChild(panel);
}
