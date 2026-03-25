"""
Servidor web/mobile em tempo real para o SoundWill.

Uso:
  uvicorn server:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from audio_input import AudioRingBuffer, rms_mono
from beat_tracking import BeatTracker, seconds_since_last_beat, seconds_to_next_beat
from key_detection import KeyTracker
from pitch_detection import CrepePitchEstimator, NoteStabilizer, PitchSmoother, midi_to_note_name
from prediction import predict_next_note, should_show_prediction

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "web"

CREPE_WINDOW_S = 0.9
POLL_INTERVAL = 0.09
RMS_SILENCE = 0.012
ANTICIPATION_S = 0.22


@dataclass
class SessionState:
    sr: int
    wall_start: float
    last_poll: float
    prev_ssb: float
    held_next: str
    buffer: AudioRingBuffer
    crepe_est: CrepePitchEstimator
    smoother: PitchSmoother
    stabilizer: NoteStabilizer
    key_tracker: KeyTracker
    beat_tracker: BeatTracker


def create_session(sr: int = 22050) -> SessionState:
    return SessionState(
        sr=sr,
        wall_start=time.monotonic(),
        last_poll=0.0,
        prev_ssb=999.0,
        held_next="…",
        buffer=AudioRingBuffer(max_samples=int(sr * 10.0), samplerate=sr),
        crepe_est=CrepePitchEstimator(sr, step_ms=10, model_capacity="tiny", viterbi=True),
        smoother=PitchSmoother(window=5, min_confidence=0.42),
        stabilizer=NoteStabilizer(confirm_frames=3, semitone_jump=0.55),
        key_tracker=KeyTracker(window_seconds=5.5),
        beat_tracker=BeatTracker(sr=sr, hop_length=512, analysis_interval=0.4),
    )


def process_state(state: SessionState) -> dict:
    y_full = state.buffer.get_latest(int(state.sr * 10.0))
    y_crepe = state.buffer.get_latest(int(state.sr * CREPE_WINDOW_S))
    rms = float(rms_mono(y_crepe))

    beat_state = state.beat_tracker.update(y_full)
    t_next = seconds_to_next_beat(beat_state)
    ssb = seconds_since_last_beat(beat_state)
    pulse = ssb < 0.035 and state.prev_ssb >= 0.035
    state.prev_ssb = ssb

    note_display = "—"
    midi_stable: Optional[float] = None

    if rms >= RMS_SILENCE:
        raw = state.crepe_est.window_summary(y_crepe, rms_threshold=RMS_SILENCE * 0.5)
        if raw is not None:
            sm = state.smoother.push(raw.midi, raw.confidence)
            if sm is not None:
                midi_stable = state.stabilizer.update(sm, beat_pulse=pulse)
                if midi_stable is not None:
                    note_display = midi_to_note_name(midi_stable, octave=False)
                    state.key_tracker.add_observation(
                        time.monotonic() - state.wall_start,
                        midi_stable,
                        weight=float(raw.confidence),
                    )

    ke = state.key_tracker.current_key()
    key_name = ke.name if ke.confidence > 0.12 else "…"

    if ke.confidence > 0.12 and midi_stable is not None:
        predicted = predict_next_note(
            midi_stable,
            ke.root_pc,
            ke.mode,
            t_next,
            beat_state.beat_interval,
            anticipation_s=ANTICIPATION_S,
        )
    elif ke.confidence > 0.12:
        predicted = predict_next_note(
            None,
            ke.root_pc,
            ke.mode,
            t_next,
            beat_state.beat_interval,
            anticipation_s=ANTICIPATION_S,
        )
    else:
        predicted = "…"

    if should_show_prediction(t_next, ANTICIPATION_S) and predicted != "…":
        state.held_next = predicted
    next_hint = state.held_next if state.held_next != "…" else predicted

    return {
        "is_singing": rms >= RMS_SILENCE,
        "rms": round(rms, 5),
        "key": key_name,
        "key_confidence": round(float(ke.confidence), 3),
        "bpm": round(float(beat_state.bpm), 1),
        "note_current": note_display,
        "note_next": next_hint,
        "ms_to_next_beat": int(max(0.0, t_next) * 1000),
        "beat_confidence": round(float(beat_state.confidence), 3),
        "ts": time.time(),
    }


app = FastAPI(title="SoundWill Web")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.websocket("/ws/audio")
async def ws_audio(websocket: WebSocket) -> None:
    await websocket.accept()
    state = create_session(sr=22050)
    await websocket.send_json({"type": "status", "message": "conectado"})

    try:
        while True:
            data = await websocket.receive_bytes()
            chunk = np.frombuffer(data, dtype=np.float32)
            if chunk.size == 0:
                continue
            state.buffer.append(chunk)
            now = time.monotonic()
            if now - state.last_poll < POLL_INTERVAL:
                continue
            state.last_poll = now
            payload = process_state(state)
            payload["type"] = "analysis"
            await websocket.send_json(payload)
    except WebSocketDisconnect:
        return
