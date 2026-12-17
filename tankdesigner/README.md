# tankdesigner

Design, validation and pricing software for GRP tanks, following the
calculation clauses of **EN 13121-3:2008+A1:2010** (GRP tanks and vessels for
use above ground – Part 3: Design and workmanship). Supported tank types:

- **vertical** cylindrical tanks with flat, self-supporting, dished or conical
  bottoms and open, flat or conical tops,
- **horizontal** cylindrical vessels on two rigid saddles (10.11.2), fully
  supported if required (10.11.4), or buried underground with the UL 1316 load
  cases (earth cover, highway wheel load, groundwater, buoyancy),
- **rectangular** tanks with stiffened wall panels (10.10 / 10.9.5).

The tool reads a JSON specification, designs each tank section (shell, bottom,
knuckle, top cover), validates the design against the standard, prices it from
user-supplied raw-material rates and produces:

| Deliverable | Where |
|---|---|
| Layer sequence and laminate properties per section | design report, `result.json` |
| All validation checks with margin and clause reference | design report, web UI |
| Detailed pricing breakdown | pricing report |
| Customer quotation (abridged) | quotation |
| 2D GAD drawing | `gad.svg` |
| Editable design → re-run → new checks and price | web UI / CLI |

## Running the program

**Prerequisites:** Python 3.10 or newer. The web UI additionally needs
`fastapi` and `uvicorn` (installed by the `web` extra).

### Step 1 – open a terminal in the project folder

```bash
cd tankdesigner            # Linux / macOS
cd tankdesigner            # Windows (cmd or PowerShell)
```

### Step 2 – create the environment and install

Linux / macOS:

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[web,test]"
```

Windows:

```bat
py -3 -m venv .venv-win
.venv-win\Scripts\activate
pip install -e ".[web,test]"
```

### Step 3 – run it

**Option A – web interface (recommended):**

```bash
tankdesigner web                 # Linux/macOS: .venv/bin/tankdesigner web
```

then open http://127.0.0.1:8000 in a browser. Use the form and the layer editor,
press **Run design** (or **Suggest layers**), inspect the checks and pricing on
the right, and download the design report, pricing report, quotation and GAD.

**Option B – command line:**

```bash
# Linux / macOS
.venv/bin/tankdesigner default-spec --out tank.json
.venv/bin/tankdesigner validate --spec tank.json
.venv/bin/tankdesigner design --spec tank.json --out out

# Windows (with the venv activated)
tankdesigner default-spec --out tank.json
tankdesigner validate --spec tank.json
tankdesigner design --spec tank.json --out out
```

`design` writes `design_report.html`, `pricing_report.html`,
`quotation.html`, `gad.svg` and `result.json` into the output directory.
`validate` prints every check and exits with code 1 if any check fails.
`python -m tankdesigner ...` is equivalent to the `tankdesigner` command.

### Step 4 – run the tests (optional)

```bash
python -m pytest
coverage run -m pytest && coverage report
```

### Troubleshooting

- `tankdesigner: command not found` – either activate the environment or call
  the executable by path (`.venv/bin/tankdesigner`,
  `.venv-win\Scripts\tankdesigner.exe`).
- `cannot execute: required file not found` after moving or copying the project
  folder – a virtual environment contains absolute paths and cannot be
  relocated. Delete and recreate it:
  `rm -rf .venv && python3 -m venv .venv && .venv/bin/pip install -e ".[web,test]"`
  (Windows: `rmdir /s /q .venv-win`, then recreate as in Step 2).
- Port 8000 already in use – run `tankdesigner web --port 8080`.
- Windows without Python – use the standalone executable built with
  `packaging\build_windows.bat` (see [Windows](#windows)).

## CLI reference

```bash
# write an example specification
.venv/bin/tankdesigner default-spec --out tank.json

# full run: reports, GAD and result.json in ./out
.venv/bin/tankdesigner design --spec tank.json --out out

# assisted design: thicken failing sections symmetrically until checks pass
.venv/bin/tankdesigner design --spec tank.json --out out --auto-design

# print every check (exit code 1 if any check fails)
.venv/bin/tankdesigner validate --spec tank.json

# quotation only (add --word for an editable .docx as well)
.venv/bin/tankdesigner quote --spec tank.json --out out

# web interface
.venv/bin/tankdesigner web            # http://127.0.0.1:8000
```

## Web interface

`tankdesigner web` (or `uvicorn tankdesigner.web:app`) serves a three-page app:

- **Design** – edit geometry, design conditions, resin systems (each with its own
  HDT, elongation and price), section laminates, raw material prices and
  accessories, then run the design. Section laminates are edited as a row per
  layer (reinforcement dropdown, mass, number of layers, glass content, and only
  the fields relevant to that reinforcement: warp fraction for WR, winding
  angle for FW), with reordering, add/remove and a "Make symmetric" helper. Each
  row shows its calculated thickness and each section its total thickness.
  "Suggest layers" thickens failing sections symmetrically until every check
  passes. The current design can be downloaded as JSON and loaded back through
  "Upload design".
- **Pricing** – edit the calculated pricing: change quantities and unit prices,
  edit overhead/margin/packing/freight/tax percentages, hide or delete line
  items, and add new material, labour or accessory lines. Totals update live and
  the edited document can be downloaded as the pricing report.
- **Quotation** – prepare the customer quotation: reference, date, customer,
  attention, final order value (pre-filled from the pricing total and freely
  editable) and terms & conditions. The quotation downloads as HTML or as an
  editable Word (.docx) document.

The right-hand panel of the Design page shows the validation checks, pricing and
download buttons for the design report and GAD.

The API is stateless JSON:

```
GET  /api/default-spec
GET  /api/quotation-defaults
POST /api/design          {"diameter_mm": 2000, ...}   -> full result
POST /api/suggest                                      -> suggested spec + result
POST /api/reports/design | pricing | quotation         -> HTML (calculated)
POST /api/render/pricing | quotation                   -> HTML (edited data)
POST /api/render/quotation.docx                        -> Word document
POST /api/gad.svg                                      -> SVG
```

## Windows

The code is pure Python and runs unchanged on Windows. Three ways to use it:

### 1. Standalone executable (no Python needed at runtime)

On a Windows machine with Python 3.10+ installed:

```bat
cd tankdesigner
packaging\build_windows.bat
```

This creates `.venv-win`, installs the dependencies and produces
`dist\tankdesigner.exe` with the templates and web front end bundled in.

To run it:

- **Double-click `tankdesigner.exe`** – with no arguments the frozen exe starts
  the web UI and opens http://127.0.0.1:8000 in the browser.
- Or from a terminal: `tankdesigner.exe web --open` (leave the console open while
  using the UI), or `packaging\Start Tank Designer.bat` if it ships next to the exe.
- Command line use, e.g.
  `dist\tankdesigner.exe validate --spec examples\vertical_tank_open.json`.

The executable is a console program, not an installer: when started with
arguments it runs the command and exits, so the console window closing after a
one-shot command is normal. Keep it open (or use the bat) for the web server.

### 2. From the universal wheel

```bat
pip install tankdesigner-0.1.0-py3-none-any.whl
pip install fastapi "uvicorn[standard]"
tankdesigner web
```

### 3. From source

```bat
py -3 -m venv .venv-win
.venv-win\Scripts\activate
pip install -e ".[web,test]"
python -m pytest
tankdesigner web
```

Either way the web UI is at http://127.0.0.1:8000 and `python -m tankdesigner`
also works. The GitHub Actions workflow `tankdesigner-windows.yml` runs the test
suite and builds both artifacts on `windows-latest`.

## Specification format

See `examples/vertical_tank_open.json`. Key fields:

- Geometry: `tank_type` (`vertical`, `horizontal`, `rectangular`), `diameter_mm`,
  `width_mm` (rectangular), `shell_height_mm` (shell height, cylinder length for
  horizontal tanks, tank height for rectangular), `desired_capacity_l`,
  `knuckle_radius_mm`,
  `top_type` (`open`, `flat_cover` or `cone`), `top_edge_type` (`type1`/`type2`),
  `cone_slope_deg` (cone top slope from horizontal, default 15°).
- Design: `design_pressure_mpa`, `vacuum_pressure_mpa`, `liquid_density_kg_m3`,
  `desired_capacity_l`, `design_temperature_c`, `chemical_factor_a2`, `design_method`
  (`basic`/`advanced`), `a1_basis`, `a5_source` (`table`/`test`),
  `design_life_years`, `wind_pressure_kn_m2`, `snow_load_kn_m2`,
  `top_walkable`, `test_pressure_mpa`. Legacy `*_bar` fields are converted on load.
- Horizontal tanks: `saddle_angle_deg`, `saddle_width_mm`, `saddle_distance_mm`,
  `horizontal_support` (`saddles`/`full`), `end1_type`/`end2_type` (`flat`,
  `torispherical`, `hemispherical`, `ellipsoidal`) with laminates under
  `sections.end1` / `sections.end2`, and for underground installation
  `underground`, `burial_depth_mm`, `groundwater_depth_mm`,
  `soil_density_kg_m3`, `wheel_load_kn`, `anchor_capacity_kn`.
- `resins`: list of resin systems, each `{name, kind, density_kg_m3, hdt_c,
  elongation_at_break_pct, price_per_kg}`. Every layer references one by name
  through its `resin` field. A single legacy `resin` object is still accepted.
- `sections`: lists of layers under `shell`, `bottom`, `top`, `knuckle`.
  A layer is `{reinforcement: CSM|WR|FW|SM, mass_kg_m2, count, glass_content_pct,
  orientation, winding_angle_deg, warp_fraction, resin}`. `SM` is the 30 g/m²
  surface mat (glass content 100/11 %), normally the innermost and outermost
  layer of each laminate.
- `pricing`: glass prices per reinforcement type (CSM, WR and CR/FW) per kg,
  the flat hand-moulding rate per m² (applied only to hand-laid CSM/WR layers;
  filament winding carries no moulding charge), overhead/margin/tax percentages
  and currency. Each resin system carries its own price per kg.
- `accessories`: `[{name, quantity, unit_price}]`.
- `extra_sections`: additional sections of the design, e.g.
  `{name, kind: "stiffener_ring" | "custom", layers, count, ring_width_mm,
  ring_tip_width_mm, ring_depth_mm, area_m2, volume_l, holds_liquid}`.
  Stiffener rings are trapezoidal GRP rings; they also shorten the buckling
  length of the shell (10.3.5). Every section in the result reports its surface
  area, volume and whether its volume contributes to the liquid capacity –
  e.g. a cone top has a volume but does not hold liquid, while a sump flagged
  `holds_liquid` does.
- `shell_courses`: optional list of `{height_mm, layers}` replacing the single
  shell laminate. Heights must sum to `shell_height_mm`; each course is checked
  at the pressure of its lower edge.

## Calculations implemented

- 7.2 HDT requirement; 7.4 lamina thickness; Table 3 unit strengths/moduli.
  When several resin systems are used, each layer is evaluated with its own
  resin (density for thickness, Table 3 row for strength) and the design uses
  the lowest HDT and the strictest strain limit across them.
- 7.8.4 partial design factors A1–A5, K (Eq 4) and F (Eq 5).
- 8.2 allowable design strains, 8.2.5 test strain limits.
- 8.3/8.4 laminate design capacity (Eq 9, 10) and 8.4/8.5 laminate symmetry.
- Lay-up sequence: CSM binding layer between dissimilar reinforcements; FW
  layers may be stacked (workshop lay-up practice, 7.3/15.4).
- 10.2 shell membrane loads (Eq 11–14); 10.3 buckling (Eq 18, 21/22, 23);
  10.3.5 ring stiffener stiffness (Eq 24a).
- 10.6.1 flat bottom knuckle (Eq 43–52).
- 10.9.6 circular flat cover/pans (Eq 92, 96, 97).
- 10.4.5 conical covers (Eq 35–37): a 15° cone top has a half apex angle of 75°;
  outside the 60–75° range of 10.4.5.1 the cover is designed as a flat plate.
- 10.11.2 horizontal vessels on rigid saddles: beam moments (Eq 107–109), axial
  unit loads (Eq 110–114), stability (Eq 115/116), shear (Eq 117–119), saddle
  hoop load (Eq 121) and saddle horn (Eq 122–127) with Tables 13–16; each end is
  a separate section (flat, torispherical, hemispherical or ellipsoidal) designed
  per 10.9.6 / 10.5.2 with 10.5.3 buckling.
- 10.10 rectangular tanks: hydrostatic wall panels (Eq 86, 89, 90 with
  Table 10b), flat bottom and uniform-load top cover (Table 10a).

Every check in the output carries its clause/equation reference so a reviewer can
trace it back to the standard.

## Assumptions and limitations

- The shell is analysed as one uniform laminate at the most severe (bottom)
  pressure; multiple courses with different lay-ups are not yet modelled.
- Layer order is preserved and matters: the tensile capacity is a sum over the
  laminae, while the flexural modulus (Annex B.5) depends on each layer's
  distance from the mid-plane and therefore on the stacking sequence. The
  symmetry check enforces 8.5 for the structural laminate, and the lay-up
  sequence check enforces a CSM binding layer between dissimilar
  reinforcements (FW stacks excepted).
- "Suggest layers" is a heuristic: it adds symmetric layers to failing sections
  until the checks pass (or a limit is reached). It is not an optimiser – review
  the suggested lay-up.
- Contents are carried by the base, so they are excluded from shell axial
  compression; wind, snow and access loads are treated as short-term.
- Filament winding outside 85–90° is extrapolated by cos²/sin² projection.
- Surface mat (SM 30) is not listed in Table 3; its structural contribution is
  evaluated with the CSM row. It is included in laminate thickness and mass.
- The knuckle `k_n` in Eq 46 uses the first term only (conservative).
- Test pressure defaults to 1,5 × PS + hydrostatic if not supplied; confirm with
  EN 13121-3 Annex C before testing.
- Stiffener rings are modelled as trapezoidal GRP rings: I is taken about the
  centroidal axis parallel to the shell surface and D_s ≈ D. Custom sections
  use the area and volume supplied by the user.
- Liquid capacity is the sum of the volumes of sections flagged as holding
  liquid; the shell contributes at the liquid level, a cone top or ring
  contributes nothing. Material volumes (plates, rings) are area × thickness.
  The design liquid level is derived from `desired_capacity_l` (capped at the
  shell height) and the `GLOBAL-CAPACITY` check requires the actual capacity
  to be at least the desired capacity.
- Laminate symmetry (8.4/8.5) is reported as an advisory only, not a blocking
  check: symmetry is good practice but many GRP tanks are not symmetric, and
  unsymmetrical laminates would require measured elastic properties (Annex B.1)
  for a rigorous analysis.
- Horizontal vessels use two rigid saddles and flat ends (h = 0); flexible
  supports/slings (10.11.3) and saddle ring details are not covered.
- Rectangular wall panels use edge case A coefficients; stiffening ribs
  (10.10.2) are not designed automatically.
- Underground horizontal tanks are checked against two external-load
  scenarios, both of which must be satisfied: (1) the UL 1316:2018 buried-tank
  load case (Section 18) - burial depth of at least 2,13 m, flooding to grade
  and a 17,9 kPa vacuum on an empty tank; (2) earth cover plus the HS-20
  highway wheel load. A buoyancy check compares the anchor capacity with the
  uplift. UL 1316 specifies qualification tests; the resulting loads are
  checked here with the EN 13121-3 resistance equations.
- This is a design aid, not a substitute for independent review and the
  manufacturer's quality system.

## Customising documents

Reports are Jinja templates in `src/tankdesigner/templates/`. Override them
without touching the code by pointing `--templates` (CLI) or the
`TANKDESIGNER_TEMPLATES` environment variable at your own directory that contains
files with the same names (`design_report.html.j2`, `pricing_report.html.j2`,
`quotation.html.j2`). The Word quotation is generated by
`docx_export.py` (a small hand-written OOXML writer, no extra dependency).

## Tests

```bash
.venv/bin/python -m pytest          # unit + integration
.venv/bin/coverage run -m pytest && .venv/bin/coverage report
```

`tests/unit` covers the laminate engine, design factors, pricing, models, report
rendering and GAD; `tests/integration` covers the CLI end-to-end, the FastAPI
endpoints and the full design pipeline.

## Project layout

```
src/tankdesigner/
  models.py         input and result dataclasses
  standards.py      numeric tables from EN 13121-3
  laminate.py       lamina/laminate properties (Clause 7, Annex B)
  design_factors.py A1–A5, K, F, HDT
  design.py         shell/bottom/knuckle/top analysis and checks
  checks.py         check result helpers
  pricing.py        cost build-up
  gad.py            SVG general arrangement drawing
  reports.py        Jinja rendering
  service.py        pipeline orchestration + example spec
  cli.py            command line
  web.py            FastAPI app
  templates/        editable report templates
  static/           web front end
```
