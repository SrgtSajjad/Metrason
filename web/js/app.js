import { PyodideClient } from "./pyodide-client.js";
import { BoardRenderer } from "./renderer.js";
import { ThemeManager } from "./themes.js";

const el = (id) => document.getElementById(id);

const canvas = el("boardCanvas");
const canvasScroll = el("canvasScroll");
const statusBadge = el("statusBadge");
const loadingOverlay = el("loadingOverlay");
const loadingText = el("loadingText");
const alertBanner = el("alertBanner");
const telemetryBar = el("telemetryBar");

const modeSelect = el("modeSelect");
const themeSelect = el("themeSelect");
const rulesToggleBtn = el("rulesToggleBtn");
const rulesModal = el("rulesModal");
const rulesCloseBtn = el("rulesCloseBtn");
const rulesGotItBtn = el("rulesGotItBtn");
const rulesNcaps = el("rulesNcaps");
const rulesSpan = el("rulesSpan");
const rulesActiveSummary = el("rulesActiveSummary");
const configToggleBtn = el("configToggleBtn");
const configDrawer = el("configDrawer");
const newGameBtn = el("newGameBtn");
const applyConfigBtn = el("applyConfigBtn");
const attachCapBtn = el("attachCapBtn");

const spanInput = el("spanInput");
const ncapsInput = el("ncapsInput");
const spawnSelect = el("spawnSelect");
const winnerRuleSelect = el("winnerRuleSelect");
const seedInput = el("seedInput");
const noCapGroundCheck = el("noCapGroundCheck");

const hvaiControls = el("hvaiControls");
const aivaiControls = el("aivaiControls");
const humanColorSelect = el("humanColorSelect");
const hvaiAgentSelect = el("hvaiAgentSelect");
const depthSelect = el("depthSelect");
const timeBudgetInput = el("timeBudgetInput");
const orangeAgentSelect = el("orangeAgentSelect");
const roseAgentSelect = el("roseAgentSelect");
const playPauseBtn = el("playPauseBtn");
const stepBtn = el("stepBtn");
const delayInput = el("delayInput");

const orangeChip = el("orangeChip");
const roseChip = el("roseChip");
const orangeCaps = el("orangeCaps");
const roseCaps = el("roseCaps");
const orangeReserve = el("orangeReserve");
const roseReserve = el("roseReserve");

const themeManager = new ThemeManager();
const renderer = new BoardRenderer(canvas);
const client = new PyodideClient();

let state = null;
let ready = false;
let busy = false;
let aiPlaying = false;
let aiTimer = null;
let attachCapMode = false;
let humanColor = 0;
let gameEpoch = 0;

function readConfig() {
  const filters = [];
  if (noCapGroundCheck.checked) filters.push("no_cap_on_ground");
  const rawSeed = seedInput.value.trim();
  const seed = rawSeed === "" ? Math.floor(Math.random() * 1000000) : Number.parseInt(rawSeed, 10);
  return {
    config: {
      span: Number.parseInt(spanInput.value, 10) || 15,
      ncaps: Number.parseInt(ncapsInput.value, 10) || 3,
      cap_spawn: spawnSelect.value,
      winner_rule: winnerRuleSelect.value,
      move_filters: filters,
    },
    seed,
  };
}

function isHumanTurn() {
  if (!state || state.status !== "ONGOING") return false;
  if (modeSelect.value === "hvh") return true;
  if (modeSelect.value === "hvai") return state.turn === humanColor;
  return false;
}

function stopAiLoop() {
  aiPlaying = false;
  playPauseBtn.textContent = "Play";
  if (aiTimer !== null) {
    clearTimeout(aiTimer);
    aiTimer = null;
  }
}

function updateModeVisibility() {
  const mode = modeSelect.value;
  hvaiControls.classList.toggle("hidden", mode !== "hvai");
  aivaiControls.classList.toggle("hidden", mode !== "aivai");
  if (mode !== "aivai") stopAiLoop();
}

function playerName(idx) {
  const labels = themeManager.active && themeManager.active.labels;
  if (idx === 0) return (labels && labels.player0) || "Orange";
  return (labels && labels.player1) || "Rose";
}

function syncThemeLabels() {
  const p0 = playerName(0);
  const p1 = playerName(1);
  const oStrong = orangeChip.querySelector("strong");
  const rStrong = roseChip.querySelector("strong");
  if (oStrong) oStrong.textContent = p0;
  if (rStrong) rStrong.textContent = p1;
  document.querySelectorAll("[data-p0-name]").forEach((node) => { node.textContent = p0; });
  document.querySelectorAll("[data-p1-name]").forEach((node) => { node.textContent = p1; });
  syncThemeSprites();
}

function syncThemeSprites() {
  const assets = (themeManager.active && themeManager.active.assets) || {};
  const map = {
    brick0: assets.brickOrange,
    brick1: assets.brickRose,
    capFree: assets.capSprite,
    cap0: assets.capSpriteOrange || assets.capSprite,
    cap1: assets.capSpriteRose || assets.capSprite,
  };
  document.querySelectorAll("[data-sprite]").forEach((img) => {
    const key = img.getAttribute("data-sprite");
    const src = map[key];
    if (src && img.getAttribute("src") !== src) {
      img.setAttribute("src", src);
    }
  });
}

function centerBoardOnMobile() {
  if (!canvasScroll) return;
  if (canvasScroll.scrollWidth > canvasScroll.clientWidth) {
    canvasScroll.scrollLeft = Math.round((canvasScroll.scrollWidth - canvasScroll.clientWidth) / 2);
  }
}

function syncRulesSummary() {
  const span = state ? state.span : (Number.parseInt(spanInput.value, 10) || 15);
  const ncaps = state ? state.ncaps : (Number.parseInt(ncapsInput.value, 10) || 3);
  const cfg = state ? state.config : readConfig().config;
  if (rulesSpan) rulesSpan.textContent = String(span);
  if (rulesNcaps) rulesNcaps.textContent = String(ncaps);
  if (rulesActiveSummary) {
    const filters = cfg.move_filters && cfg.move_filters.length ? cfg.move_filters.join(", ") : "none";
    rulesActiveSummary.textContent =
      `Current setup: span ${span}, ${ncaps} caps, spawn ${cfg.cap_spawn}, winner ${cfg.winner_rule}, filters: ${filters}`;
  }
}

function openRulesModal() {
  syncThemeLabels();
  syncRulesSummary();
  rulesModal.classList.remove("hidden");
  rulesCloseBtn.focus();
}

function closeRulesModal() {
  rulesModal.classList.add("hidden");
}

function syncUI() {
  if (!state) return;
  syncThemeLabels();
  syncRulesSummary();
  const p0 = playerName(0);
  const p1 = playerName(1);
  const ncaps = state.ncaps;
  orangeCaps.textContent = `Caps: ${state.caps_owned[0]}/${ncaps}`;
  roseCaps.textContent = `Caps: ${state.caps_owned[1]}/${ncaps}`;
  orangeReserve.textContent = `Reserve: ${state.reserve[0]}`;
  roseReserve.textContent = `Reserve: ${state.reserve[1]}`;

  orangeChip.classList.toggle("active", state.status === "ONGOING" && state.turn === 0);
  roseChip.classList.toggle("active", state.status === "ONGOING" && state.turn === 1);

  const canHuman = isHumanTurn() && !busy;
  const hasAttachMove = state.legal_actions.some(
    (a) => a.action_type === "PLACE_BRICK_WITH_CAP"
  );
  const canAttach = canHuman && hasAttachMove;
  if (!canAttach) attachCapMode = false;
  attachCapBtn.disabled = !canAttach;
  attachCapBtn.classList.toggle("active", attachCapMode);
  if (canHuman && state.reserve[state.turn] > 0 && !hasAttachMove) {
    attachCapBtn.title = "No legal slot available for a reserve cap right now (row >= 1 required if 'No caps on ground row' is enabled).";
  } else {
    attachCapBtn.title = "Toggle placing a brick together with a cap from your reserve";
  }

  // Status badge & banner
  alertBanner.className = "banner hidden";
  if (state.status === "WIN_ORANGE") {
    statusBadge.textContent = `${p0} Wins!`;
    alertBanner.className = "banner win-orange";
    alertBanner.textContent = `${p0} wins! (${state.end_reason}, ${state.ply} plies)`;
  } else if (state.status === "WIN_ROSE") {
    statusBadge.textContent = `${p1} Wins!`;
    alertBanner.className = "banner win-rose";
    alertBanner.textContent = `${p1} wins! (${state.end_reason}, ${state.ply} plies)`;
  } else if (state.status === "DRAW") {
    statusBadge.textContent = "Draw";
    alertBanner.className = "banner";
    alertBanner.textContent = `Draw! (${state.end_reason}, ${state.ply} plies)`;
  } else {
    const turnName = state.turn === 0 ? p0 : p1;
    statusBadge.textContent = busy ? `${turnName} thinking...` : `${turnName}'s turn · Ply ${state.ply}`;
    if (state.must_retrieve_cap) {
      alertBanner.className = "banner";
      alertBanner.textContent = `No legal brick moves for ${turnName}! Click one of ${turnName}'s placed caps to retrieve it.`;
    }
  }

  renderer.setState(state, { attachCapMode, humanCanAct: canHuman });
}

function formatAction(act) {
  if (!act) return "—";
  if (act.action_type === "PLACE_BRICK") return `brick(${act.row}, ${act.col})`;
  if (act.action_type === "PLACE_BRICK_WITH_CAP") return `brick+cap(${act.row}, ${act.col})`;
  return `retrieve(cap=${act.cap_id})`;
}

async function startNewGame() {
  if (!ready) return;
  stopAiLoop();
  gameEpoch++;
  busy = false;
  attachCapMode = false;

  if (modeSelect.value === "hvai") {
    humanColor = humanColorSelect.value === "random"
      ? (Math.random() < 0.5 ? 0 : 1)
      : Number.parseInt(humanColorSelect.value, 10);
  }

  const { config, seed } = readConfig();
  state = await client.newGame(config, seed);
  const filterLabel = config.move_filters.length ? ` · filters=${config.move_filters.join(",")}` : "";
  telemetryBar.textContent =
    `New game · span=${config.span}, ncaps=${config.ncaps}, spawn=${config.cap_spawn}, seed=${seed}${filterLabel}` +
    (modeSelect.value === "hvai" ? ` · You play ${humanColor === 0 ? "Orange" : "Rose"}` : "");
  syncUI();
  centerBoardOnMobile();

  if (modeSelect.value === "hvai" && state.turn !== humanColor) {
    await triggerAiTurn();
  }
}

async function triggerAiTurn() {
  if (!ready || busy || !state || state.status !== "ONGOING") return;
  const epoch = gameEpoch;
  busy = true;
  syncUI();

  const agentSpec = modeSelect.value === "hvai"
    ? hvaiAgentSelect.value
    : (state.turn === 0 ? orangeAgentSelect.value : roseAgentSelect.value);
  const depth = Number.parseInt(depthSelect.value, 10) || 3;
  const timeLimitMs = Number.parseFloat(timeBudgetInput.value) || 400;

  try {
    const res = await client.aiMove({
      agentSpec,
      depth,
      timeLimitMs,
      seed: (state.seed || 0) + state.ply * 31 + 7,
    });
    if (epoch !== gameEpoch) return;
    state = res.state;
    const st = res.stats;
    telemetryBar.textContent =
      `Ply ${state.ply}: ${st.agent} → ${formatAction(res.action)} | ` +
      `d=${st.depth} | nodes=${st.nodes} | score=${st.score >= 0 ? "+" : ""}${st.score} | ${st.elapsed_ms}ms`;
  } catch (err) {
    telemetryBar.textContent = `AI error: ${err.message}`;
    stopAiLoop();
  } finally {
    busy = false;
    syncUI();
  }

  if (epoch === gameEpoch && state.status === "ONGOING" && modeSelect.value === "aivai" && aiPlaying) {
    const delay = Number.parseInt(delayInput.value, 10) || 0;
    aiTimer = setTimeout(() => {
      aiTimer = null;
      triggerAiTurn();
    }, delay);
  } else if (state.status !== "ONGOING") {
    stopAiLoop();
  }
}

canvas.addEventListener("mousemove", (evt) => {
  if (!isHumanTurn() || busy) {
    renderer.setHover(null);
    return;
  }
  const hit = renderer.hitTest(evt.clientX, evt.clientY);
  renderer.setHover(hit);
});

canvas.addEventListener("mouseleave", () => renderer.setHover(null));

canvas.addEventListener("click", async (evt) => {
  if (!ready || busy || !isHumanTurn()) return;
  const hit = renderer.hitTest(evt.clientX, evt.clientY);
  if (!hit) return;

  const action =
    hit.type === "cap"
      ? { action_type: "RETRIEVE_CAP", cap_id: hit.cap_id }
      : {
          action_type: attachCapMode ? "PLACE_BRICK_WITH_CAP" : "PLACE_BRICK",
          row: hit.row,
          col: hit.col,
        };

  const epoch = gameEpoch;
  busy = true;
  attachCapMode = false;
  renderer.setHover(null);
  syncUI();

  try {
    state = await client.applyAction(action);
    telemetryBar.textContent = `Ply ${state.ply}: Human → ${formatAction(action)}`;
  } catch (err) {
    telemetryBar.textContent = `Move error: ${err.message}`;
  } finally {
    busy = false;
    syncUI();
  }

  if (epoch === gameEpoch && modeSelect.value === "hvai" && state.status === "ONGOING" && state.turn !== humanColor) {
    await triggerAiTurn();
  }
});

attachCapBtn.addEventListener("click", () => {
  if (attachCapBtn.disabled) return;
  attachCapMode = !attachCapMode;
  syncUI();
});

modeSelect.addEventListener("change", () => {
  updateModeVisibility();
  startNewGame();
});

themeSelect.addEventListener("change", () => {
  const theme = themeManager.apply(themeSelect.value);
  if (theme) {
    renderer.setTheme(theme);
    syncUI();
  }
});

rulesToggleBtn.addEventListener("click", openRulesModal);
rulesCloseBtn.addEventListener("click", closeRulesModal);
rulesGotItBtn.addEventListener("click", closeRulesModal);
rulesModal.addEventListener("click", (evt) => {
  if (evt.target === rulesModal) closeRulesModal();
});

configToggleBtn.addEventListener("click", () => configDrawer.classList.toggle("hidden"));
newGameBtn.addEventListener("click", startNewGame);
applyConfigBtn.addEventListener("click", () => {
  configDrawer.classList.add("hidden");
  startNewGame();
});
humanColorSelect.addEventListener("change", startNewGame);

playPauseBtn.addEventListener("click", () => {
  if (modeSelect.value !== "aivai" || !state || state.status !== "ONGOING") return;
  if (aiPlaying) {
    stopAiLoop();
  } else {
    aiPlaying = true;
    playPauseBtn.textContent = "Pause";
    triggerAiTurn();
  }
});

stepBtn.addEventListener("click", () => {
  if (modeSelect.value !== "aivai" || busy || !state || state.status !== "ONGOING") return;
  stopAiLoop();
  triggerAiTurn();
});

window.addEventListener("keydown", (evt) => {
  if (evt.key === "Escape" && !rulesModal.classList.contains("hidden")) {
    closeRulesModal();
    return;
  }
  if (evt.target.tagName === "INPUT" || evt.target.tagName === "SELECT") return;
  if (evt.key === "?") {
    if (rulesModal.classList.contains("hidden")) {
      openRulesModal();
    } else {
      closeRulesModal();
    }
  } else if (evt.key === "c" || evt.key === "C") {
    if (!attachCapBtn.disabled) {
      attachCapMode = !attachCapMode;
      syncUI();
    }
  } else if (evt.key === "r" || evt.key === "R") {
    startNewGame();
  }
});

async function boot() {
  await themeManager.load("themes.json");
  themeManager.populateSelect(themeSelect);
  renderer.setTheme(themeManager.active);
  syncThemeLabels();
  updateModeVisibility();

  try {
    await client.init((msg) => {
      loadingText.textContent = msg;
    });
    ready = true;
    loadingOverlay.classList.add("hidden");
    await startNewGame();
  } catch (err) {
    loadingText.textContent = `Failed to initialize: ${err.message}`;
    statusBadge.textContent = "Error";
  }
}

boot();
