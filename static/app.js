"use strict";

const STEM_COLORS = {
  vocals: "#a78bfa",
  drums: "#fb7185",
  bass: "#fbbf24",
  other: "#34d399",
  instrumental: "#34d399",
  piano: "#38bdf8",
  guitar: "#ec4899",
};

const STEM_LABELS = {
  vocals: "Vocals",
  drums: "Drums",
  bass: "Bass",
  other: "Music",
  instrumental: "Instrumental",
  piano: "Piano",
  guitar: "Guitar",
};

const STEM_ORDER = ["vocals", "other", "instrumental", "drums", "bass", "piano", "guitar"];

const State = {
  player: null,
  jobs: [],
  pollTimers: {},
  activeJobId: null,
};

function $(id) {
  return document.getElementById(id);
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function fmtTime(t) {
  if (!isFinite(t) || t < 0) return "0:00";
  const m = Math.floor(t / 60);
  const s = Math.floor(t % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

function sortStems(stems) {
  const ranked = [...stems].sort((a, b) => {
    const ai = STEM_ORDER.indexOf(a);
    const bi = STEM_ORDER.indexOf(b);
    return (ai === -1 ? 99 : ai) - (bi === -1 ? 99 : bi);
  });
  return ranked;
}

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}${text ? `: ${text}` : ""}`);
  }
  return res.json();
}

let MODELS_BY_NAME = {};

function dots(filled, total = 5) {
  let html = "";
  for (let i = 0; i < total; i++) {
    html += `<span class="dot ${i < filled ? "on" : ""}"></span>`;
  }
  return html;
}

function renderModelInfo() {
  const sel = $("model");
  const m = MODELS_BY_NAME[sel.value];
  const box = $("model-info");
  if (!m) {
    box.innerHTML = "";
    return;
  }
  box.innerHTML = `
    <div class="model-info-row">
      <div class="model-info-meter">
        <span class="meter-label">Speed</span>
        <span class="meter-dots">${dots(m.speed)}</span>
      </div>
      <div class="model-info-meter">
        <span class="meter-label">Quality</span>
        <span class="meter-dots">${dots(m.quality)}</span>
      </div>
      <div class="model-info-stems">${m.stems} stems</div>
    </div>
    <div class="model-info-summary">${escapeHtml(m.summary)}</div>
    <div class="model-info-desc">${escapeHtml(m.description)}</div>
  `;
}

async function loadModels() {
  const data = await api("/api/models");
  const sel = $("model");
  sel.innerHTML = "";
  MODELS_BY_NAME = {};
  for (const m of data.models) {
    MODELS_BY_NAME[m.name] = m;
    const opt = document.createElement("option");
    opt.value = m.name;
    opt.textContent = m.name;
    sel.appendChild(opt);
  }
  sel.addEventListener("change", renderModelInfo);
  renderModelInfo();
}

function schedulePoll(jobId) {
  if (State.pollTimers[jobId]) return;
  State.pollTimers[jobId] = setInterval(async () => {
    try {
      const job = await api(`/api/jobs/${jobId}`);
      const idx = State.jobs.findIndex((j) => j.id === jobId);
      if (idx >= 0) State.jobs[idx] = job;
      else State.jobs.unshift(job);
      renderJobs();
      if (job.status === "done" || job.status === "error") {
        clearInterval(State.pollTimers[jobId]);
        delete State.pollTimers[jobId];
      }
    } catch (e) {
      console.error(e);
    }
  }, 1000);
}

async function refreshJobs() {
  const jobs = await api("/api/jobs");
  State.jobs = jobs;
  renderJobs();
  for (const j of jobs) {
    if (j.status === "running" || j.status === "pending") {
      schedulePoll(j.id);
    }
  }
}

function renderJobs() {
  const list = $("jobs-list");
  if (State.jobs.length === 0) {
    list.innerHTML = '<div class="empty">No separations yet — upload a track above.</div>';
    return;
  }
  list.innerHTML = "";
  for (const j of State.jobs) {
    const el = document.createElement("div");
    el.className = `job-item status-${j.status}`;
    if (j.status === "done") {
      el.innerHTML = `
        <div class="job-name">${escapeHtml(j.name)}</div>
        <div class="job-meta">${escapeHtml(j.model)} · ${j.stems.length} stems</div>
      `;
      el.addEventListener("click", () => loadJob(j));
    } else if (j.status === "error") {
      el.innerHTML = `
        <div class="job-name">${escapeHtml(j.name)}</div>
        <div class="job-error">Error: ${escapeHtml(j.message || "")}</div>
      `;
    } else {
      const pct = Math.max(0, Math.min(100, Math.round(j.progress || 0)));
      el.innerHTML = `
        <div class="job-name">${escapeHtml(j.name)}</div>
        <div class="job-meta">${escapeHtml(j.message || j.status)} · ${pct}%</div>
        <div class="progress-bar"><div class="progress-fill" style="width:${pct}%"></div></div>
      `;
    }
    list.appendChild(el);
  }
}

$("file").addEventListener("change", (e) => {
  const f = e.target.files[0];
  $("file-name").textContent = f ? f.name : "";
});

$("upload-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fileInput = $("file");
  const file = fileInput.files[0];
  if (!file) return;
  const model = $("model").value;
  const twoStems = $("two-stems").checked;
  const fd = new FormData();
  fd.append("file", file);
  fd.append("model", model);
  fd.append("two_stems", twoStems ? "true" : "false");
  const submitBtn = e.target.querySelector("button[type=submit]");
  submitBtn.disabled = true;
  submitBtn.textContent = "Uploading…";
  try {
    const res = await api("/api/jobs", { method: "POST", body: fd });
    fileInput.value = "";
    $("file-name").textContent = "";
    schedulePoll(res.job_id);
    refreshJobs();
  } catch (err) {
    alert(err.message);
  } finally {
    submitBtn.textContent = "Split";
    submitBtn.disabled = false;
  }
});

// ---- Player ----

class Player {
  constructor() {
    this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    this.buffers = {};
    this.gains = {};
    this.sources = {};
    this.startTime = 0;
    this.startOffset = 0;
    this.playing = false;
    this.duration = 0;
  }

  async load(jobId, stems) {
    this.stop();
    this.buffers = {};
    this.gains = {};
    this.duration = 0;

    await Promise.all(stems.map(async (s) => {
      const r = await fetch(`/api/jobs/${jobId}/stems/${s}`);
      const buf = await r.arrayBuffer();
      const audio = await this.ctx.decodeAudioData(buf);
      this.buffers[s] = audio;
      if (audio.duration > this.duration) this.duration = audio.duration;
    }));

    for (const s of stems) {
      const g = this.ctx.createGain();
      g.gain.value = 1;
      g.connect(this.ctx.destination);
      this.gains[s] = g;
    }
  }

  play() {
    if (this.playing || Object.keys(this.buffers).length === 0) return;
    if (this.ctx.state === "suspended") this.ctx.resume();
    if (this.startOffset >= this.duration) this.startOffset = 0;
    this.startTime = this.ctx.currentTime;
    for (const s in this.buffers) {
      const src = this.ctx.createBufferSource();
      src.buffer = this.buffers[s];
      src.connect(this.gains[s]);
      src.start(0, this.startOffset);
      this.sources[s] = src;
    }
    this.playing = true;
  }

  pause() {
    if (!this.playing) return;
    this.startOffset = this.startOffset + (this.ctx.currentTime - this.startTime);
    if (this.startOffset > this.duration) this.startOffset = this.duration;
    for (const s in this.sources) {
      try { this.sources[s].stop(); } catch (e) { /* already stopped */ }
    }
    this.sources = {};
    this.playing = false;
  }

  stop() {
    if (this.playing) {
      for (const s in this.sources) {
        try { this.sources[s].stop(); } catch (e) { /* already stopped */ }
      }
      this.sources = {};
      this.playing = false;
    }
    this.startOffset = 0;
  }

  seek(offset) {
    const wasPlaying = this.playing;
    if (this.playing) this.pause();
    this.startOffset = Math.max(0, Math.min(offset, this.duration));
    if (wasPlaying) this.play();
  }

  setVolume(stem, v) {
    if (this.gains[stem]) this.gains[stem].gain.value = v;
  }

  get currentTime() {
    if (this.playing) {
      const t = this.startOffset + (this.ctx.currentTime - this.startTime);
      return Math.min(t, this.duration);
    }
    return this.startOffset;
  }
}

function drawWaveform(canvas, audioBuffer, color) {
  const dpr = window.devicePixelRatio || 1;
  const cssW = canvas.clientWidth;
  const cssH = canvas.clientHeight;
  if (cssW === 0 || cssH === 0) return;
  canvas.width = cssW * dpr;
  canvas.height = cssH * dpr;
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, cssW, cssH);

  const ch0 = audioBuffer.getChannelData(0);
  const ch1 = audioBuffer.numberOfChannels > 1 ? audioBuffer.getChannelData(1) : null;
  const samplesPerPixel = Math.max(1, Math.floor(ch0.length / cssW));

  ctx.fillStyle = color;
  for (let x = 0; x < cssW; x++) {
    let max = 0;
    const start = x * samplesPerPixel;
    const end = Math.min(start + samplesPerPixel, ch0.length);
    for (let i = start; i < end; i++) {
      const v = ch1 ? Math.max(Math.abs(ch0[i]), Math.abs(ch1[i])) : Math.abs(ch0[i]);
      if (v > max) max = v;
    }
    const barH = Math.max(1, max * cssH * 0.92);
    ctx.fillRect(x, (cssH - barH) / 2, 1, barH);
  }
}

let rafId = null;
function startPlayheadLoop() {
  if (rafId) cancelAnimationFrame(rafId);
  const tick = () => {
    if (!State.player) return;
    const t = State.player.currentTime;
    const total = State.player.duration;
    const pct = total > 0 ? (t / total) * 100 : 0;
    document.querySelectorAll(".playhead").forEach((p) => {
      p.style.left = pct + "%";
    });
    $("current-time").textContent = fmtTime(t);
    $("total-time").textContent = fmtTime(total);
    if (State.player.playing && t >= total - 0.05) {
      State.player.pause();
      State.player.startOffset = 0;
      $("play-btn").textContent = "▶";
    }
    rafId = requestAnimationFrame(tick);
  };
  tick();
}

async function loadJob(job) {
  State.activeJobId = job.id;
  $("player").classList.remove("hidden");
  $("player-title").textContent = job.name;
  $("player-meta").textContent = `${job.model} · ${job.stems.length} stems`;

  const tracks = $("tracks");
  tracks.innerHTML = '<div class="loading">Loading stems…</div>';

  if (!State.player) State.player = new Player();
  const stems = sortStems(job.stems);
  await State.player.load(job.id, stems);

  tracks.innerHTML = "";
  for (const s of stems) {
    const color = STEM_COLORS[s] || "#94a3b8";
    const label = STEM_LABELS[s] || s;
    const row = document.createElement("div");
    row.className = "track";
    row.dataset.stem = s;
    row.dataset.color = color;
    row.style.setProperty("--track-color", color);
    row.innerHTML = `
      <div class="track-controls">
        <div class="track-label">${escapeHtml(label)}</div>
        <input type="range" class="vol-slider" min="0" max="1" step="0.01" value="1">
      </div>
      <div class="waveform-wrap">
        <canvas class="waveform"></canvas>
        <div class="playhead"></div>
      </div>
    `;
    tracks.appendChild(row);

    const canvas = row.querySelector(".waveform");
    requestAnimationFrame(() => drawWaveform(canvas, State.player.buffers[s], color));

    row.querySelector(".vol-slider").addEventListener("input", (e) => {
      State.player.setVolume(s, parseFloat(e.target.value));
    });

    const wrap = row.querySelector(".waveform-wrap");
    wrap.addEventListener("click", (e) => {
      const rect = wrap.getBoundingClientRect();
      const pct = (e.clientX - rect.left) / rect.width;
      State.player.seek(pct * State.player.duration);
    });
  }

  startPlayheadLoop();
  $("play-btn").textContent = "▶";
  $("player").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

$("play-btn").addEventListener("click", () => {
  if (!State.player) return;
  if (State.player.playing) {
    State.player.pause();
    $("play-btn").textContent = "▶";
  } else {
    State.player.play();
    $("play-btn").textContent = "⏸";
  }
});

$("rewind-btn").addEventListener("click", () => {
  if (!State.player) return;
  State.player.seek(0);
});

let resizeTimer = null;
window.addEventListener("resize", () => {
  if (resizeTimer) clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    document.querySelectorAll(".track").forEach((row) => {
      const s = row.dataset.stem;
      const canvas = row.querySelector(".waveform");
      if (State.player && State.player.buffers[s]) {
        drawWaveform(canvas, State.player.buffers[s], row.dataset.color);
      }
    });
  }, 100);
});

(async () => {
  try {
    await loadModels();
    await refreshJobs();
  } catch (e) {
    console.error(e);
  }
})();
