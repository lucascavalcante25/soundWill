"""
Captura contínua de áudio via sounddevice com buffer circular thread-safe.
"""
from __future__ import annotations

import threading
from collections import deque
from typing import Callable, Optional

import numpy as np


class AudioRingBuffer:
    """Armazena as últimas `max_samples` amostras mono float32 [-1, 1]."""

    def __init__(self, max_samples: int, samplerate: int) -> None:
        self.samplerate = samplerate
        self.max_samples = max_samples
        self._buf = np.zeros(max_samples, dtype=np.float32)
        self._write_pos = 0
        self._filled = 0
        self._lock = threading.Lock()

    def append(self, block: np.ndarray) -> None:
        block = np.asarray(block, dtype=np.float32).reshape(-1)
        if block.size == 0:
            return
        with self._lock:
            n = block.size
            if n >= self.max_samples:
                self._buf[:] = block[-self.max_samples :]
                self._write_pos = 0
                self._filled = self.max_samples
                return
            end = self._write_pos + n
            if end <= self.max_samples:
                self._buf[self._write_pos : end] = block
            else:
                first = self.max_samples - self._write_pos
                self._buf[self._write_pos :] = block[:first]
                self._buf[: end % self.max_samples] = block[first:]
            self._write_pos = end % self.max_samples
            self._filled = min(self.max_samples, self._filled + n)

    def get_latest(self, n_samples: int) -> np.ndarray:
        """Retorna as últimas n_samples (zero-padded se ainda não preencheu)."""
        with self._lock:
            n = min(n_samples, self._filled)
            if n == 0:
                return np.zeros(n_samples, dtype=np.float32)
            out = np.zeros(n_samples, dtype=np.float32)
            if self._filled < self.max_samples:
                start = self._filled - n
                out[-n:] = self._buf[start : self._filled]
            else:
                start = (self._write_pos - n) % self.max_samples
                if start + n <= self.max_samples:
                    out[-n:] = self._buf[start : start + n]
                else:
                    first = self.max_samples - start
                    out[-n : -n + first] = self._buf[start:]
                    out[-n + first :] = self._buf[: n - first]
            return out

    @property
    def filled(self) -> int:
        with self._lock:
            return self._filled


def rms_mono(block: np.ndarray) -> float:
    x = np.asarray(block, dtype=np.float32).reshape(-1)
    if x.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(x * x)))


class MicStream:
    """Stream de entrada; callback opcional para métricas (RMS)."""

    def __init__(
        self,
        samplerate: int = 22050,
        blocksize: int = 1024,
        device: Optional[int] = None,
        on_block: Optional[Callable[[np.ndarray], None]] = None,
    ) -> None:
        # Import tardio para permitir uso do projeto web sem sounddevice instalado.
        import sounddevice as sd  # type: ignore

        self._sd = sd
        self.samplerate = samplerate
        self.blocksize = blocksize
        self.device = device
        self.on_block = on_block
        self.buffer: Optional[AudioRingBuffer] = None
        self._stream = None

    def _callback(self, indata, frames, time_info, status) -> None:
        if self.buffer is not None:
            mono = indata[:, 0].copy() if indata.ndim > 1 else indata.copy()
            self.buffer.append(mono)
        if self.on_block is not None:
            self.on_block(indata.copy())

    def start(self, buffer_seconds: float = 8.0) -> AudioRingBuffer:
        max_samples = int(self.samplerate * buffer_seconds)
        self.buffer = AudioRingBuffer(max_samples, self.samplerate)
        self._stream = self._sd.InputStream(
            device=self.device,
            channels=1,
            samplerate=self.samplerate,
            blocksize=self.blocksize,
            dtype="float32",
            callback=self._callback,
        )
        self._stream.start()
        return self.buffer

    def stop(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
