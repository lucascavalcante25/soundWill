const TARGET_SR = 22050;

const ui = {
  toggleBtn: document.getElementById("toggleBtn"),
  status: document.getElementById("status"),
  currentNote: document.getElementById("currentNote"),
  nextNote: document.getElementById("nextNote"),
  nextBeat: document.getElementById("nextBeat"),
  keyName: document.getElementById("keyName"),
  bpm: document.getElementById("bpm"),
  keyConf: document.getElementById("keyConf"),
  beatConf: document.getElementById("beatConf"),
  rms: document.getElementById("rms"),
};

let ws = null;
let audioContext = null;
let mediaStream = null;
let mediaSource = null;
let processor = null;
let running = false;

function setStatus(text, css = "idle") {
  ui.status.textContent = text;
  ui.status.className = `status ${css}`;
}

function downsampleBuffer(buffer, inputRate, outputRate) {
  if (outputRate === inputRate) {
    return Float32Array.from(buffer);
  }
  if (outputRate > inputRate) {
    throw new Error("Output rate must be <= input rate");
  }
  const ratio = inputRate / outputRate;
  const newLength = Math.round(buffer.length / ratio);
  const result = new Float32Array(newLength);
  let offsetResult = 0;
  let offsetBuffer = 0;
  while (offsetResult < result.length) {
    const nextOffsetBuffer = Math.round((offsetResult + 1) * ratio);
    let accum = 0;
    let count = 0;
    for (let i = offsetBuffer; i < nextOffsetBuffer && i < buffer.length; i += 1) {
      accum += buffer[i];
      count += 1;
    }
    result[offsetResult] = count > 0 ? accum / count : 0;
    offsetResult += 1;
    offsetBuffer = nextOffsetBuffer;
  }
  return result;
}

function renderAnalysis(data) {
  ui.currentNote.textContent = data.note_current || "—";
  ui.nextNote.textContent = data.note_next || "—";
  ui.nextBeat.textContent = `Próx. batida: ${data.ms_to_next_beat ?? "--"} ms`;
  ui.keyName.textContent = data.key || "…";
  ui.bpm.textContent = `${Math.round(data.bpm || 0)}`;
  ui.keyConf.textContent = (data.key_confidence ?? 0).toFixed(2);
  ui.beatConf.textContent = (data.beat_confidence ?? 0).toFixed(2);
  ui.rms.textContent = (data.rms ?? 0).toFixed(5);
  setStatus(data.is_singing ? "Cantando detectado" : "Aguardando voz", "live");
}

function createWsUrl() {
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${window.location.host}/ws/audio`;
}

async function countAudioInputs() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) {
    return -1;
  }
  const devices = await navigator.mediaDevices.enumerateDevices();
  return devices.filter((d) => d.kind === "audioinput").length;
}

async function start() {
  if (running) {
    return;
  }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    const isInsecure = window.location.protocol !== "https:" && window.location.hostname !== "localhost";
    if (isInsecure) {
      setStatus("Microfone requer HTTPS no celular", "error");
    } else {
      setStatus("Navegador sem suporte a captura de áudio", "error");
    }
    return;
  }
  setStatus("Solicitando microfone...", "idle");

  try {
    // getUserMedia deve ser solicitado imediatamente no clique do usuário.
    // Se aguardarmos rede/await antes, alguns navegadores bloqueiam sem popup.
    // Pedido simples aumenta compatibilidade e evita NotFoundError por constraints.
    mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
  } catch (err) {
    const reason = err && err.name ? `${err.name}` : "erro desconhecido";
    if (reason === "NotFoundError") {
      let count = -1;
      try {
        count = await countAudioInputs();
      } catch (_) {
        count = -1;
      }
      if (count === 0) {
        setStatus("Nenhum microfone detectado no navegador", "error");
      } else {
        setStatus("Microfone indisponível no dispositivo", "error");
      }
    } else {
      setStatus(`Microfone bloqueado (${reason})`, "error");
    }
    return;
  }

  ws = new WebSocket(createWsUrl());
  ws.binaryType = "arraybuffer";

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      if (data.type === "analysis") {
        renderAnalysis(data);
      }
      if (data.type === "status") {
        setStatus("Conectado. Aguardando voz...", "live");
      }
    } catch (err) {
      setStatus("Erro ao ler análise", "error");
    }
  };

  ws.onerror = () => setStatus("Falha no WebSocket", "error");
  ws.onclose = () => {
    if (running) {
      setStatus("Conexão encerrada", "error");
      stop();
    }
  };

  try {
    await new Promise((resolve, reject) => {
      ws.onopen = resolve;
      ws.onerror = reject;
    });
  } catch (err) {
    setStatus("Falha ao conectar WebSocket", "error");
    if (mediaStream) {
      mediaStream.getTracks().forEach((t) => t.stop());
      mediaStream = null;
    }
    return;
  }

  audioContext = new (window.AudioContext || window.webkitAudioContext)();
  mediaSource = audioContext.createMediaStreamSource(mediaStream);
  processor = audioContext.createScriptProcessor(2048, 1, 1);
  processor.onaudioprocess = (event) => {
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      return;
    }
    const input = event.inputBuffer.getChannelData(0);
    const downsampled = downsampleBuffer(input, audioContext.sampleRate, TARGET_SR);
    ws.send(downsampled.buffer);
  };
  mediaSource.connect(processor);
  processor.connect(audioContext.destination);

  running = true;
  ui.toggleBtn.textContent = "Parar";
  setStatus("Capturando áudio...", "live");
}

function stop() {
  running = false;
  ui.toggleBtn.textContent = "Iniciar microfone";
  if (processor) {
    processor.disconnect();
    processor = null;
  }
  if (mediaSource) {
    mediaSource.disconnect();
    mediaSource = null;
  }
  if (audioContext) {
    audioContext.close();
    audioContext = null;
  }
  if (mediaStream) {
    mediaStream.getTracks().forEach((t) => t.stop());
    mediaStream = null;
  }
  if (ws && ws.readyState <= WebSocket.OPEN) {
    ws.close();
  }
  ws = null;
  setStatus("Parado", "idle");
}

ui.toggleBtn.addEventListener("click", async () => {
  if (running) {
    stop();
    return;
  }
  await start();
});
