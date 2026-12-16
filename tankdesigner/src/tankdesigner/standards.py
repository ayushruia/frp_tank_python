"""Numerical tables taken from EN 13121-3:2008+A1:2010.

Only the values needed by the calculation engine are encoded here, with
the clause or table reference in the comment.  Values are in the units
used by the standard: N/mm per kg/m^2 of glass for unit strengths and
unit moduli, percent for strains, N/mm^2 for stresses.
"""

from __future__ import annotations

STANDARD_EDITION = "EN 13121-3:2008+A1:2010"

# --- 7.1 / Table 3: minimum properties of laminate layers ------------------

# Reinforcement base values, per kg/m^2 of glass.
CSM_UTUS = 200.0            # N/mm per kg/m^2 glass (polyester/vinyl ester)
CSM_UTUS_FURANE = 140.0     # furane / phenolic
CSM_UNIT_MODULUS = 14000.0  # N/mm per kg/m^2 glass

WR_UTUS_COEF = 500.0
WR_MODULUS_BASE = 4000.0
WR_MODULUS_SLOPE = 24000.0
WR_UTUS_MIN = 60.0          # lower bound when xi is outside 1/6..5/6

FW_UTUS = 500.0
FW_UTUS_FURANE = 280.0
FW_UNIT_MODULUS = 28000.0

# Minimum inter-laminar shear strengths, Table 4a (N/mm^2)
MIN_ILSS = {
    "CSM": 7.0,
    "CSM_furane_phenolic": 5.0,
    "WR": 6.0,
    "WR_furane_phenolic": 4.0,
    "FW": 6.0,
    "FW_furane_phenolic": 4.0,
}

# Minimum bond shear strengths to thermoplastics linings, Table 4b (N/mm^2)
MIN_BOND_SHEAR = {
    "PVC-U": 7.0,
    "PP": 3.5,
    "PVDF": 5.0,
    "ECTFE/FEP/PFA": 5.0,
}

MIN_PEEL_STRENGTH = 5.0  # N/mm width, 7.7.1

MIN_LAMINATE_THICKNESS_MM = 3.0  # 8.5

GLASS_DENSITY_KG_M3 = 2560.0

# --- 8.2.4 / 8.2.5: strain limits ------------------------------------------

# Maximum lamina design strain, percent (8.2.4 a)
RESIN_MAX_DESIGN_STRAIN_PCT = {
    "furane": 0.10,
    "polyester": 0.23,
    "vinylester": 0.27,
}
# Only used for resin families not explicitly covered by 8.2.4; flagged as
# an assumption in the design output.
RESIN_MAX_DESIGN_STRAIN_FALLBACK_PCT = {
    "phenolic": 0.10,
    "epoxy": 0.23,
}

THERMOPLASTIC_LINER_MAX_DESIGN_STRAIN_PCT = {
    "PVC-U": 0.20,
}

# Maximum test strain, percent (8.2.5)
RESIN_MAX_TEST_STRAIN_PCT = {
    "furane": 0.133,
    "polyester": 0.30,
    "vinylester": 0.35,
}
RESIN_MAX_TEST_STRAIN_FALLBACK_PCT = {
    "phenolic": 0.133,
    "epoxy": 0.30,
}
THERMOPLASTIC_LINER_MAX_TEST_STRAIN_PCT = {
    "PVC-U": 0.26,
}

# --- 7.8.4.7 / Table 5: partial design factor A5 --------------------------

# reinforcement-resin system -> (short term, tension 10y, tension 50y,
#                                  flexural 10y, flexural 50y)
A5_TABLE = {
    "WR": (1.0, 1.25, 1.30, 1.50, 1.90),
    "CSM": (1.0, 2.00, 2.40, 2.00, 2.40),
    "FW_hoop": (1.0, 1.20, 1.30, 1.30, 1.40),
    "FW_axial": (1.0, 1.50, 1.60, 1.60, 1.70),
}

A5_MIN = 1.20  # 7.8.4.7, except for short-term loads

# --- Table 6: minimum design factors --------------------------------------

# design method -> minimum overall factor K, minimum buckling factor F
# "advanced": user-defined/high-grade test programme (Table 6, first column)
# "basic": minimum specified properties with 5 sample tests
TABLE6_MINIMUM = {
    "advanced": {"K": 4.0, "F": 2.7},
    "basic": {"K": 6.0, "F": 3.0},
}
# If A5 is not determined by the D.16 test programme, higher minima apply.
TABLE6_MINIMUM_A5_NOT_TESTED = {
    "advanced": {"K": 5.0, "F": 2.7},
    "basic": {"K": 8.0, "F": 4.0},
}

# A1 partial design factors (7.8.4.3)
A1_VALUES = {
    "historical_test_data_18m": 2.0,
    "historical_test_data_12m": 1.5,
    "sample_laminates_basic": 1.3,
    "vessel_cutouts_basic": 1.2,
    "sample_laminates_advanced": 1.1,
    "vessel_cutouts_advanced": 1.0,
    "historic_with_verification": 1.1,
}

MAX_A4 = 1.0  # 7.8.4.6

# --- 7.2: heat deflection temperature -------------------------------------

HDT_MARGIN_C = 20.0  # TS <= 60 C
HDT_MARGIN_HOT_C = 40.0  # TS > 60 C
