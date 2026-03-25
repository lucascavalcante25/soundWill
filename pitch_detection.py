"""
Detecção de pitch com CREPE + suavização e estabilização por batida.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Deque, List, Optional, Tuple

import numpy as np

# Nomes cromáticos com sustenidos (adequado para baixo/leitura rápida)
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def hz_to_midi(f_hz: float) -> float:
    if f_hz <= 0:
        return float("nan")
    return 69.0 + 12.0 * np.log2(f_hz / 440.0)


def midi_to_note_name(midi: float, octave: bool = False) -> str:
    if not np.isfinite(midi):
        return "—"
    pc = int(round(midi)) % 12
    name = NOTE_NAMES[pc]
    if octave:
        oct_n = int(round(midi)) // 12 - 1
        return f"{name}{oct_n}"
    return name


def midi_pitch_class(midi: float) -> Optional[int]:
    if not np.isfinite(midi):
        return None
    return int(round(midi)) % 12


@dataclass
class PitchReading:
    hz: float
    midi: float
    confidence: float
    time: float


class PitchSmoother:
    """Mediana móvel + histerese para reduzir jitter."""

    def __init__(self, window: int = 7, min_confidence: float = 0.45) -> None:
        self.window = window
        self.min_confidence = min_confidence
        self._midi_history: Deque[float] = deque(maxlen=window)

    def push(self, midi: float, confidence: float) -> Optional[float]:
        if not np.isfinite(midi) or confidence < self.min_confidence:
            return None
        self._midi_history.append(midi)
        if len(self._midi_history) < 3:
            return float(np.median(list(self._midi_history)))
        return float(np.median(list(self._midi_history)))


class CrepePitchEstimator:
    """
    Executa CREPE em janelas; use model_capacity 'tiny' ou 'small' para CPU.
    """

    def __init__(
        self,
        sr: int,
        step_ms: int = 10,
        model_capacity: str = "tiny",
        viterbi: bool = True,
    ) -> None:
        self.sr = sr
        self.step_ms = step_ms
        self.model_capacity = model_capacity
        self.viterbi = viterbi
        self._crepe = None
        self._crepe_available = True

    def _lazy_import(self) -> None:
        if self._crepe is None and self._crepe_available:
            try:
                import crepe

                self._crepe = crepe
            except Exception:
                # Fallback para ambientes sem CREPE/TensorFlow instalado.
                self._crepe_available = False

    def analyze_window(self, y: np.ndarray) -> List[PitchReading]:
        """y: mono float32. Retorna leituras ao longo da janela."""
        self._lazy_import()
        y = np.asarray(y, dtype=np.float32).reshape(-1)
        if y.size < self.sr // 4:
            return []
        out: List[PitchReading] = []

        if self._crepe is not None:
            # CREPE espera áudio contínuo
            t, f, conf, _ = self._crepe.predict(
                y,
                self.sr,
                model_capacity=self.model_capacity,
                viterbi=self.viterbi,
                step_size=self.step_ms,
                verbose=0,
            )
            for i in range(len(t)):
                hz = float(f[i])
                c = float(conf[i])
                if hz <= 0 or c < 0.2:
                    continue
                m = hz_to_midi(hz)
                out.append(PitchReading(hz=hz, midi=m, confidence=c, time=float(t[i])))
            return out

        # Fallback leve com librosa.yin (sem dependência de TensorFlow).
        import librosa

        hop = max(128, int(self.sr * (self.step_ms / 1000.0)))
        try:
            f0 = librosa.yin(
                y=y,
                fmin=65.0,
                fmax=1047.0,
                sr=self.sr,
                frame_length=2048,
                hop_length=hop,
            )
        except Exception:
            return []

        for i, hz_val in enumerate(np.asarray(f0).reshape(-1)):
            hz = float(hz_val)
            if not np.isfinite(hz) or hz <= 0:
                continue
            midi = hz_to_midi(hz)
            t = float((i * hop) / self.sr)
            # Confiança sintética para manter pipeline de suavização.
            out.append(PitchReading(hz=hz, midi=midi, confidence=0.72, time=t))
        return out

    def window_summary(self, y: np.ndarray, rms_threshold: float = 0.01) -> Optional[PitchReading]:
        """Uma leitura representativa: mediana das MIDI ponderada por confiança."""
        if float(np.sqrt(np.mean(y * y))) < rms_threshold:
            return None
        readings = self.analyze_window(y)
        if not readings:
            return None
        midis = np.array([r.midi for r in readings], dtype=np.float64)
        w = np.array([r.confidence for r in readings], dtype=np.float64)
        wsum = w.sum()
        if wsum <= 0:
            return None
        midi_est = float(np.sum(midis * w) / wsum)
        hz_est = float(440.0 * (2.0 ** ((midi_est - 69.0) / 12.0)))
        conf_est = float(np.mean(w))
        return PitchReading(hz=hz_est, midi=midi_est, confidence=conf_est, time=0.0)


class NoteStabilizer:
    """
    Evita troca rápida de nota: exige confirmação ou cruzamento de batida.
    """

    def __init__(self, confirm_frames: int = 4, semitone_jump: float = 0.65) -> None:
        self.confirm_frames = confirm_frames
        self.semitone_jump = semitone_jump
        self._stable_midi: Optional[float] = None
        self._candidate: Optional[float] = None
        self._count = 0

    def update(self, smoothed_midi: Optional[float], beat_pulse: bool) -> Optional[float]:
        if smoothed_midi is None:
            return self._stable_midi
        if self._stable_midi is None:
            self._stable_midi = smoothed_midi
            self._candidate = None
            self._count = 0
            return self._stable_midi
        diff = abs(smoothed_midi - self._stable_midi)
        if diff < self.semitone_jump:
            self._candidate = None
            self._count = 0
            return self._stable_midi
        if self._candidate is None or abs(smoothed_midi - self._candidate) > 0.35:
            self._candidate = smoothed_midi
            self._count = 1
        else:
            self._count += 1
        if self._count >= self.confirm_frames or beat_pulse:
            if self._count >= self.confirm_frames or (
                self._candidate is not None and abs(self._candidate - self._stable_midi) >= self.semitone_jump
            ):
                if self._candidate is not None:
                    self._stable_midi = self._candidate
                else:
                    self._stable_midi = smoothed_midi
            self._candidate = None
            self._count = 0
        return self._stable_midi
