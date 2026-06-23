'use strict';

// Voice engine for the interview WebSocket: mirrors the osvoice web client's
// dual-AudioContext capture/playback and binary/JSON multiplexing, exposed as a
// small handle the UI drives. Connects to /ws?session=<id>.

const CAPTURE_RATE = 16000;   // STT input rate
const PLAYBACK_RATE = 24000;  // TTS output rate

// Convert an incoming PCM16 frame -> Float32 and feed the playback worklet.
function pushPcm(playbackNode, buffer) {
  const pcm = new Int16Array(buffer);
  const samples = new Float32Array(pcm.length);
  for (let i = 0; i < pcm.length; i++) samples[i] = pcm[i] / 32768;
  playbackNode.port.postMessage(samples, [samples.buffer]);
}

// Start a voice session bound to an interview id. `handlers` may define
// onEvent(msg), onStatus(text) and onClose(). Returns a control handle.
export async function startVoiceSession(sessionId, handlers = {}) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
  });

  // 24 kHz playback graph.
  const playCtx = new AudioContext({ sampleRate: PLAYBACK_RATE });
  await playCtx.audioWorklet.addModule('playback-worklet.js');
  const playbackNode = new AudioWorkletNode(playCtx, 'playback-processor', {
    numberOfInputs: 0, numberOfOutputs: 1, outputChannelCount: [1],
  });
  playbackNode.connect(playCtx.destination);

  // 16 kHz capture graph (gain 0 sink so the graph is pulled without echo).
  const capCtx = new AudioContext({ sampleRate: CAPTURE_RATE });
  await capCtx.audioWorklet.addModule('capture-worklet.js');
  const micSource = capCtx.createMediaStreamSource(stream);
  const captureNode = new AudioWorkletNode(capCtx, 'capture-processor');
  micSource.connect(captureNode);
  const sink = capCtx.createGain();
  sink.gain.value = 0;
  captureNode.connect(sink).connect(capCtx.destination);

  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${proto}://${location.host}/ws?session=${encodeURIComponent(sessionId)}`);
  ws.binaryType = 'arraybuffer';

  const state = { sending: false, muted: false };

  const sendControl = (type) => {
    if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type }));
  };

  ws.onopen = () => handlers.onStatus && handlers.onStatus('connected');
  ws.onclose = () => handlers.onClose && handlers.onClose();
  ws.onerror = () => handlers.onStatus && handlers.onStatus('socket error');
  ws.onmessage = (event) => {
    if (event.data instanceof ArrayBuffer) pushPcm(playbackNode, event.data);
    else if (handlers.onEvent) handlers.onEvent(JSON.parse(event.data));
  };

  captureNode.port.onmessage = (event) => {
    if (state.sending && !state.muted && ws.readyState === WebSocket.OPEN) {
      ws.send(event.data); // Int16 PCM @16 kHz
    }
  };

  return {
    get sending() { return state.sending; },
    beginTalk() { state.sending = true; },
    endTalk() {
      if (!state.sending) return;
      state.sending = false;
      sendControl('end_turn');
    },
    setMuted(muted) {
      state.muted = muted;
      stream.getAudioTracks().forEach((t) => (t.enabled = !muted));
    },
    interrupt() {
      sendControl('interrupt');
      playbackNode.port.postMessage('flush');
    },
    endCall() {
      sendControl('end_call');
      playbackNode.port.postMessage('flush');
    },
    flushPlayback() { playbackNode.port.postMessage('flush'); },
    stop() {
      try { ws.close(); } catch (_) {}
      stream.getTracks().forEach((t) => t.stop());
      capCtx.close().catch(() => {});
      playCtx.close().catch(() => {});
    },
  };
}
