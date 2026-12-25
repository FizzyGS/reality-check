// Hidden page that hears one tab during a call check.
let ear;
let out;

async function start(id, tab) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { mandatory: { chromeMediaSource: "tab", chromeMediaSourceId: id } },
  });
  // Capturing a tab mutes it, so play the sound on to the speakers.
  out = new AudioContext();
  out.createMediaStreamSource(stream).connect(out.destination);
  await out.resume();
  const tell = (m) => chrome.runtime.sendMessage({ type: "call-news", tab, ...m });
  ear = await hear(stream, tell);
  stream.getAudioTracks()[0].onended = () => chrome.runtime.sendMessage({ type: "call-stop" });
  tell({ note: "Listening for speech", begins: true });
}

chrome.runtime.onMessage.addListener((m, _, reply) => {
  if (m.type === "listen-start") start(m.stream, m.tab).then(() => reply({}), (e) => reply({ error: String(e.message || e) }));
  else if (m.type === "listen-stop") {
    ear?.stop();
    out?.close();
    ear = out = null;
    reply({});
  } else return false;
  return true;
});
