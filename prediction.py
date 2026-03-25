"""
Predição heurística da próxima nota (escala + progressão I–V–vi–IV).
"""
from __future__ import annotations

from typing import List, Optional, Tuple

from key_detection import KEY_NAMES, scale_pitch_classes

# Graus 1-based em escala maior: I, V, vi, IV
PROGRESSION_MAJOR = [0, 4, 5, 3]  # índices 0..6 da escala diatônica
PROGRESSION_MINOR_NAT = [0, 4, 2, 5]  # i, V, III, VI aproximado em menor natural (heurística)


def _degree_in_scale(pc: int, scale_pcs: List[int]) -> Optional[int]:
    try:
        return scale_pcs.index(pc % 12)
    except ValueError:
        return None


def _nearest_scale_degree(midi: float, scale_pcs: List[int]) -> Tuple[int, int]:
    """Retorna (grau 0-6, pitch class quantizado à escala)."""
    m = int(round(midi))
    pc = m % 12
    if pc in scale_pcs:
        return _degree_in_scale(pc, scale_pcs) or 0, pc
    best = 0
    best_d = 99
    for deg, spc in enumerate(scale_pcs):
        d = min(abs(pc - spc), abs(pc - spc + 12), abs(pc - spc - 12))
        if d < best_d:
            best_d = d
            best = deg
    return best, scale_pcs[best]


def _next_in_progression(deg: int, mode: str) -> int:
    prog = PROGRESSION_MAJOR if mode == "major" else PROGRESSION_MINOR_NAT
    try:
        idx = prog.index(deg)
        next_idx = (idx + 1) % len(prog)
        return prog[next_idx]
    except ValueError:
        return prog[1] if deg == 0 else prog[0]


def predict_next_note(
    current_midi: Optional[float],
    root_pc: int,
    mode: str,
    seconds_to_beat: float,
    beat_interval: float,
    anticipation_s: float = 0.2,
) -> str:
    """
    Retorna sugestão de próxima nota (nome cromático, sem oitava).
    Só 'antecipa' visualmente quando próximo da batida (chamador pode ocultar antes).
    """
    scale = scale_pitch_classes(root_pc, mode)
    if current_midi is None:
        # Sem nota: sugerir tônica
        return KEY_NAMES[root_pc]
    deg, _ = _nearest_scale_degree(current_midi, scale)
    next_deg = _next_in_progression(deg, mode)
    next_pc = scale[next_deg % len(scale)]
    # Refinamento: priorizar quinta se estamos na tônica e longe da batida
    if deg == 0 and seconds_to_beat > beat_interval * 0.35:
        fifth_deg = 4 if len(scale) > 4 else 0
        next_pc = scale[fifth_deg]
    return KEY_NAMES[next_pc]


def should_show_prediction(seconds_to_beat: float, anticipation_s: float) -> bool:
    return seconds_to_beat <= anticipation_s
