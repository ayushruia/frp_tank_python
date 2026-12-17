"""Stiffener ring cross-section properties.

EN 13121-3, 10.3.5 (Figures 2 and 3) allows solid GRP stiffener rings.  The
ring is modelled as a trapezoid whose parallel sides are axial widths at
the shell (base) and at the tip, separated by the radial depth of the
ring.  The relevant second moment of area for the ring acting as a
stiffener is taken about the centroidal axis parallel to the shell
surface (the axis perpendicular to the ring plane).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class TrapezoidSection:
    base_width_mm: float
    tip_width_mm: float
    depth_mm: float

    def __post_init__(self) -> None:
        if self.base_width_mm <= 0 or self.tip_width_mm <= 0:
            raise ValueError("trapezoid widths must be positive")
        if self.depth_mm <= 0:
            raise ValueError("trapezoid depth must be positive")

    @property
    def area_mm2(self) -> float:
        return (self.base_width_mm + self.tip_width_mm) / 2.0 * self.depth_mm

    @property
    def centroid_from_base_mm(self) -> float:
        a, b, h = self.base_width_mm, self.tip_width_mm, self.depth_mm
        return h * (a + 2.0 * b) / (3.0 * (a + b))

    @property
    def second_moment_mm4(self) -> float:
        """I about the centroidal axis parallel to the base (ring plane)."""
        a, b, h = self.base_width_mm, self.tip_width_mm, self.depth_mm
        return h**3 * (a**2 + 4.0 * a * b + b**2) / (36.0 * (a + b))

    @property
    def section_modulus_mm3(self) -> float:
        c = max(self.centroid_from_base_mm, self.depth_mm - self.centroid_from_base_mm)
        return self.second_moment_mm4 / c if c else 0.0

    def to_dict(self) -> dict[str, float]:
        return {
            "base_width_mm": self.base_width_mm,
            "tip_width_mm": self.tip_width_mm,
            "depth_mm": self.depth_mm,
            "area_mm2": self.area_mm2,
            "centroid_from_base_mm": self.centroid_from_base_mm,
            "second_moment_mm4": self.second_moment_mm4,
            "section_modulus_mm3": self.section_modulus_mm3,
        }
