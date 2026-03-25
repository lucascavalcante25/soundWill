"""
SoundWill: assistente em tempo real para contrabaixista com tom, nota, BPM e próxima nota.

Uso:
  python main.py
  python main.py --device 1
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import numpy as np

from audio_input import MicStream, rms_mono
from beat_tracking import BeatTracker, seconds_since_last_beat, seconds_to_next_beat
from key_detection import KeyTracker
from pitch_detection import CrepePitchEstimator, NoteStabilizer, PitchSmoother, midi_to_note_name
from prediction import predict_next_note, should_show_prediction

# Janela CREPE: ~0,9 s equilibra estabilidade e latência percebida
CREPE_WINDOW_S = 0.9
POLL_INTERVAL = 0.09
RMS_SILENCE = 0.012
ANTICIPATION_S = 0.22


def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def run(device: int | None) -> None:
    sr = 22050
    blocksize = 1024
    stream = MicStream(samplerate=sr, blocksize=blocksize, device=device)
    buf = stream.start(buffer_seconds=10.0)

    crepe_est = CrepePitchEstimator(sr, step_ms=10, model_capacity="tiny", viterbi=True)
    smoother = PitchSmoother(window=5, min_confidence=0.42)
    stabilizer = NoteStabilizer(confirm_frames=3, semitone_jump=0.55)
    key_tracker = KeyTracker(window_seconds=5.5)
    beat_tracker = BeatTracker(sr=sr, hop_length=512, analysis_interval=0.4)

    print("Inicializando (carregando CREPE/TF pode levar alguns segundos)...")
    sys.stdout.flush()
    time.sleep(0.3)

    wall_start = time.monotonic()
    prev_ssb = 999.0
    held_next = "…"

    try:
        while True:
            time.sleep(POLL_INTERVAL)
            y_full = buf.get_latest(int(sr * 10.0))
            y_crepe = buf.get_latest(int(sr * CREPE_WINDOW_S))
            rms = float(rms_mono(y_crepe))

            beat_state = beat_tracker.update(y_full)
            t_next = seconds_to_next_beat(beat_state)
            ssb = seconds_since_last_beat(beat_state)
            pulse = ssb < 0.035 and prev_ssb >= 0.035
            prev_ssb = ssb

            note_display = "—"
            midi_stable = None
            if rms >= RMS_SILENCE:
                raw = crepe_est.window_summary(y_crepe, rms_threshold=RMS_SILENCE * 0.5)
                if raw is not None:
                    sm = smoother.push(raw.midi, raw.confidence)
                    if sm is not None:
                        midi_stable = stabilizer.update(sm, beat_pulse=pulse)
                        if midi_stable is not None:
                            note_display = midi_to_note_name(midi_stable, octave=False)
                            key_tracker.add_observation(
                                time.monotonic() - wall_start,
                                midi_stable,
                                weight=float(raw.confidence),
                            )

            ke = key_tracker.current_key()
            tom = ke.name if ke.confidence > 0.12 else "…"

            if ke.confidence > 0.12 and midi_stable is not None:
                prox = predict_next_note(
                    midi_stable,
                    ke.root_pc,
                    ke.mode,
                    t_next,
                    beat_state.beat_interval,
                    anticipation_s=ANTICIPATION_S,
                )
            elif ke.confidence > 0.12:
                prox = predict_next_note(
                    None,
                    ke.root_pc,
                    ke.mode,
                    t_next,
                    beat_state.beat_interval,
                )
            else:
                prox = "…"

            if should_show_prediction(t_next, ANTICIPATION_S) and prox != "…":
                held_next = prox
            prox_hint = held_next if held_next != "…" else prox

            clear_screen()
            print("")
            print("  SoundWill - Assistente para contrabaixo (tempo real)")
            print("  Ctrl+C para sair")
            print("")
            print("---------------------------------")
            print(f"TOM:   {tom}")
            print(f"BPM:   {beat_state.bpm:.0f}")
            print("")
            print(f"AGORA: {note_display}")
            print(f"PRÓXIMA: {prox_hint}")
            print("---------------------------------")
            print("")
            print(f"(RMS {rms:.4f} | próx. batida ~{t_next * 1000:.0f} ms)")
            sys.stdout.flush()
    except KeyboardInterrupt:
        print("\nEncerrado.")
    finally:
        stream.stop()


def main() -> None:
    p = argparse.ArgumentParser(description="SoundWill - guia musical em tempo real para contrabaixo")
    p.add_argument(
        "--device",
        type=int,
        default=None,
        help="Índice do dispositivo sounddevice (veja python -m sounddevice)",
    )
    args = p.parse_args()
    run(device=args.device)


if __name__ == "__main__":
    main()
