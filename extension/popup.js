const $ = (id) => document.getElementById(id);
for (const [k, v] of Object.entries(RC_BRAND.colours)) document.documentElement.style.setProperty(`--${k}`, v);
$("name").textContent = RC_BRAND.name;
$("slogan").textContent = RC_BRAND.slogan;
const icon = new Image(); // the logo, once brand/apply.py has made it
icon.alt = "";
icon.onload = () => document.querySelector("header svg").replaceWith(icon);
icon.src = "icon128.png";

// --- choices: the page picks them up at once ---
const save = (v) => chrome.storage.local.set(v);
const boxes = document.querySelectorAll("[data-pref]");
const picks = document.querySelectorAll("[data-all]");
const paintPicks = (all) => picks.forEach((b) => b.classList.toggle("picked", b.dataset.all === String(all)));
(async () => {
  const s = await chrome.storage.local.get({ on: true, all: false, alerts: true, pill: true, off: [] });
  for (const b of boxes) {
    b.checked = s[b.dataset.pref];
    b.onchange = () => save({ [b.dataset.pref]: b.checked });
  }
  paintPicks(s.all);
  picks.forEach((b) => (b.onclick = () => (save({ all: b.dataset.all === "true" }), paintPicks(b.dataset.all))));
  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  const site = /^https?:/.test(tab?.url ?? "") && new URL(tab.url).hostname;
  $("here").hidden = !site;
  if (!site) return;
  $("here").firstChild.textContent = `On ${site.replace(/^www\./, "")} `;
  $("site").checked = !s.off.includes(site);
  $("site").onchange = () => save({ off: $("site").checked ? s.off.filter((x) => x !== site) : [...s.off, site] });
})();
$("mic").onclick = () => chrome.tabs.create({ url: "mic.html" });
chrome.runtime.sendMessage({ type: "health" }).then((h) => {
  $("engine").textContent = h?.ok
    ? `Engine is running on your ${h.device === "cuda" ? "graphics card" : "processor"}.`
    : "Engine is off. Double-click start-engine.bat in the RealityCheck folder.";
});

// --- calls: started by hand, for one tab, after the person confirms that everyone agreed ---
let listening = false;
function paint() {
  $("ask").hidden = listening;
  $("note").hidden = !listening;
  $("note").textContent = "Listening to the call in one tab.";
  $("go").textContent = listening ? "Stop listening" : "Start checking";
  $("go").disabled = !listening && !$("agree").checked;
}
chrome.runtime.sendMessage({ type: "call-state" }).then((s) => {
  listening = !!s?.on;
  paint();
});
$("agree").onchange = paint;
$("go").onclick = async () => {
  if (listening) {
    await chrome.runtime.sendMessage({ type: "call-stop" });
    return window.close();
  }
  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  try {
    const stream = await chrome.tabCapture.getMediaStreamId({ targetTabId: tab.id });
    const r = await chrome.runtime.sendMessage({ type: "call-start", stream, tab: tab.id });
    if (r?.error) throw new Error(r.error);
    window.close();
  } catch {
    $("note").hidden = false;
    $("note").textContent = "This tab cannot be listened to. Open the call in a normal web page and try again.";
  }
};
