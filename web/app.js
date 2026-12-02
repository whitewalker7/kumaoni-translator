"use strict";

const byId = (name) => document.getElementById(name);
const form = byId("translator");
const source = byId("source");
const result = byId("result");
const statusLine = byId("status");
const submit = byId("translate");
const copy = byId("copy");
const share = byId("share");
const examples = Array.from(document.querySelectorAll("[data-line]"));
if (new URLSearchParams(location.hash.slice(1)).has("invite")) {
  history.replaceState(null, "", location.pathname + location.search);
}
const languages = Array.from(document.querySelectorAll('input[name="language"]'));
const mic = byId("mic");
const listen = byId("listen");
const player = byId("player");
const AudioEngine = window.AudioContext || window.webkitAudioContext;
const captureType = window.MediaRecorder?.isTypeSupported && ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"].find(t => MediaRecorder.isTypeSupported(t));
const canRecord = Boolean(navigator.mediaDevices?.getUserMedia && (captureType || AudioEngine));
const drafts = {hi: source.value, en: "It's so hot today."};
let language = "hi";
let busy = false;
let inputVersion = 0;
let micState = "idle";
let stopRecording = null;
let audioVersion = 0;
let audioURL = null;

function syncControls() {
  const capturing = micState !== "idle";
  submit.disabled = busy || capturing || !source.value.trim() || source.value.length > 280;
  submit.textContent = busy ? "Translating…" : "Translate";
  mic.disabled = !canRecord || busy || (capturing && micState !== "recording");
  mic.textContent = {idle: language === "en" ? "Speak English" : "Speak Hindi", asking: "Opening mic…", recording: "Stop recording", decoding: "Transcribing…"}[micState];
  mic.setAttribute("aria-pressed", String(micState === "recording"));
  source.readOnly = capturing;
  for (const radio of languages) radio.disabled = capturing;
  for (const button of examples) button.disabled = busy || capturing;
  listen.disabled = capturing || listen.getAttribute("aria-busy") === "true";
  byId("count").textContent = source.value.length + " / 280";
}

function clearPlayback() {
  audioVersion += 1;
  player.pause();
  if (audioURL) {
    player.removeAttribute("src");
    player.load();
    URL.revokeObjectURL(audioURL);
    audioURL = null;
  }
  player.hidden = true;
  listen.textContent = "Listen";
  listen.removeAttribute("aria-busy");
}

function hideOutputActions() {
  clearPlayback();
  byId("playback").hidden = true;
  byId("dialect").hidden = false;
  byId("bridge").hidden = true;
  listen.hidden = true;
  copy.hidden = true;
}

function resetResult() {
  inputVersion += 1;
  result.textContent = "Your translation will appear here.";
  result.classList.add("placeholder");
  result.removeAttribute("lang");
  hideOutputActions();
  copy.textContent = "Copy result";
  statusLine.textContent = "";
  syncControls();
}

source.addEventListener("input", resetResult);
for (const radio of languages) {
  radio.addEventListener("change", () => {
    drafts[language] = source.value;
    language = radio.value;
    source.lang = language;
    source.value = drafts[language];
    byId("source-label").textContent = language === "en" ? "English text" : "Hindi text";
    for (const button of examples) {
      button.lang = language;
      button.textContent = language === "en" ? button.dataset.en : button.dataset.line;
    }
    resetResult();
  });
}
for (const button of examples) {
  button.addEventListener("click", () => {
    source.value = button.textContent;
    resetResult();
    form.requestSubmit();
  });
}
byId("edit-hindi").addEventListener("click", () => {
  drafts.hi = byId("hindi-line").textContent;
  document.querySelector('input[value="hi"]').click();
  source.focus();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const line = source.value.trim();
  if (busy || micState !== "idle" || !line) return;
  if (!(language === "en" ? /[A-Za-z]/ : /[\u0904-\u0939\u0958-\u0961]/u).test(line)) {
    statusLine.textContent = language === "en" ? "Please write your line in English." : "Please write your Hindi line in Devanagari.";
    source.focus();
    return;
  }
  const version = inputVersion;
  busy = true;
  statusLine.textContent = "";
  result.textContent = "Translating…";
  result.classList.add("placeholder");
  result.removeAttribute("lang");
  hideOutputActions();
  syncControls();
  try {
    const response = await fetch("./api/translate?lang=" + language, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      credentials: "omit",
      body: JSON.stringify({text: line}),
      signal: AbortSignal.timeout(65000),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || typeof data.translation !== "string") {
      throw new Error(data.error || "The translator is unavailable. Please try again in a moment.");
    }
    if (inputVersion === version) {
      result.textContent = data.translation;
      result.lang = "kfy";
      result.classList.remove("placeholder");
      copy.hidden = false;
      listen.hidden = false;
      byId("dialect").hidden = true;
      byId("playback").hidden = false;
      if (language === "en") {
        byId("hindi-line").textContent = data.hindi;
        byId("bridge").hidden = false;
      }
    }
  } catch (error) {
    if (inputVersion === version) {
      result.textContent = "Your translation will appear here.";
      statusLine.textContent = error.name === "TypeError" || error.name === "TimeoutError"
        ? "Couldn’t reach the translator. Check the connection and try again."
        : error.message;
    }
  } finally {
    busy = false;
    syncControls();
  }
});

function nativeRecording(stream) {
  const recorder = new MediaRecorder(stream, {mimeType: captureType, audioBitsPerSecond: 64000});
  const chunks = [];
  const finished = new Promise((resolve, reject) => {
    recorder.ondataavailable = ({data}) => { if (data.size) chunks.push(data); };
    recorder.onerror = () => reject(new Error("Recording stopped unexpectedly. Please try again."));
    recorder.onstop = () => resolve(new Blob(chunks, {type: recorder.mimeType}));
  });
  recorder.start();
  return {finished, stop: () => { if (recorder.state === "recording") recorder.stop(); }};
}

function makeWav(chunks, sampleRate) {
  const samples = new Float32Array(chunks.reduce((sum, chunk) => sum + chunk.length, 0));
  let offset = 0;
  for (const chunk of chunks) { samples.set(chunk, offset); offset += chunk.length; }
  const rate = Math.min(16000, sampleRate);
  const count = Math.floor(samples.length * rate / sampleRate);
  const buffer = new ArrayBuffer(44 + 2 * count);
  const view = new DataView(buffer);
  const tag = (at, text) => new Uint8Array(buffer, at, 4).set(new TextEncoder().encode(text));
  tag(0, "RIFF"); view.setUint32(4, 36 + count * 2, true); tag(8, "WAVE");
  tag(12, "fmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true);
  view.setUint16(22, 1, true); view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true); tag(36, "data"); view.setUint32(40, count * 2, true);
  for (let i = 0; i < count; i++) {
    const start = Math.floor(i * sampleRate / rate);
    const end = Math.floor((i + 1) * sampleRate / rate);
    let sum = 0;
    for (let j = start; j < end; j++) sum += samples[j];
    view.setInt16(44 + i * 2, Math.round(32767 * Math.max(-1, Math.min(1, sum / (end - start)))), true);
  }
  return new Blob([buffer], {type: "audio/wav"});
}

function pcmRecording(stream, context) {
  // Older mobile media stacks expose Web Audio without a usable MediaRecorder.
  const input = context.createMediaStreamSource(stream);
  const processor = context.createScriptProcessor(2048, 1, 1);
  const chunks = [];
  let finish;
  const finished = new Promise(resolve => { finish = resolve; });
  processor.onaudioprocess = (event) => {
    chunks.push(event.inputBuffer.getChannelData(0).slice());
    event.outputBuffer.getChannelData(0).fill(0);
  };
  input.connect(processor);
  processor.connect(context.destination);
  return {finished, stop() {
    processor.onaudioprocess = null;
    input.disconnect();
    processor.disconnect();
    finish(makeWav(chunks, context.sampleRate));
  }};
}

async function captureLine() {
  let stream;
  let audioContext;
  let timer;
  let discard = false;
  const cancelHidden = () => {
    if (document.hidden) {
      discard = true;
      stopRecording?.();
    }
  };
  try {
    if (!captureType) {
      audioContext = new AudioEngine();
      await audioContext.resume();
    }
    stream = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1, echoCancellation: true}, video: false});
    if (document.hidden) return null;
    const recording = captureType ? nativeRecording(stream) : pcmRecording(stream, audioContext);
    stopRecording = () => {
      stopRecording = null;
      recording.stop();
    };
    micState = "recording";
    syncControls();
    statusLine.textContent = "Listening. Tap Stop recording when you finish, or speak for up to 20 seconds.";
    timer = window.setTimeout(stopRecording, 20000);
    document.addEventListener("visibilitychange", cancelHidden);
    const blob = await recording.finished;
    return discard ? null : blob;
  } finally {
    window.clearTimeout(timer);
    stopRecording = null;
    document.removeEventListener("visibilitychange", cancelHidden);
    stream?.getTracks().forEach(track => track.stop());
    if (audioContext) await audioContext.close().catch(() => {});
  }
}

mic.addEventListener("click", async () => {
  if (stopRecording) { stopRecording(); return; }
  if (micState !== "idle" || busy) return;
  clearPlayback();
  if (!copy.hidden) listen.hidden = false;
  micState = "asking";
  syncControls();
  statusLine.textContent = "Allow microphone access to record one line.";
  let autoTranslate = false;
  try {
    const clip = await captureLine();
    if (!clip) { statusLine.textContent = "Recording cancelled."; return; }
    micState = "decoding";
    syncControls();
    statusLine.textContent = "Turning your recording into text…";
    const response = await fetch("./api/transcribe?lang=" + language, {
      method: "POST", headers: {"Content-Type": clip.type},
      credentials: "omit", body: clip, signal: AbortSignal.timeout(65000),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.text) throw new Error(data.error || "Couldn’t transcribe the recording. Please try again.");
    source.value = data.text;
    resetResult();
    autoTranslate = data.text.length <= 280;
    if (!autoTranslate) statusLine.textContent = "Shorten the transcript to 280 characters, then tap Translate.";
  } catch (error) {
    if (error.name === "NotAllowedError") statusLine.textContent = "Microphone access was denied. Allow it in your browser’s site settings, or type your line.";
    else if (error.name === "NotFoundError" || error.name === "NotReadableError") statusLine.textContent = "No microphone is available. Check your microphone or type your line.";
    else if (error.name === "TimeoutError" || error.name === "TypeError") statusLine.textContent = "Couldn’t finish dictation. Check your connection and try again.";
    else statusLine.textContent = error.message;
  } finally {
    micState = "idle";
    syncControls();
    if (autoTranslate) form.requestSubmit();
  }
});

listen.addEventListener("click", async () => {
  const version = ++audioVersion;
  listen.textContent = "Preparing voice…";
  listen.setAttribute("aria-busy", "true");
  statusLine.textContent = "";
  syncControls();
  try {
    const response = await fetch("./api/speak", {
      method: "POST", headers: {"Content-Type": "application/json"},
      credentials: "omit", body: JSON.stringify({text: result.textContent}), signal: AbortSignal.timeout(65000),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.error || "The voice is unavailable. Try again.");
    }
    const blob = await response.blob();
    if (version !== audioVersion) return;
    audioURL = URL.createObjectURL(blob);
    player.src = audioURL;
    player.hidden = false;
    listen.hidden = true;
    try { await player.play(); }
    catch { if (version === audioVersion) statusLine.textContent = "Tap play on the audio player to hear the translation."; }
  } catch (error) {
    if (version === audioVersion) statusLine.textContent = error.name === "TypeError" || error.name === "TimeoutError" ? "Couldn’t load the voice. Please try again." : error.message;
  } finally {
    if (version === audioVersion) {
      listen.textContent = "Listen";
      listen.removeAttribute("aria-busy");
      syncControls();
    }
  }
});

copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(result.textContent);
    copy.textContent = "Copied";
  } catch {
    statusLine.textContent = "Select the Kumaoni text to copy it.";
  }
});

share.addEventListener("click", async () => {
  const url = location.origin + location.pathname;
  try {
    if (navigator.share) {
      await navigator.share({title: "Kumaoni translator", url});
    } else {
      await navigator.clipboard.writeText(url);
      byId("share-status").textContent = "Link copied.";
      share.textContent = "Link copied";
      window.setTimeout(() => { share.textContent = "Share"; }, 2500);
    }
  } catch (error) {
    if (error.name !== "AbortError") statusLine.textContent = "Copy this page’s address to share the translator.";
  }
});

byId("mic-help").hidden = canRecord;
if (!canRecord) mic.title = "This browser does not support microphone recording.";
resetResult();
