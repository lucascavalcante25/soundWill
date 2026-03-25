"""
Beat tracking com librosa sobre buffer deslizante + próxima batida em tempo de parede.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass

import librosa
import numpy as np


@dataclass
class BeatState:
    bpm: float
    next_beat_time: float  # time.monotonic()
    beat_interval: float
    confidence: float


class BeatTracker:
    def __init__(self, sr: int, hop_length: int = 512, analysis_interval: float = 0.35) -> None:
        self.sr = sr
        self.hop_length = hop_length
        self.analysis_interval = analysis_interval
        self._last_analysis = 0.0
        self._bpm = 96.0
        self._beat_frames = np.array([0], dtype=np.int64)
        self._next_beat_t = 0.0
        self._has_phase = False

    def _analyze(self, y: np.ndarray, wall_now: float) -> None:
        y = np.asarray(y, dtype=np.float32).reshape(-1)
        if y.size < self.sr * 2:
            return
        onset_env = librosa.onset.onset_strength(y=y, sr=self.sr, hop_length=self.hop_length)
        tempo, beat_frames = librosa.beat.beat_track(
            onset_envelope=onset_env,
            sr=self.sr,
            hop_length=self.hop_length,
            units="frames",
        )
        bpm = float(np.atleast_1d(tempo).ravel()[0])
        if not np.isfinite(bpm) or bpm < 48 or bpm > 200:
            return
        self._bpm = bpm
        self._beat_frames = np.asarray(beat_frames, dtype=np.int64)
        if self._beat_frames.size == 0:
            return
        interval = 60.0 / bpm
        last_beat_sample = int(
            librosa.frames_to_samples(int(self._beat_frames[-1]), hop_length=self.hop_length)
        )
        last_beat_sample = max(0, min(last_beat_sample, y.size - 1))
        tail_sec = (y.size - 1 - last_beat_sample) / float(self.sr)
        # Fim do buffer = wall_now
        last_beat_wall = wall_now - tail_sec
        n = math.ceil((wall_now - last_beat_wall) / interval)
        self._next_beat_t = last_beat_wall + n * interval
        if self._next_beat_t < wall_now + 0.02:
            self._next_beat_t += interval
        self._has_phase = True

    def update(self, y: np.ndarray) -> BeatState:
        now = time.monotonic()
        if now - self._last_analysis >= self.analysis_interval:
            self._analyze(y, now)
            self._last_analysis = now
        interval = 60.0 / max(self._bpm, 1e-6)
        if self._has_phase:
            while self._next_beat_t < now:
                self._next_beat_t += interval
        else:
            self._next_beat_t = now + interval
        conf = min(1.0, float(self._beat_frames.size) / 8.0) if self._has_phase else 0.15
        return BeatState(
            bpm=self._bpm,
            next_beat_time=self._next_beat_t,
            beat_interval=interval,
            confidence=conf,
        )


def seconds_to_next_beat(state: BeatState) -> float:
    return max(0.0, state.next_beat_time - time.monotonic())


def seconds_since_last_beat(state: BeatState) -> float:
    return max(0.0, state.beat_interval - seconds_to_next_beat(state))
