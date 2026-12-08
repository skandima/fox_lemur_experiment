import { initJsPsych } from "jspsych";
import jsPsychHtmlKeyboardResponse from "@jspsych/plugin-html-keyboard-response";
import jsPsychFullscreen from "@jspsych/plugin-fullscreen";
import jsPsychExtensionSaccade from "@saccadejs/extension";
import jsPsychSaccadePreview from "@saccadejs/plugin-preview";
import jsPsychSaccadeTimeSync from "@saccadejs/plugin-time-sync";
import jsPsychSaccadeCalibrate from "@saccadejs/plugin-calibrate";
import jsPsychSaccadeValidate from "@saccadejs/plugin-validate";
import { doc, runTransaction } from "firebase/firestore";
import { db, saveToFirebase } from "./firebase.js";

import "jspsych/css/jspsych.css";
import "./styles.css";

// Self-hosted saccade.js runtime files (copied into dist/ by vite.config.js).
// Absolute URLs, because some are loaded via import() from inside the bundle,
// which would otherwise resolve relative to the bundle rather than the page.
function saccadeAssets() {
  const url = (p) => new URL(`saccade/${p}`, document.baseURI).href;
  return {
    modelUrl: url("eye_embedding.onnx"),
    ortWasmUrl: url("ort/"),
    mediapipeWasmUrl: url("mediapipe"),
    faceLandmarkerUrl: url("face_landmarker.task"),
  };
}

// Gaze smoothing happens in two places, tuned separately:
// - smoothingFrames: saccade.js averages this many camera frames into each
//   prediction. Affects the saved gaze data too. Higher = steadier but laggier
//   (each extra frame adds ~20 ms of lag at 25 fps)
// - easeMs: the sharp window glides toward each new prediction on every
//   screen refresh, so it moves fluidly between the ~25 Hz predictions and
//   absorbs jitter. This is display only and never touches saved data. It's the time
//   constant of the glide: higher = smoother but laggier, 0 = jump instantly
const gazeSettings = {
  smoothingFrames: 2,
  easeMs: 20,
};

const jsPsych = initJsPsych({
  extensions: [{ type: jsPsychExtensionSaccade, params: { smoothing_frames: gazeSettings.smoothingFrames, assets: saccadeAssets() } }],
  on_data_update: function(data) {
    if (data.image) {
      saveToFirebase({
        image: data.image,
        category: data.category,
        condition: data.condition,
        response: data.response,
        correct: data.correct,
        rt: data.rt,
        block: data.block,
        gaze: data.saccade_data || [],
        stimulus_rect: (data.saccade_targets && data.saccade_targets['#stimulus-container']) || null,
        swap_keys: data.swap_keys,
        timestamp: new Date().toISOString()
      });
    }
  }
});

function followGaze(container) {
  let target = null; // latest prediction, viewport px
  let pos = null;    // where the window is drawn, viewport px
  let last = null;   // previous animation frame time
  let raf = null;

  const stopUpdates = jsPsych.extensions.saccade.onGazeUpdate((g) => {
    target = { x: g.x, y: g.y };
  });

  const draw = (now) => {
    raf = requestAnimationFrame(draw);
    if (!target) return;
    if (!pos || gazeSettings.easeMs <= 0) {
      pos = { ...target };
    } else {
      // Fraction of the remaining distance to cover this frame. Time-based so
      // the glide feels the same on 60 Hz and 120 Hz displays.
      const k = 1 - Math.exp(-(now - last) / gazeSettings.easeMs);
      pos.x += (target.x - pos.x) * k;
      pos.y += (target.y - pos.y) * k;
    }
    last = now;
    const rect = container.getBoundingClientRect();
    container.style.setProperty('--gx', ((pos.x - rect.left) / rect.width * 100).toFixed(1) + '%');
    container.style.setProperty('--gy', ((pos.y - rect.top) / rect.height * 100).toFixed(1) + '%');
  };
  raf = requestAnimationFrame(draw);

  return () => {
    stopUpdates();
    cancelAnimationFrame(raf);
  };
}

// Condition images
const CONDITIONS = {
  between: {
    label: "between",
    classA: "fox",
    classB: "lemur",
    imagesA: [
      "images/processed/fox_images/fennec/fennec_01.png",
      "images/processed/fox_images/fennec/fennec_04.png",
      "images/processed/fox_images/fennec/fennec_07.png",
      "images/processed/fox_images/fennec/fennec_09.png",
      "images/processed/fox_images/fennec/fennec_11.png",
      "images/processed/fox_images/fennec/fennec_13.png",
      "images/processed/fox_images/fennec/fennec_15.png",
      "images/processed/fox_images/fennec/fennec_16.png",
    ],
    imagesB: [
      "images/processed/lemur_images/ring_tailed/ringtailed_01.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_02.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_04.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_06.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_09.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_11.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_14.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_15.png",
    ],
    keyA: "f",
    keyB: "l",
    prompt: "<p>Fox = F &nbsp;&nbsp; Lemur = L</p>"
  },
  within_fox: {
    label: "within_fox",
    classA: "fennec",
    classB: "gray_fox",
    imagesA: [
      "images/processed/fox_images/fennec/fennec_01.png",
      "images/processed/fox_images/fennec/fennec_04.png",
      "images/processed/fox_images/fennec/fennec_07.png",
      "images/processed/fox_images/fennec/fennec_09.png",
      "images/processed/fox_images/fennec/fennec_11.png",
      "images/processed/fox_images/fennec/fennec_13.png",
      "images/processed/fox_images/fennec/fennec_15.png",
      "images/processed/fox_images/fennec/fennec_16.png",
    ],
    imagesB: [
      "images/processed/fox_images/gray/gray_01.png",
      "images/processed/fox_images/gray/gray_04.png",
      "images/processed/fox_images/gray/gray_06.png",
      "images/processed/fox_images/gray/gray_07.png",
      "images/processed/fox_images/gray/gray_09.png",
      "images/processed/fox_images/gray/gray_11.png",
      "images/processed/fox_images/gray/gray_13.png",
      "images/processed/fox_images/gray/gray_16.png",
    ],
    keyA: "f",
    keyB: "l",
    prompt: "<p>Fennec Fox = F &nbsp;&nbsp; Gray Fox = L</p>"
  },
  within_lemur: {
    label: "within_lemur",
    classA: "ring_tailed",
    classB: "ruffed",
    imagesA: [
      "images/processed/lemur_images/ring_tailed/ringtailed_01.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_02.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_04.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_06.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_09.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_11.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_14.png",
      "images/processed/lemur_images/ring_tailed/ringtailed_15.png",
    ],
    imagesB: [
      "images/processed/lemur_images/ruffed/ruffed_01.png",
      "images/processed/lemur_images/ruffed/ruffed_02.png",
      "images/processed/lemur_images/ruffed/ruffed_04.png",
      "images/processed/lemur_images/ruffed/ruffed_05.png",
      "images/processed/lemur_images/ruffed/ruffed_07.png",
      "images/processed/lemur_images/ruffed/ruffed_09.png",
      "images/processed/lemur_images/ruffed/ruffed_11.png",
      "images/processed/lemur_images/ruffed/ruffed_15.png",
    ],
    keyA: "f",
    keyB: "l",
    prompt: "<p>Ring-tailed Lemur = F &nbsp;&nbsp; Ruffed Lemur = L</p>"
  }
};

const MAX_BLOCKS = 1;

// Read condition counts from Firebase, assign to least-filled condition, increment atomically
async function assignConditionBalanced() {
  const countsRef = doc(db, 'meta', 'condition_counts');
  return runTransaction(db, async (transaction) => {
    const snapshot = await transaction.get(countsRef);
    const counts = snapshot.exists()
      ? snapshot.data()
      : { between: 0, within_fox: 0, within_lemur: 0 };
    const minCount = Math.min(...Object.values(counts));
    const tied = Object.keys(counts).filter(k => counts[k] === minCount);
    const chosen = tied[Math.floor(Math.random() * tied.length)];
    transaction.set(countsRef, { ...counts, [chosen]: counts[chosen] + 1 });
    return chosen;
  });
}

async function runExperiment() {
  const conditionLabel = await assignConditionBalanced();
  const assignedCondition = CONDITIONS[conditionLabel];

  // Counterbalance: randomly swap which category maps to D vs K
  const swapKeys = Math.random() < 0.5;
  const keyA = swapKeys ? "k" : "d";
  const keyB = swapKeys ? "d" : "k";

  let accuracy = 0;

  function makeTrials(blockNum) {
    const makePair = (img, correctKey, category) => {
      let stopGaze = null;

      const imageTrial = {
        type: jsPsychHtmlKeyboardResponse,
        stimulus: `
          <div class="stimulus-wrapper" id="stimulus-container">
            <img class="blurred-layer" src="${img}">
            <img class="sharp-layer" src="${img}">
          </div>
          <p class="key-prompt">D &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; K</p>
        `,
        choices: ["d", "k"],
        extensions: [{ type: jsPsychExtensionSaccade, params: { targets: ['#stimulus-container'] } }],
        data: { correct_key: correctKey, category, image: img, condition: assignedCondition.label, block: blockNum, swap_keys: swapKeys },
        on_load: function() {
          stopGaze = followGaze(document.getElementById('stimulus-container'));
        },
        on_finish: function(data) {
          if (stopGaze) stopGaze();
          data.correct = data.response === data.correct_key;
        }
      };

      const feedbackTrial = {
        type: jsPsychHtmlKeyboardResponse,
        stimulus: function() {
          const last = jsPsych.data.get().last(1).values()[0];
          return last && last.correct
            ? '<p class="feedback correct">✓</p>'
            : '<p class="feedback incorrect">✗</p>';
        },
        choices: "NO_KEYS",
        trial_duration: 600
      };

      return [imageTrial, feedbackTrial];
    };

    const pairs = [
      ...assignedCondition.imagesA.map(img => makePair(img, keyA, assignedCondition.classA)),
      ...assignedCondition.imagesB.map(img => makePair(img, keyB, assignedCondition.classB))
    ];
    return jsPsych.randomization.shuffle(pairs).flat();
  }

  function makeBlock(blockNum) {
    const blockStart = {
      type: jsPsychHtmlKeyboardResponse,
      stimulus: `<p>Block ${blockNum} of ${MAX_BLOCKS}</p><p>Press any key to start.</p>`,
      choices: "ALL_KEYS"
    };

    const blockEnd = {
      type: jsPsychHtmlKeyboardResponse,
      stimulus: function() {
        const allData = jsPsych.data.get().values();
        const blockData = allData.filter(d => d.block === blockNum && d.correct !== undefined);
        const correct = blockData.filter(d => d.correct).length;
        accuracy = blockData.length > 0 ? Math.round((correct / blockData.length) * 100) : 0;
        const done = accuracy >= 90 || blockNum >= MAX_BLOCKS;
        return done
          ? `<p>Block ${blockNum} complete! Accuracy: ${accuracy}%</p><p>Press any key to finish.</p>`
          : `<p>Block ${blockNum} complete! Accuracy: ${accuracy}%</p><p>Press any key for the next block.</p>`;
      },
      choices: "ALL_KEYS"
    };

    return {
      timeline: [blockStart, ...makeTrials(blockNum), blockEnd],
      conditional_function: () => blockNum === 1 || accuracy < 90
    };
  }

  const welcomeTrial = {
    type: jsPsychHtmlKeyboardResponse,
    stimulus: `
      <p>Welcome to the experiment!</p>
      <p>You will see images. Press <strong>D</strong> or <strong>K</strong> to classify each one.</p>
      <p>You will get feedback after each response.</p>
      <p>Press any key to begin.</p>
    `,
    choices: "ALL_KEYS"
  };

  const endTrial = {
    type: jsPsychHtmlKeyboardResponse,
    stimulus: `
      <p>You have completed the experiment. Thank you!</p>
      <p>Your data has been saved.</p>
    `,
    choices: "NO_KEYS"
  };

  const fullscreenTrial = {
    type: jsPsychFullscreen,
    fullscreen_mode: true
  };

  // Camera permission (SaccadePreview) must come before fullscreen —
  // any browser permission dialog forces an exit from fullscreen
  const fullTimeline = [
    { type: jsPsychSaccadePreview },
    fullscreenTrial,
    { type: jsPsychSaccadeTimeSync },
    { type: jsPsychSaccadeCalibrate },
    { type: jsPsychSaccadeValidate },
    welcomeTrial
  ];
  for (let b = 1; b <= MAX_BLOCKS; b++) {
    fullTimeline.push(makeBlock(b));
  }
  fullTimeline.push(endTrial);

  jsPsych.run(fullTimeline);
}

runExperiment();

// Dev-only tuning panel. import.meta.env.DEV is false in `npm run build`, so
// this import and the panel are left out of the production bundle entirely.
if (import.meta.env.DEV) {
  import("./dev/gaze-panel.js").then(({ mountGazePanel }) => mountGazePanel(jsPsych, gazeSettings));
}
