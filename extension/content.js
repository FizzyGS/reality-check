// Finds photos and videos as they scroll into view, labels them, and drives the pill at the top.
(() => {
  if (window.top !== window || window.__realityCheck) return;
  window.__realityCheck = true;

  const MIN = 140;
  const B = RC_BRAND.colours;
  // Pixel symbols, the same set as android/.../Pixels.kt
  const GLYPHS = {
    real: ".......|......#|.....##|#...##.|##.##..|.###...|..#....",
    unsure: "..###..|.##.##.|....##.|...##..|...##..|.......|...##..",
    ai: "..###..|..###..|..###..|..###..|.......|..###..|..###..",
    mixed: "###.###|###...#|###.###|###...#|###.###|###...#|###.###",
    voice: "...#...|.#.#...|.#.#.#.|##.#.##|.#.#.#.|.#.#...|...#...",
    phone: "##.....|###....|##.....|.##....|.###.#.|..#####|....##.",
    text: "#######|.......|#####..|.......|#######|.......|###....",
    wait: ".......|.......|.......|#..#..#|.......|.......|.......",
  };
  function glyph(name) {
    const d = GLYPHS[name].split("|").flatMap((row, y) => [...row].map((c, x) => (c === "#" ? `M${x + 0.06} ${y + 0.06}h.88v.88h-.88z` : ""))).join("");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 7 7");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", d);
    svg.append(path);
    return svg;
  }
  const BANDS = {
    likely_real: ["Likely real", "real"],
    camera_signed: ["Camera signed", "real"],
    unverified: ["Unverified", "unsure"],
    likely_ai: ["Likely AI", "ai"],
    ai_declared: ["AI generated", "ai"],
    known_fake: ["Known AI image", "ai"], // a copy of a famous fake that fact-checkers exposed
    mixed: ["Mixed", "mixed"], // a real picture with AI parts, or the other way round
  };
  const hasAI = (band) => ["ai", "mixed"].includes(BANDS[band]?.[1]);
  const MIXED = "#FF9A3D";
  const tracked = new Map(); // element -> { key, result, badge, frames, alerted, busy }
  let on = true;
  // What the person chose in the menu of the extension. "off" lists sites where nothing is checked.
  const PREFS = { on: true, all: false, alerts: true, pill: true, off: [] };
  let prefs = { ...PREFS };
  let popped = []; // times of recent alerts
  let bands = { likely_real: 0.2, likely_ai: 0.8, video_likely_real: 0.05, video_likely_ai: 0.9 };

  // --- interface, isolated from the page's own styles ---
  const host = document.createElement("div");
  host.style.cssText = "all:initial;position:fixed;inset:0;pointer-events:none;z-index:2147483647";
  const ui = host.attachShadow({ mode: "closed" });
  // A constructed sheet, because some sites forbid inline <style>.
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(`
      * { box-sizing: border-box; margin: 0; }
      #pill, .badge { font: 14px/1.4 "Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif; }
      #pill { --tone: ${B.accent}; position: fixed; top: 10px; left: 50%; width: 236px; transform: translateX(-50%); pointer-events: auto;
        color: #fff; background: ${B.background}; border: 1.5px solid ${B.accent}; border-radius: 24px;
        padding: 8px 14px; box-shadow: 0 8px 28px #00000059; overflow: hidden;
        transition: width .28s cubic-bezier(.2,.8,.2,1), padding .28s, border-radius .28s, border-color .28s; }
      #top { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
      #beat { width: 22px; height: 16px; stroke: var(--tone); fill: none; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
      #beat .rest { opacity: .45; } /* always there, so the pill is never empty between two beats */
      #beat path + path { stroke-dasharray: 60; animation: beat 2.4s linear infinite; }
      @keyframes beat { from { stroke-dashoffset: 120 } to { stroke-dashoffset: 0 } }
      #state { font-size: 12.5px; font-weight: 600; color: #fff; white-space: nowrap; }
      #ring { width: 14px; height: 14px; } #ring svg { display: block; fill: var(--tone); }
      #more { display: none; padding-top: 12px; }
      #row { display: flex; gap: 14px; align-items: center; }
      #thumb, #sign { width: 58px; height: 58px; border-radius: 15px; flex: none; }
      #thumb { object-fit: cover; background: #ffffff1a; }
      #sign { display: none; background: var(--tone); padding: 14px; } #sign svg { display: block; fill: #0b0d11; }
      #title { font-size: 18px; font-weight: 650; color: var(--tone); }
      #sub { color: #c3cad6; }
      #facts { display: none; margin-top: 14px; grid-template-columns: auto 1fr; gap: 6px 14px; font-size: 13px; }
      #facts dt { color: #9aa3b2; } #facts dd { color: #f4f6fa; }
      #facts p { grid-column: 1 / -1; color: #c3cad6; padding-top: 4px; }
      button { font-family: inherit; font-size: 14px; font-weight: 600; line-height: 1; color: #fff; background: #ffffff24; border: 0; border-radius: 22px;
        width: 100%; padding: 14px; margin-top: 14px; cursor: pointer; }
      #mute { display: none; margin-top: 8px; background: none; color: #c3cad6; } #pill.open #mute { display: block; }
      button:hover { background: #ffffff38; } button:focus-visible { outline: 2px solid ${B.accent}; outline-offset: 2px; }
      /* At rest only the heartbeat shows, so nothing on the page is covered. It opens on hover. */
      #pill { visibility: visible; } #pill.gone { visibility: hidden; opacity: 0; transition: opacity .2s, visibility .2s; }
      #pill.mini:not(:hover) { width: 45px; padding: 8px 10px; opacity: .92; } #pill.mini:not(:hover) :is(#state, #ring) { display: none; }
      #pill.hint { --tone: ${B.ai}; border-color: var(--tone); cursor: pointer; }
      #pill.alert { --tone: ${B.ai}; width: min(420px, calc(100vw - 24px)); padding: 11px 16px 16px; border-radius: 32px; border-color: var(--tone); }
      #pill.alert #more { display: block; } #pill.alert #ring { visibility: hidden; }
      #pill.open #facts { display: grid; }
      #pill.calm { --tone: ${B.real}; } #pill.doubt { --tone: ${B.unsure}; } #pill.part { --tone: ${MIXED}; } #pill.nopic #thumb { display: none; } #pill.nopic #sign { display: block; }
      #pill.off { --tone: ${B.unsure}; border-color: var(--tone); } #pill.off #beat path + path { animation: none; }
      #ask { position: fixed; width: auto; margin: 0; padding: 11px 16px; pointer-events: auto; background: ${B.accent}; color: ${B.on_accent};
        font-family: "Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif; font-size: 13px; box-shadow: 0 6px 20px #00000040; }
      #ask:hover { background: ${B.accent}; filter: brightness(1.1); } #ask[hidden] { display: none; }
      .badge { --tone: #aeb6c4; position: fixed; left: 0; top: 0; display: flex; align-items: center; gap: 7px; font-size: 13px; font-weight: 600; line-height: 1;
        color: #fff; padding: 4px 11px 4px 4px; border-radius: 16px; white-space: nowrap; background: #0d0f13f0; box-shadow: inset 0 0 0 1px #ffffff33, 0 2px 8px #00000040;
        will-change: transform; pointer-events: auto; cursor: pointer; }
      .badge svg { width: 23px; height: 23px; padding: 5px; border-radius: 50%; background: var(--tone); fill: #0b0d11; animation: pop .22s ease-out; }
      .badge b { font-weight: 600; color: var(--tone); }
      .badge.real { --tone: ${B.real}; } .badge.unsure { --tone: ${B.unsure}; }
      .badge.ai { --tone: ${B.ai}; box-shadow: inset 0 0 0 1px var(--tone), 0 2px 8px #00000040; }
      .badge.mixed { --tone: ${MIXED}; box-shadow: inset 0 0 0 1px var(--tone), 0 2px 8px #00000040; }
      @keyframes pop { from { transform: scale(.4) } }
      @media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
  `);
  ui.adoptedStyleSheets = [sheet];
  ui.innerHTML = `
    <div id="badges"></div>
    <div id="pill" role="status">
      <div id="top"><svg id="beat" viewBox="0 0 22 16"><path class="rest" d="M1 8h4l3-6 4 12 3-8 2 2h4"/><path d="M1 8h4l3-6 4 12 3-8 2 2h4"/></svg><span id="state"></span><span id="ring"></span></div>
      <div id="more">
        <div id="row"><img id="thumb" alt=""><span id="sign"></span><div><div id="title"></div><div id="sub"></div></div></div>
        <dl id="facts"></dl>
        <button id="inspect">Inspect source</button>
        <button id="mute">Do not check this site</button>
      </div>
    </div>`;
  document.documentElement.append(host);
  const $ = (id) => ui.getElementById(id);
  const pill = $("pill");
  $("state").textContent = `${RC_BRAND.name} · Active`;
  $("ring").append(glyph("real"));
  setTimeout(() => pill.className || pill.classList.add("mini"), 3000);
  let current = null;
  let callNote = null; // what the pill says while a call in this tab is being checked
  let closing;

  const percent = (r) => `${Math.min(99, Math.max(1, Math.floor(r.p * 100)))}%`;
  const headline = (r) => (r.band === "ai_declared" ? "Its own file says it was made with AI" : r.band === "mixed" ? "Looks part real, part AI" : r.band === "known_fake" ? `Exposed before: ${r.known}` : `${percent(r)} AI probability`);

  function idle() {
    clearTimeout(closing);
    current = null;
    pill.classList.remove("alert", "hint", "open", "calm", "doubt", "part", "call");
    pill.classList.toggle("mini", !callNote);
    pill.classList.toggle("gone", !callNote && !prefs.pill);
    $("state").textContent = callNote ?? `${RC_BRAND.name} · Active`;
    $("ring").replaceChildren(glyph(callNote ? "phone" : "real"));
  }

  // An alert is one short line in the pill. The full card opens only when the person clicks the pill or a tag.
  function alertFor(el, t, voice = false) {
    if (pill.classList.contains("open") || pill.classList.contains("call") || !prefs.alerts) return;
    // Someone who scrolls through AI posts does not need telling each time: after three in five minutes only the tags go on.
    popped = popped.filter((x) => Date.now() - x < 300000);
    if (popped.length >= 3) return;
    popped.push(Date.now());
    point(el, t, voice);
  }

  function point(el, t, voice) {
    current = { el, t };
    pill.classList.remove("off", "calm", "doubt", "part", "mini", "alert", "gone");
    pill.classList.add("hint");
    const mixed = !voice && t.result.band === "mixed";
    pill.classList.toggle("part", mixed);
    const what = voice ? "AI voice" : mixed ? "Part real, part AI" : !voice && t.result.band === "known_fake" ? "Known AI image" : el.tagName === "VIDEO" ? "AI video" : "AI image";
    $("state").textContent = mixed || (!voice && ["ai_declared", "known_fake"].includes(t.result.band)) ? what : `${what} · ${percent(voice ? t.voice : t.result)}`;
    $("ring").replaceChildren(glyph(mixed ? "mixed" : "ai"));
    $("title").textContent = voice ? "AI voice detected" : mixed ? "Mixed: real and AI" : !voice && t.result.band === "known_fake" ? "Known AI image" : el.tagName === "VIDEO" ? "AI video detected" : "AI image detected";
    $("sub").textContent = voice ? `${percent(t.voice)} AI probability` : headline(t.result);
    const pic = el.tagName === "VIDEO" ? t.thumb || el.poster : t.key;
    picture(pic, "voice");
    $("inspect").textContent = "Inspect source";
    clearTimeout(closing);
    closing = setTimeout(idle, 4000);
  }

  function picture(src, sign) {
    pill.classList.toggle("nopic", !src);
    if (src) $("thumb").src = src;
    else $("sign").replaceChildren(glyph(sign));
  }

  function inspect() {
    if (!current) return;
    clearTimeout(closing);
    const { el, t } = current;
    const r = t.result ?? {};
    const rows = [
      ["Credentials", r.credentials?.detail ?? "Not checked"],
      ["Pixel scan", r.p == null ? r.reason ?? "Not scored" : `${percent(r)} AI (${r.engine}, ${r.ms} ms)`],
    ];
    if (r.known) rows.push(["Known AI image", r.known]);
    if (r.ai_part != null && r.band === "mixed") rows.push(["AI part", `roughly ${Math.round(r.ai_part * 10) * 10}% of the picture`]);
    if (el.tagName === "VIDEO") rows.push(["Frames checked", String(t.frames.length)]);
    if (t.voice) rows.push(["Voice scan", `${percent(t.voice)} AI (${t.voice.speech_seconds} s of speech)`]);
    if (/^https?:/.test(t.key)) rows.push(["File from", new URL(t.key).hostname]);
    $("facts").replaceChildren(
      ...rows.flatMap(([k, v]) => {
        const a = document.createElement("dt");
        const b = document.createElement("dd");
        a.textContent = k;
        b.textContent = v;
        return [a, b];
      }),
      Object.assign(document.createElement("p"), {
        textContent: "This is evidence, not proof. Look for the original post before you share it.",
      })
    );
    pill.classList.remove("hint", "mini", "gone");
    pill.classList.add("alert", "open");
    $("state").textContent = RC_BRAND.name;
    $("inspect").textContent = "Close";
  }
  // --- call check: the pill shows it the whole time, with a way to stop ---
  function callCard(p) {
    clearTimeout(closing);
    pill.classList.remove("off", "open", "calm", "doubt", "part", "hint", "mini", "gone");
    pill.classList.add("alert", "call");
    if (p == null) pill.classList.add("calm");
    picture("", p == null ? "phone" : "voice");
    $("state").textContent = RC_BRAND.name;
    $("title").textContent = p == null ? "Checking this call" : "AI voice on this call";
    $("sub").textContent = p == null ? "Nothing is recorded or saved." : `${percent({ p })} AI probability. Hang up and call back on a number you know.`;
    $("inspect").textContent = "Stop listening";
    closing = setTimeout(idle, p == null ? 6000 : 12000);
  }
  let callAlerted = false;
  chrome.runtime.onMessage.addListener((m) => {
    if (m.type !== "call-news") return;
    callNote = m.note;
    if (m.begins) {
      callAlerted = false;
      callCard();
    } else if (m.ai && !callAlerted) {
      callAlerted = true;
      callCard(m.p);
    } else if (!m.note || !pill.classList.contains("alert")) idle();
  });
  // A click on the resting pill puts it away for good; it comes back only for an alert. The menu can bring it back.
  $("top").onclick = () => pill.classList.contains("hint") ? inspect() : pill.classList.contains("mini") ? chrome.storage.local.set({ pill: false }) : callNote && !pill.classList.contains("alert") && callCard();

  $("mute").onclick = () => chrome.storage.local.set({ off: [...new Set([...prefs.off, location.hostname])] });
  $("inspect").onclick = () => (pill.classList.contains("call") ? (idle(), send({ type: "call-stop" })) : pill.classList.contains("open") ? idle() : inspect());

  // --- scanning ---
  const send = (m) =>
    chrome.runtime.sendMessage(m).catch(() => ({ error: "extension was reloaded, refresh this page" }));

  /** By default only AI gets a tag. "Everything" also shows real, unverified and still checking. */
  const wanted = (t) => prefs.all || t.voice?.band === "likely_ai" || hasAI(t.result?.band);

  function show(el, t) {
    if (!wanted(t)) return t.badge && (t.badge.remove(), (t.badge = null));
    if (!t.badge) {
      t.badge = document.createElement("div");
      t.badge.onclick = () => {
        if (!t.result || !BANDS[t.result.band]) return;
        pill.classList.remove("open");
        point(el, t);
        const tone = BANDS[t.result.band][1];
        if (tone !== "ai" && tone !== "mixed") $("title").textContent = t.badge.textContent;
        pill.classList.toggle("calm", tone === "real");
        pill.classList.toggle("doubt", tone === "unsure");
        inspect();
      };
      $("badges").append(t.badge);
    }
    const r = t.result;
    let [text, tone] = r ? BANDS[r.band] : ["Checking", ""];
    if (el.tagName === "VIDEO" && tone === "real") text = "No AI signs"; // face swaps and new generators slip through
    let score = r && r.p != null && tone === "ai" && !["ai_declared", "known_fake"].includes(r.band) ? percent(r) : "";
    if (t.voice?.band === "likely_ai") {
      if (tone === "ai" || tone === "mixed") text += " + voice";
      else [text, tone, score] = ["Likely AI voice", "ai", percent(t.voice)];
    }
    const sign = text === "Likely AI voice" ? "voice" : tone || "wait";
    if (t.badge.dataset.is === text + score) return;
    t.badge.dataset.is = text + score;
    t.badge.className = `badge ${tone}`;
    t.badge.replaceChildren(glyph(sign), text);
    if (score) t.badge.append(Object.assign(document.createElement("b"), { textContent: score }));
  }

  function settle(el, t, r) {
    if (r?.skip) return drop(el);
    if (!r || r.error) {
      if (r?.error === "engine-off") engineOff();
      t.badge?.remove();
      t.badge = null;
      t.retryAt = Date.now() + 5000;
      return;
    }
    if (pill.classList.contains("off")) {
      pill.classList.remove("off");
      idle();
    }
    t.result = r;
    show(el, t);
    if (hasAI(r.band) && !t.alerted && (el.tagName !== "VIDEO" || t.frames.length >= 2)) {
      t.alerted = true;
      alertFor(el, t);
    }
  }

  function engineOff() {
    pill.classList.remove("alert", "open", "hint", "mini", "gone");
    pill.classList.add("off");
    $("state").textContent = "Engine is off, start it";
  }

  // X serves shrunken copies; ask for the largest one, which keeps more of the traces a scan looks for.
  function bestUrl(img) {
    const u = img.currentSrc || img.src;
    if (/^https:\/\/pbs\.twimg\.com\/media\//.test(u)) {
      const x = new URL(u);
      x.searchParams.set("name", "large");
      return x.href;
    }
    return u;
  }

  async function checkImage(el) {
    const key = bestUrl(el);
    if (!/^(https?|data|blob):/.test(key)) return;
    let t = tracked.get(el);
    if (t && t.key === key && (t.busy || t.result || t.retryAt > Date.now())) return;
    t?.badge?.remove();
    t = { key, frames: [], busy: true };
    tracked.set(el, t);
    show(el, t);
    const r = key.startsWith("blob:") ? await tabShot(el) : await send({ type: "image", url: key });
    t.busy = false;
    if (tracked.get(el) === t) settle(el, t, r);
  }

  async function checkVideo(el) {
    const key = el.currentSrc || el.src || "video";
    let t = tracked.get(el);
    if (!t || t.key !== key) {
      t?.badge?.remove();
      t = { key, frames: [] };
      tracked.set(el, t);
    }
    listen(el, t);
    if (t.busy || t.retryAt > Date.now() || t.frames.length >= 8 || el.readyState < 2) return;
    if (t.at === el.currentTime) return; // paused on a frame we already have
    t.busy = true;
    t.at = el.currentTime;
    if (!t.result) show(el, t);
    const r = await frame(el, t);
    t.busy = false;
    t.retryAt = Date.now() + 700;
    if (tracked.get(el) !== t) return;
    if (r?.p != null) {
      t.frames.push(r.p);
      // Average in logit space, so one odd frame cannot decide alone.
      const mean = t.frames.map((p) => Math.min(0.999, Math.max(0.001, p))).reduce((s, p) => s + Math.log(p / (1 - p)), 0) / t.frames.length;
      r.p = 1 / (1 + Math.exp(-mean));
      // Never "real" for a video, and three frames before it may say AI: the same rules as in the phone app.
      if (r.band !== "known_fake") r.band = t.frames.length >= 3 && r.p >= bands.video_likely_ai ? "likely_ai" : "unverified";
    }
    settle(el, t, r);
  }

  // --- voices: take the sound straight from the player, in 6-second pieces ---
  const RATE = 16000;
  let sound; // one shared audio context
  function listen(el, t) {
    if (t.ear || !el.captureStream || el.paused) return;
    let stream;
    try {
      stream = el.captureStream(); // refused for protected videos
    } catch {
      t.ear = "refused";
      return;
    }
    const tracks = stream.getAudioTracks();
    if (!tracks.length) return;
    sound ??= new AudioContext({ sampleRate: RATE });
    const source = sound.createMediaStreamSource(new MediaStream(tracks));
    const tap = sound.createScriptProcessor(4096, 1, 1); // a worklet would need a file many sites block
    let clip = new Int16Array(RATE * 6);
    let at = 0;
    let checks = 0;
    tap.onaudioprocess = async (e) => {
      const x = e.inputBuffer.getChannelData(0);
      let sum = 0;
      for (const v of x) sum += v * v;
      if (!on || Math.sqrt(sum / x.length) < 0.002) return;
      for (let i = 0; i < x.length && at < clip.length; i++) clip[at++] = Math.max(-1, Math.min(1, x[i])) * 32767;
      if (at < clip.length) return;
      const full = clip;
      clip = new Int16Array(RATE * 6);
      at = 0;
      if (++checks >= 5) {
        source.disconnect();
        tap.disconnect();
      }
      const url = await new Promise((done) => {
        const r = new FileReader();
        r.onload = () => done(r.result);
        r.readAsDataURL(new Blob([full.buffer]));
      });
      const v = await send({ type: "voice", data: url });
      if (v?.p == null || tracked.get(el) !== t) return;
      t.voice = v;
      if (t.result) show(el, t);
      if (v.band === "likely_ai" && !t.voiceAlerted) {
        t.voiceAlerted = true;
        alertFor(el, t, true);
      }
    };
    source.connect(tap);
    tap.connect(sound.destination); // the tap outputs silence; it only runs while connected
    t.ear = tap;
    if (sound.state === "suspended") sound.resume(); // needs one click on the page first
  }
  document.addEventListener("pointerdown", () => sound?.state === "suspended" && sound.resume(), true);

  async function frame(el, t) {
    try {
      const c = document.createElement("canvas");
      const s = Math.min(1, 1280 / Math.max(el.videoWidth, el.videoHeight));
      c.width = el.videoWidth * s;
      c.height = el.videoHeight * s;
      c.getContext("2d").drawImage(el, 0, 0, c.width, c.height);
      // Lossless on purpose: another round of JPEG wipes out the faint traces the scan looks for.
      const data = c.toDataURL("image/png"); // throws when the site forbids reading the video
      t.thumb = data;
      return await send({ type: "frame", data });
    } catch {
      return tabShot(el);
    }
  }

  function tabShot(el) {
    const r = el.getBoundingClientRect();
    const x = Math.max(0, r.left);
    const y = Math.max(0, r.top);
    const w = Math.min(innerWidth, r.right) - x;
    const h = Math.min(innerHeight, r.bottom) - y;
    if (w < MIN || h < MIN) return Promise.resolve({ error: "mostly off screen" });
    return send({ type: "tab", rect: { x, y, w, h }, scale: devicePixelRatio, source: el.tagName === "VIDEO" ? "video" : "screen" });
  }

  function drop(el) {
    tracked.get(el)?.badge?.remove();
    tracked.set(el, { key: tracked.get(el)?.key, frames: [], result: { band: null }, hidden: true });
  }

  // --- text: only when the person selects a passage and asks. Never an automatic label. ---
  const ask = document.createElement("button");
  ask.id = "ask";
  ask.textContent = "Check this text";
  ask.hidden = true;
  ui.append(ask);
  const TEXT = {
    likely_ai: ["Likely AI text", "The wording matches text written by a language model"],
    unverified: ["Cannot tell", "This text has no clear signs either way"],
    likely_real: ["No AI signs found", "AI text that a person has edited can still pass"],
  };
  let passage = "";
  document.addEventListener("mouseup", (e) => {
    if (!on || e.composedPath().includes(host)) return;
    setTimeout(() => {
      const s = getSelection();
      passage = String(s).trim();
      ask.hidden = passage.split(/\s+/).length < 120 || !s.rangeCount;
      if (ask.hidden) return;
      ask.style.left = `${Math.min(innerWidth - 150, Math.max(8, e.clientX + 8))}px`;
      ask.style.top = `${Math.min(innerHeight - 50, Math.max(8, e.clientY + 12))}px`;
    });
  });
  document.addEventListener("scroll", () => (ask.hidden = true), true);
  ask.onmousedown = (e) => e.preventDefault(); // keeps the selection
  ask.onclick = async () => {
    ask.textContent = "Checking";
    const r = await send({ type: "text", text: passage });
    ask.hidden = true;
    ask.textContent = "Check this text";
    if (!r || r.error) return r?.error === "engine-off" && engineOff();
    const [title, note] = r.p == null ? ["Not checked", r.reason] : TEXT[r.band];
    clearTimeout(closing);
    current = null;
    pill.classList.remove("off", "call", "hint", "mini", "gone");
    pill.classList.add("alert", "open");
    pill.classList.toggle("calm", r.band === "likely_real");
    pill.classList.toggle("doubt", r.band !== "likely_ai" && r.band !== "likely_real");
    $("state").textContent = RC_BRAND.name;
    $("title").textContent = title;
    $("sub").textContent = note;
    picture("", "text");
    const p = document.createElement("p");
    p.textContent = `${r.words} words read. A text check can be wrong about real people, so never use it alone to accuse someone.`;
    $("facts").replaceChildren(p);
    $("inspect").textContent = "Close";
  };

  // --- following the page ---
  function visible(el) {
    if (el.checkVisibility && !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return null; // no tags on pictures nobody can see
    const r = el.getBoundingClientRect();
    return r.width >= MIN && r.height >= MIN && r.bottom > 40 && r.top < innerHeight - 40 && r.right > 40 && r.left < innerWidth - 40 ? r : null;
  }

  function look() {
    if (!on || document.hidden) return;
    for (const el of document.querySelectorAll("img, video")) {
      if (!visible(el)) continue;
      if (el.tagName === "VIDEO") checkVideo(el);
      else if (el.complete && el.naturalWidth >= MIN) checkImage(el);
    }
  }

  function follow() {
    const taken = []; // where tags already sit: a preview video on top of its own picture gets one tag, not two
    for (const [el, t] of [...tracked].sort((a, b) => !!b[1].result - !!a[1].result || (b[0].tagName === "VIDEO") - (a[0].tagName === "VIDEO"))) {
      if (!el.isConnected) {
        t.badge?.remove();
        tracked.delete(el);
        continue;
      }
      if (!t.badge) continue;
      const r = on && visible(el);
      const free = r && !taken.some((o) => Math.abs(o.left - r.left) < 120 && Math.abs(o.top - r.top) < 30);
      if (free) taken.push(r);
      t.badge.style.visibility = free ? "visible" : "hidden";
      if (free) t.badge.style.transform = `translate(${Math.max(r.left, 0) + 8}px, ${r.top + 8}px)`;
    }
    requestAnimationFrame(follow);
  }

  function apply() {
    on = prefs.on && !prefs.off.includes(location.hostname);
    host.style.display = on ? "" : "none";
    if (!pill.classList.contains("open")) pill.classList.contains("off") || idle();
    for (const [el, t] of tracked) if (!t.hidden && (t.result || t.busy)) show(el, t);
  }

  chrome.storage.local.get(PREFS).then((v) => ((prefs = v), apply()));
  chrome.storage.onChanged.addListener((c, area) => {
    if (area !== "local") return;
    const hid = c.off?.newValue?.includes(location.hostname);
    for (const k in c) if (k in PREFS) prefs[k] = c[k].newValue ?? PREFS[k];
    if (hid) idle();
    apply();
  });
  // Ask again while the engine is off, so the pill recovers by itself when it starts or was only busy.
  async function health() {
    const h = await send({ type: "health" });
    if (h?.ok) {
      bands = h.bands;
      if (pill.classList.contains("off")) {
        pill.classList.remove("off");
        idle();
      }
    } else {
      engineOff();
      setTimeout(health, 3000);
    }
  }
  health();
  setInterval(look, 300);
  follow();
})();
