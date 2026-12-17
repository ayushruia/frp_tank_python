"""Stiffener ring cross-section properties.

EN 13121-3, 10.3.5 (Figures 2 and 3) allows GRP stiffener rings.  The ring is
a thin-walled trapezoidal shell bonded to the tank wall: two slanted webs
and a tip flange, all of the stiffener laminate thickness.  Its wall
thickness is therefore the laminate thickness, not a solid section.

The relevant second moment of area for the ring acting as a stiffener is
taken about the centroidal axis perpendicular to the ring plane (the axis
through the centroid in the axial direction), so the lever arm is the
radial coordinate.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class TrapezoidSection:
    base_width_mm: float
    tip_width_mm: float
    depth_mm: float
    wall_thickness_mm: float

    def __post_init__(self) -> None:
        if self.base_width_mm <= 0 or self.tip_width_mm <= 0:
            raise ValueError("trapezoid widths must be positive")
        if self.depth_mm <= 0:
            raise ValueError("trapezoid depth must be positive")
        if self.wall_thickness_mm <= 0:
            raise ValueError("wall thickness must be positive")

    def _segments(self) -> list[tuple[float, float, float]]:
        """(r1, r2, length) of each wall segment, r measured from the shell."""
        h = self.depth_mm
        half_base = self.base_width_mm / 2.0
        half_tip = self.tip_width_mm / 2.0
        web = (h**2 + (half_base - half_tip) ** 2) ** 0.5
        return [
            (0.0, h, web),  # upper web, from the shell to the tip
            (h, h, self.tip_width_mm),  # tip flange
            (h, 0.0, web),  # lower web
        ]

    @property
    def area_mm2(self) -> float:
        return self.wall_thickness_mm * sum(segment[2] for segment in self._segments())

    @property
    def centroid_from_base_mm(self) -> float:
        """Radial distance of the centroid from the shell wall."""
        t = self.wall_thickness_mm
        first_moment = sum(
            t * length * (r1 + r2) / 2.0 for r1, r2, length in self._segments()
        )
        return first_moment / self.area_mm2

    @property
    def second_moment_mm4(self) -> float:
        """I about the centroidal axis perpendicular to the ring plane."""
        t = self.wall_thickness_mm
        about_shell = sum(
            t * length * (r1**2 + r1 * r2 + r2**2) / 3.0
            for r1, r2, length in self._segments()
        )
        area = self.area_mm2
        centroid = self.centroid_from_base_mm
        return about_shell - area * centroid**2

    @property
    def section_modulus_mm3(self) -> float:
        c = max(
            self.centroid_from_base_mm, self.depth_mm - self.centroid_from_base_mm
        )
        return self.second_moment_mm4 / c if c else 0.0

    def to_dict(self) -> dict[str, float]:
        return {
            "base_width_mm": self.base_width_mm,
            "tip_width_mm": self.tip_width_mm,
            "depth_mm": self.depth_mm,
            "wall_thickness_mm": self.wall_thickness_mm,
            "area_mm2": self.area_mm2,
            "centroid_from_base_mm": self.centroid_from_base_mm,
            "second_moment_mm4": self.second_moment_mm4,
            "section_modulus_mm3": self.section_modulus_mm3,
        }
