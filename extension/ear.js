// Listens to one stream of sound during a call check. Sound is kept for six seconds, checked, and overwritten.
const RATE = 16000;
const SECONDS = 6;

async function hear(stream, tell) {
  const ctx = new AudioContext({ sampleRate: RATE });
  const tap = ctx.createScriptProcessor(4096, 1, 1);
  const source = ctx.createMediaStreamSource(stream);
  source.connect(tap);
  await ctx.resume();
  tap.connect(ctx.destination); // outputs silence; it only runs while connected
  const clip = new Int16Array(RATE * SECONDS);
  const scores = [];
  let at = 0;

  tap.onaudioprocess = async (e) => {
    const x = e.inputBuffer.getChannelData(0);
    let sum = 0;
    for (const v of x) sum += v * v;
    if (Math.sqrt(sum / x.length) < 0.002) return; // nobody is talking
    for (let i = 0; i < x.length && at < clip.length; i++) clip[at++] = Math.max(-1, Math.min(1, x[i])) * 32767;
    if (at < clip.length) return;
    const piece = clip.slice();
    clip.fill(0);
    at = 0;
    const data = await new Promise((done) => {
      const r = new FileReader();
      r.onload = () => done(r.result);
      r.readAsDataURL(new Blob([piece.buffer]));
    });
    const v = await chrome.runtime.sendMessage({ type: "voice", data });
    if (v?.error) return tell({ note: "Engine is off, start it" });
    if (v?.p == null) return tell({ note: "No clear speech yet" });
    scores.push(Math.min(0.999, Math.max(0.001, v.p)));
    if (scores.length < 2) return tell({ note: "Checking the voice" }); // one piece is never enough
    const last = scores.slice(-5);
    const mean = last.reduce((s, p) => s + Math.log(p / (1 - p)), 0) / last.length;
    const p = 1 / (1 + Math.exp(-mean));
    tell({ p, ai: p >= 0.85, note: p >= 0.85 ? "Likely AI voice" : "No AI signs so far" });
  };
  return {
    keep: [ctx, tap, source], // the browser drops a sound chain that nothing refers to
    stop() {
      stream.getTracks().forEach((t) => t.stop());
      clip.fill(0);
      ctx.close();
    },
  };
}
