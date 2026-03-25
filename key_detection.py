"""
Detecção de tonalidade por perfis de Krumhansl-Schmuckler em janela deslizante.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Tuple

import numpy as np

# Perfis major / minor (Krumhansl & Kessler)
MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])

KEY_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def rotate_profile(profile: np.ndarray, semitones: int) -> np.ndarray:
    return np.roll(profile, -semitones)


def correlate(a: np.ndarray, b: np.ndarray) -> float:
    a = a - a.mean()
    b = b - b.mean()
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if denom < 1e-9:
        return 0.0
    return float(np.dot(a, b) / denom)


@dataclass
class KeyEstimate:
    name: str  # ex: "G Maior"
    root_pc: int  # 0-11
    mode: str  # "major" | "minor"
    confidence: float


def chroma_from_pitch_classes(pitch_classes: Iterable[int], weights: Optional[Iterable[float]] = None) -> np.ndarray:
    chroma = np.zeros(12, dtype=np.float64)
    pcs = list(pitch_classes)
    if not pcs:
        return chroma
    if weights is None:
        w = np.ones(len(pcs), dtype=np.float64)
    else:
        w = np.array(list(weights), dtype=np.float64)
    for i, pc in enumerate(pcs):
        chroma[pc % 12] += max(w[i], 0.0)
    s = chroma.sum()
    if s > 0:
        chroma /= s
    return chroma


def estimate_key_from_chroma(chroma: np.ndarray) -> KeyEstimate:
    best_corr = -1.0
    best: Optional[Tuple[int, str, str]] = None
    for mode, prof in (("major", MAJOR_PROFILE), ("minor", MINOR_PROFILE)):
        for root in range(12):
            p = rotate_profile(prof, root)
            c = correlate(chroma, p)
            if c > best_corr:
                best_corr = c
                best = (root, mode, KEY_NAMES[root])
    if best is None:
        return KeyEstimate(name="?", root_pc=0, mode="major", confidence=0.0)
    root, mode, _ = best
    label = "Maior" if mode == "major" else "Menor"
    return KeyEstimate(name=f"{KEY_NAMES[root]} {label}", root_pc=root, mode=mode, confidence=best_corr)


def scale_pitch_classes(root_pc: int, mode: str) -> List[int]:
    if mode == "major":
        intervals = [0, 2, 4, 5, 7, 9, 11]
    else:
        intervals = [0, 2, 3, 5, 7, 8, 10]
    return [(root_pc + i) % 12 for i in intervals]


class KeyTracker:
    """Mantém histórico de classes de pitch para tonalidade estável."""

    def __init__(self, window_seconds: float = 6.0, sr_scale: float = 1.0) -> None:
        self.window_seconds = window_seconds
        self.sr_scale = sr_scale
        self._events: List[Tuple[float, int, float]] = []  # time_s, pc, weight

    def add_observation(self, time_s: float, midi: float, weight: float = 1.0) -> None:
        pc = int(round(midi)) % 12
        self._events.append((time_s, pc, max(weight, 0.05)))
        cutoff = time_s - self.window_seconds
        self._events = [e for e in self._events if e[0] >= cutoff]

    def current_key(self) -> KeyEstimate:
        if len(self._events) < 8:
            return KeyEstimate(name="…", root_pc=0, mode="major", confidence=0.0)
        pcs = [e[1] for e in self._events]
        w = [e[2] for e in self._events]
        chroma = chroma_from_pitch_classes(pcs, w)
        return estimate_key_from_chroma(chroma)
