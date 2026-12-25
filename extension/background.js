// Fetches the original image file and asks the local engine about it.
// The original file matters: it is the only place Content Credentials survive.
const ENGINE = "http://127.0.0.1:8756";
const cache = new Map(); // image address -> result, for this browser session
const waiting = [];
let running = 0;

function enqueue(job) {
  return new Promise((resolve) => {
    waiting.push({ job, resolve });
    pump();
  });
}

function pump() {
  while (running < 3 && waiting.length) {
    const { job, resolve } = waiting.pop(); // newest first: that is what is on screen now
    running++;
    job()
      .catch((e) => ({ error: String(e.message || e) }))
      .then((r) => {
        running--;
        resolve(r);
        pump();
      });
  }
}

async function ask(blob, source) {
  const form = new FormData();
  form.append("files", blob, "image");
  form.append("source", source);
  let res;
  try {
    res = await fetch(`${ENGINE}/scan`, { method: "POST", body: form, signal: AbortSignal.timeout(20000) });
  } catch {
    return { error: "engine-off" };
  }
  if (!res.ok) return { error: `engine answered ${res.status}` };
  const data = await res.json();
  return { ...data.results[0], ms: data.ms, engine: data.engine };
}

async function scanVoice(data) {
  const body = await (await fetch(data)).arrayBuffer();
  try {
    const res = await fetch(`${ENGINE}/scan-audio`, { method: "POST", body, signal: AbortSignal.timeout(20000) });
    return res.ok ? await res.json() : { error: `engine answered ${res.status}` };
  } catch {
    return { error: "engine-off" };
  }
}

async function scanText(text) {
  try {
    const res = await fetch(`${ENGINE}/scan-text`, { method: "POST", body: text.slice(0, 12000), signal: AbortSignal.timeout(20000) });
    return res.ok ? await res.json() : { error: `engine answered ${res.status}` };
  } catch {
    return { error: "engine-off" };
  }
}

async function scanImage(url) {
  if (cache.has(url)) return cache.get(url);
  const file = await fetch(url, { credentials: "omit", signal: AbortSignal.timeout(15000) });
  if (!file.ok) throw new Error(`image answered ${file.status}`);
  const blob = await file.blob();
  if (/svg|gif/.test(blob.type)) return { skip: true };
  const result = await ask(blob, "file");
  if (!result.error) {
    cache.set(url, result);
    if (cache.size > 800) cache.delete(cache.keys().next().value);
  }
  return result;
}

// For players that do not let the page read their frames: photograph the visible tab and cut the video out.
async function scanTab(windowId, rect, scale, source) {
  const shot = await fetch(await chrome.tabs.captureVisibleTab(windowId, { format: "png" }));
  const bmp = await createImageBitmap(
    await shot.blob(),
    Math.round(rect.x * scale), Math.round(rect.y * scale),
    Math.round(rect.w * scale), Math.round(rect.h * scale)
  );
  const c = new OffscreenCanvas(bmp.width, bmp.height);
  c.getContext("2d").drawImage(bmp, 0, 0);
  return ask(await c.convertToBlob({ type: "image/png" }), source);
}

// --- call check: one tab at a time, through a hidden page, because background scripts cannot hear sound ---
async function callState() {
  return (await chrome.storage.session.get({ call: null })).call;
}

async function callStart(stream, tab) {
  await callStop();
  await chrome.offscreen.createDocument({ url: "listen.html", reasons: ["USER_MEDIA"], justification: "Listen to a call for AI voices" });
  await chrome.storage.session.set({ call: tab });
  const r = await chrome.runtime.sendMessage({ type: "listen-start", stream, tab });
  if (r?.error) await callStop();
  return r;
}

async function callStop() {
  const tab = await callState();
  await chrome.storage.session.remove("call");
  if (await chrome.offscreen.hasDocument()) {
    await chrome.runtime.sendMessage({ type: "listen-stop" }).catch(() => {});
    await chrome.offscreen.closeDocument().catch(() => {});
  }
  if (tab != null) chrome.tabs.sendMessage(tab, { type: "call-news", note: null }).catch(() => {});
}

chrome.tabs.onRemoved.addListener(async (id) => id === (await callState()) && callStop());
// A new page in the same tab is no longer the call that people agreed to.
chrome.tabs.onUpdated.addListener(async (id, change) => change.status === "loading" && id === (await callState()) && callStop());

chrome.runtime.onMessage.addListener((m, sender, reply) => {
  if (m.type === "call-start") callStart(m.stream, m.tab).then(reply, (e) => reply({ error: String(e.message || e) }));
  else if (m.type === "call-stop") callStop().then(() => reply({}));
  else if (m.type === "call-state") callState().then((tab) => reply({ on: tab != null }));
  else if (m.type === "call-news") {
    chrome.tabs.sendMessage(m.tab, m).catch(() => {});
    return false;
  } else if (m.type === "image") enqueue(() => scanImage(m.url)).then(reply);
  else if (m.type === "frame") {
    enqueue(async () => ask(await (await fetch(m.data)).blob(), "video")).then(reply);
  } else if (m.type === "voice") {
    enqueue(() => scanVoice(m.data)).then(reply);
  } else if (m.type === "text") {
    enqueue(() => scanText(m.text)).then(reply);
  } else if (m.type === "tab") {
    if (!sender.tab?.active) reply({ skip: true });
    else enqueue(() => scanTab(sender.tab.windowId, m.rect, m.scale, m.source)).then(reply);
  } else if (m.type === "health") {
    fetch(`${ENGINE}/health`, { signal: AbortSignal.timeout(4000) })
      .then((r) => r.json())
      .then(reply, () => reply({ ok: false }));
  } else return false;
  return true; // the reply comes later
});
