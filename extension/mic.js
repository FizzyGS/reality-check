// Checks a call on any phone through the laptop's microphone. Listens only while this page is open and says so.
const $ = (id) => document.getElementById(id);
const C = RC_BRAND.colours;
for (const [k, v] of Object.entries(C)) document.documentElement.style.setProperty(`--${k}`, v);
let ear;
let meter;
let tone = C.accent;

function say(title, sub, colour) {
  $("title").textContent = title;
  $("title").style.color = colour === C.accent ? "" : colour;
  $("sub").textContent = sub;
  tone = colour;
}

function news(m) {
  if (m.p == null) return say(m.note, "Keep the phone close, with the speaker on.", m.note.startsWith("Engine") ? C.unsure : C.accent);
  const pc = `${Math.min(99, Math.max(1, Math.floor(m.p * 100)))}%`;
  if (m.ai) say("Likely AI voice", `${pc} AI probability. Hang up and call back on a number you know.`, C.ai);
  else say("No AI signs so far", "A good fake can still pass. Keep listening.", C.real);
}

function stop() {
  ear?.stop();
  meter?.ctx.close();
  ear = meter = null;
  $("ask").hidden = false;
  $("agree").checked = false; // the next call needs its own yes
  $("go").textContent = "Start listening";
  $("go").disabled = true;
  say("Check a phone call", "Works with any phone, iPhone too.", C.accent);
}

$("agree").onchange = () => ($("go").disabled = !$("agree").checked);
$("go").onclick = async () => {
  if (ear) return stop();
  let stream;
  try {
    // The browser's own clean-up is made for people talking to a laptop and removes sound from a loudspeaker.
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: true } });
  } catch {
    return say("No microphone", "Allow the microphone for this page, then try again.", C.unsure);
  }
  ear = await hear(stream, news);
  const ctx = new AudioContext();
  const node = ctx.createAnalyser();
  node.fftSize = 512;
  ctx.createMediaStreamSource(stream).connect(node);
  meter = { ctx, node, buf: new Float32Array(512) };
  stream.getAudioTracks()[0].onended = stop;
  $("ask").hidden = true;
  $("go").textContent = "Stop listening";
  say("Listening for speech", "Keep the phone close, with the speaker on.", C.accent);
};

// The dial from the phone app: rings of pixels that fill with the loudness of the sound.
const g = $("dial").getContext("2d");
let level = 0;
function draw() {
  let loud = 0;
  if (meter) {
    meter.node.getFloatTimeDomainData(meter.buf);
    loud = Math.min(1, Math.sqrt(meter.buf.reduce((s, v) => s + v * v, 0) / meter.buf.length) * 9);
  }
  level += (loud - level) * 0.18;
  g.clearRect(0, 0, 520, 520);
  g.fillStyle = tone;
  for (let ring = 0; ring < 9; ring++) {
    const r = 70 + ring * 21;
    const n = Math.round((2 * Math.PI * r) / 24);
    g.globalAlpha = ear ? (ring / 9 < level ? 1 : 0.16) : 0.22 + (ring < 2 ? 0.5 : 0);
    for (let i = 0; i < n; i++) {
      const a = (i / n) * 2 * Math.PI;
      g.save();
      g.translate(260 + r * Math.cos(a), 260 + r * Math.sin(a));
      g.rotate(a);
      g.fillRect(-6, -6, 12, 12);
      g.restore();
    }
  }
  requestAnimationFrame(draw);
}
draw();
