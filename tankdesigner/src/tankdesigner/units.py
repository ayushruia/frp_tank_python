"""Unit helpers.

Internal calculation units follow the standard: millimetres, newtons,
N/mm^2 (MPa), degrees Celsius, kilograms.  User-facing pressures are
bar (1 bar = 0,1 N/mm^2) is converted when legacy specifications are loaded.
"""

from __future__ import annotations

G = 9.81  # m/s^2

BAR_TO_N_MM2 = 0.1
N_MM2_TO_BAR = 10.0


def bar_to_n_mm2(value_bar: float) -> float:
    return value_bar * BAR_TO_N_MM2


def n_mm2_to_bar(value: float) -> float:
    return value * N_MM2_TO_BAR


def liquid_pressure_n_mm2(density_kg_m3: float, height_mm: float) -> float:
    """Hydrostatic pressure in N/mm^2 for a liquid column of ``height_mm``."""
    height_m = height_mm / 1000.0
    pressure_pa = density_kg_m3 * G * height_m
    return pressure_pa / 1e6


def mm_to_m(value_mm: float) -> float:
    return value_mm / 1000.0
