/* GRP Tank Designer front end – plain ES2017, no framework. */
"use strict";

const $ = (id) => document.getElementById(id);
let lastRun = null;

const CORE_SECTION_SETS = {
  vertical: [
    { key: "shell", label: "Shell" },
    { key: "bottom", label: "Bottom" },
    { key: "top", label: "Top cover" },
    { key: "knuckle", label: "Knuckle" },
  ],
  horizontal: [
    { key: "shell", label: "Shell" },
    { key: "end1", label: "End 1" },
    { key: "end2", label: "End 2" },
  ],
  rectangular: [
    { key: "shell", label: "Side walls" },
    { key: "bottom", label: "Bottom" },
    { key: "top", label: "Top cover" },
  ],
};

function sectionDefs() {
  return CORE_SECTION_SETS[text("tank-type")] || CORE_SECTION_SETS.vertical;
}

const REINFORCEMENT_DEFAULTS = {
  CSM: { mass_g: 450, glass: 30 },
  WR: { mass_g: 610, glass: 50 },
  FW: { mass_g: 600, glass: 65 },
  SM: { mass_g: 30, glass: 100 / 11 },
};

/* Standard glass products (mass in g/m²).  ``angle`` fixes the winding
   angle for CR HOOP; CR HELIX leaves it to the user. */
const REINFORCEMENT_PRODUCTS = [
  { label: "SM 30", reinforcement: "SM", mass_g: 30 },
  { label: "CSM 300", reinforcement: "CSM", mass_g: 300 },
  { label: "CSM 450", reinforcement: "CSM", mass_g: 450 },
  { label: "CSM 600", reinforcement: "CSM", mass_g: 600 },
  { label: "WR 610", reinforcement: "WR", mass_g: 610 },
  { label: "WR 810", reinforcement: "WR", mass_g: 810 },
  { label: "CR HOOP 500", reinforcement: "FW", mass_g: 500, angle: 90 },
  { label: "CR HOOP 1000", reinforcement: "FW", mass_g: 1000, angle: 90 },
  { label: "CR HELIX 500", reinforcement: "FW", mass_g: 500 },
  { label: "CR HELIX 1000", reinforcement: "FW", mass_g: 1000 },
];

const GLASS_DENSITY_KG_M3 = 2560;

const PRICING_FIELDS = {
  glass_price_csm300_per_kg: "price-glass-csm300",
  glass_price_csm450_per_kg: "price-glass-csm450",
  glass_price_csm600_per_kg: "price-glass-csm600",
  glass_price_wr610_per_kg: "price-glass-wr610",
  glass_price_wr810_per_kg: "price-glass-wr810",
  glass_price_cr_per_kg: "price-glass-cr",
  glass_price_sm_per_kg: "price-glass-sm",
  hand_moulding_rate_per_m2: "moulding-rate",
  overhead_pct: "overhead",
  margin_pct: "margin",
  packing_pct: "packing",
  freight_flat: "freight",
  tax_pct: "tax",
};

/* Layer rows live here while editing: {reinforcement, mass_g, count, glass, warp, angle, resin} */
let layerState = { shell: [], bottom: [], top: [], knuckle: [] };
/* Resin systems: {name, kind, density, hdt, elong, price} */
let resinState = [];
/* Accessories: {name, quantity, unitPrice} */
let accessoryState = [];
/* Additional sections: {key, name, kind, count, ringWidth, ringTipWidth, ringDepth, area, volume, holdsLiquid} */
let extraSections = [];
let extraSeq = 0;
/* Additional shell courses above the first: {key, height} */
let shellCourses = [];
let courseSeq = 0;

/* ---------------------------------------------------------------- helpers */

function num(id, fallback = 0) {
  const value = parseFloat($(id).value);
  return Number.isFinite(value) ? value : fallback;
}

function text(id) {
  return $(id).value;
}

function toggleConeSlope() {
  const visible =
    text("tank-type") === "vertical" && $("top-type").value === "cone";
  $("cone-slope-label").classList.toggle("hidden", !visible);
  refreshSectionParams();
}

function toggleBottomSlope() {
  const visible =
    text("tank-type") === "vertical" && $("bottom-type").value === "conical";
  $("bottom-slope-label").classList.toggle("hidden", !visible);
  refreshSectionParams();
}

function toggleTankTypeFields() {
  const type = text("tank-type");
  ensureSectionState();
  $("width-label").classList.toggle("hidden", type !== "rectangular");
  $("horizontal-support-label").classList.toggle("hidden", type !== "horizontal");
  $("end1-type-label").classList.toggle("hidden", type !== "horizontal");
  $("end2-type-label").classList.toggle("hidden", type !== "horizontal");
  $("underground-label").classList.toggle("hidden", type !== "horizontal");
  $("underground-fields").classList.toggle(
    "hidden",
    type !== "horizontal" || !$("underground").checked
  );
  $("saddle-fields").classList.toggle(
    "hidden",
    type !== "horizontal" || $("horizontal-support").value === "full"
  );
  $("bottom-type-label").classList.toggle("hidden", type !== "vertical");
  $("knuckle-label").classList.toggle("hidden", type !== "vertical");
  $("top-type-label").classList.toggle("hidden", type === "horizontal");
  $("top-edge-label").classList.toggle("hidden", type === "horizontal");
  $("diameter-label").textContent =
    type === "rectangular" ? "Length L (mm)" : "Diameter D (mm)";
  $("height-label").textContent =
    type === "horizontal"
      ? "Cylinder length L (mm)"
      : type === "rectangular"
        ? "Height H (mm)"
        : "Shell height H (mm)";
  toggleConeSlope();
  toggleBottomSlope();
  renderSectionEditors();
}

function ensureSectionState() {
  for (const def of sectionDefs()) {
    if (!layerState[def.key]) {
      const fallback = layerState.top || layerState.shell || [];
      layerState[def.key] = fallback.map((row) => ({ ...row }));
    }
  }
}

function esc(value) {
  return String(value).replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

function rowFromLayer(layer) {
  return {
    reinforcement: String(layer.reinforcement || "CSM").toUpperCase(),
    mass_g: (layer.mass_kg_m2 ?? 0.45) * 1000,
    count: layer.count ?? 1,
    glass: layer.glass_content_pct ?? 30,
    warp: 0.5, // fixed, not user editable
    angle: layer.winding_angle_deg ?? 90,
    resin: layer.resin ?? "",
  };
}

function layerFromRow(row) {
  return {
    reinforcement: row.reinforcement,
    mass_kg_m2: row.mass_g / 1000,
    count: Math.max(1, Math.round(row.count)),
    glass_content_pct: row.glass,
    orientation:
      row.reinforcement === "CSM" ? "isotropic" : row.reinforcement === "WR" ? "hoop" : "wound",
    winding_angle_deg: row.angle,
    warp_fraction: 0.5,
    resin: row.resin,
  };
}

function rowFromResin(resin) {
  return {
    name: resin.name ?? "Resin",
    kind: resin.kind ?? "polyester",
    density: resin.density_kg_m3 ?? 1200,
    hdt: resin.hdt_c ?? 70,
    elong: resin.elongation_at_break_pct ?? 2.5,
    price: resin.price_per_kg ?? 250,
  };
}

function resinFromRow(row) {
  return {
    name: row.name,
    kind: row.kind,
    density_kg_m3: row.density,
    hdt_c: row.hdt,
    elongation_at_break_pct: row.elong,
    price_per_kg: row.price,
  };
}

function resinByName(name) {
  return (
    resinState.find((r) => r.name === name) ||
    resinState[0] || { name: "Resin", density: 1200 }
  );
}

function rowFromAccessory(accessory) {
  return {
    name: accessory.name ?? "",
    quantity: accessory.quantity ?? 1,
    unitPrice: accessory.unit_price ?? 0,
  };
}

function accessoryFromRow(row) {
  return { name: row.name, quantity: row.quantity, unit_price: row.unitPrice };
}

function reconcileLayerResins() {
  const names = new Set(resinState.map((r) => r.name));
  const fallback = resinState[0]?.name ?? "";
  for (const rows of Object.values(layerState)) {
    for (const row of rows) {
      if (!names.has(row.resin)) row.resin = fallback;
    }
  }
}

function signature(row) {
  return JSON.stringify([row.reinforcement, row.mass_g, row.glass, row.warp, row.angle]);
}

function expandRows(rows) {
  const flat = [];
  for (const row of rows) for (let i = 0; i < row.count; i += 1) flat.push({ ...row, count: 1 });
  return flat;
}

function compressRows(flat) {
  const out = [];
  for (const row of flat) {
    const last = out[out.length - 1];
    if (last && signature(last) === signature(row)) last.count += 1;
    else out.push({ ...row, count: 1 });
  }
  return out;
}

function symmetryInfo(rows) {
  const flat = expandRows(rows);
  let mismatches = 0;
  for (let i = 0; i < Math.floor(flat.length / 2); i += 1) {
    if (signature(flat[i]) !== signature(flat[flat.length - 1 - i])) mismatches += 1;
  }
  return { symmetric: mismatches === 0, mismatches, total: flat.length };
}

function makeSymmetric(rows) {
  const flat = expandRows(rows);
  if (!flat.length) return rows;
  const half = flat.slice(0, Math.ceil(flat.length / 2));
  const mirrored = half.concat(half.slice(0, flat.length - half.length).reverse());
  return compressRows(mirrored);
}

/* Lay-up rule: CSM binds dissimilar reinforcement types; FW may follow FW. */
function sequenceInfo(rows) {
  const flat = expandRows(rows).map((row) => row.reinforcement);
  const violations = [];
  for (let i = 0; i < flat.length - 1; i += 1) {
    const a = flat[i];
    const b = flat[i + 1];
    if (a !== "CSM" && b !== "CSM" && !(a === "FW" && b === "FW")) {
      violations.push(`${a}/${b}`);
    }
  }
  return { valid: violations.length === 0, violations };
}

function resinDensityFor(row) {
  return resinByName(row.resin).density || 1200;
}

function laminaThicknessMm(row, density = null) {
  const rho = density ?? resinDensityFor(row);
  const perKg =
    1000 * (1 / GLASS_DENSITY_KG_M3 + (100 - row.glass) / (row.glass * rho));
  return perKg * (row.mass_g / 1000) * row.count;
}

function sectionThicknessMm(rows) {
  return rows.reduce((sum, row) => sum + laminaThicknessMm(row), 0);
}

/* ------------------------------------------------------------- collection */

function collectSpec() {
  const sections = {};
  for (const def of sectionDefs()) {
    const layers = layerState[def.key].map(layerFromRow);
    if (layers.length) sections[def.key] = layers;
  }

  const spec = {
    project: {
      name: text("project-name"),
      customer: text("project-customer"),
      vendor: text("project-vendor"),
      location: text("project-location"),
      document_no: text("project-doc"),
      revision: text("project-rev"),
      date: new Date().toISOString().slice(0, 10),
    },
    diameter_mm: num("diameter"),
    width_mm: num("width", 1000),
    shell_height_mm: num("height"),
    tank_type: text("tank-type"),
    saddle_angle_deg: num("saddle-angle", 120),
    saddle_width_mm: num("saddle-width", 200),
    saddle_distance_mm:
      $("saddle-distance").value === "" ? null : num("saddle-distance"),
    horizontal_support: text("horizontal-support"),
    underground: $("underground").checked,
    burial_depth_mm: num("burial-depth", 2130),
    groundwater_depth_mm:
      $("groundwater-depth").value === "" ? null : num("groundwater-depth"),
    soil_density_kg_m3: num("soil-density", 1800),
    wheel_load_kn: num("wheel-load", 71.2),
    anchor_capacity_kn: num("anchor-capacity", 0),
    desired_capacity_l:
      $("desired-capacity").value === "" ? null : num("desired-capacity"),
    knuckle_radius_mm: num("knuckle"),
    bottom_type: text("bottom-type"),
    bottom_cone_slope_deg: num("bottom-cone-slope", 15),
    top_type: text("top-type"),
    top_edge_type: text("top-edge"),
    end1_type: text("end1-type"),
    end2_type: text("end2-type"),
    cone_slope_deg: num("cone-slope", 15),
    design_pressure_mpa: num("pressure"),
    vacuum_pressure_mpa: num("vacuum"),
    liquid_density_kg_m3: num("density"),
    design_temperature_c: num("temperature"),
    chemical_factor_a2: num("a2", 1.15),
    design_method: text("method"),
    a1_basis: text("a1"),
    a5_source: text("a5-source"),
    design_life_years: num("life", 10),
    thermoplastic_liner: text("liner") || null,
    wind_pressure_kn_m2: num("wind"),
    snow_load_kn_m2: num("snow"),
    top_walkable: $("walkable").checked,
    test_pressure_mpa: $("test-pressure").value === "" ? null : num("test-pressure"),
    resins: resinState.map(resinFromRow),
    sections,
    extra_sections: extraSections.map((s) => ({
      name: s.name,
      kind: s.kind,
      count: s.count,
      ring_width_mm: s.ringWidth,
      ring_tip_width_mm: s.ringTipWidth,
      ring_depth_mm: s.ringDepth,
      ring_position: s.ringPosition,
      area_m2: s.kind === "custom" ? s.area : null,
      volume_l: s.kind === "custom" ? s.volume : null,
      holds_liquid: !!s.holdsLiquid,
      layers: (layerState[s.key] || []).map(layerFromRow),
    })),
    shell_courses: shellCourses.length
      ? [
          {
            height_mm: Math.max(
              num("height") - shellCourses.reduce((sum, c) => sum + c.height, 0),
              0
            ),
            layers: layerState.shell.map(layerFromRow),
          },
          ...shellCourses.map((c) => ({
            height_mm: c.height,
            layers: (layerState[c.key] || []).map(layerFromRow),
          })),
        ]
      : [],
    accessories: accessoryState.map(accessoryFromRow),
    pricing: { currency: text("currency") },
  };
  for (const [key, id] of Object.entries(PRICING_FIELDS)) {
    spec.pricing[key] = num(id);
  }
  return spec;
}

/* ------------------------------------------------------------------ form */

function fillForm(spec) {
  $("project-name").value = spec.project?.name ?? "";
  $("project-customer").value = spec.project?.customer ?? "";
  $("project-vendor").value = spec.project?.vendor ?? "";
  $("project-location").value = spec.project?.location ?? "";
  $("project-doc").value = spec.project?.document_no ?? "";
  $("project-rev").value = spec.project?.revision ?? "0";

  $("diameter").value = spec.diameter_mm;
  $("height").value = spec.shell_height_mm;
  $("tank-type").value = spec.tank_type ?? "vertical";
  $("width").value = spec.width_mm ?? 1000;
  $("saddle-angle").value = spec.saddle_angle_deg ?? 120;
  $("saddle-width").value = spec.saddle_width_mm ?? 200;
  $("saddle-distance").value = spec.saddle_distance_mm ?? "";
  $("horizontal-support").value = spec.horizontal_support ?? "saddles";
  $("underground").checked = !!spec.underground;
  $("burial-depth").value = spec.burial_depth_mm ?? 2130;
  $("groundwater-depth").value = spec.groundwater_depth_mm ?? "";
  $("soil-density").value = spec.soil_density_kg_m3 ?? 1800;
  $("wheel-load").value = spec.wheel_load_kn ?? 71.2;
  $("anchor-capacity").value = spec.anchor_capacity_kn ?? 0;
  toggleTankTypeFields();
  $("desired-capacity").value = spec.desired_capacity_l ?? "";
  $("knuckle").value = spec.knuckle_radius_mm;
  $("bottom-type").value = spec.bottom_type ?? "flat_supported";
  $("bottom-cone-slope").value = spec.bottom_cone_slope_deg ?? 15;
  toggleBottomSlope();
  $("top-type").value = spec.top_type;
  $("end1-type").value = spec.end1_type ?? "flat";
  $("end2-type").value = spec.end2_type ?? "flat";
  $("cone-slope").value = spec.cone_slope_deg ?? 15;
  toggleConeSlope();
  $("top-edge").value = spec.top_edge_type ?? "type1";

  $("pressure").value = spec.design_pressure_mpa;
  $("vacuum").value = spec.vacuum_pressure_mpa;
  $("density").value = spec.liquid_density_kg_m3;
  $("temperature").value = spec.design_temperature_c;
  $("a2").value = spec.chemical_factor_a2;
  $("method").value = spec.design_method;
  $("a1").value = spec.a1_basis;
  $("a5-source").value = spec.a5_source ?? "table";
  $("life").value = spec.design_life_years;
  $("liner").value = spec.thermoplastic_liner ?? "";
  $("wind").value = spec.wind_pressure_kn_m2 ?? 0;
  $("snow").value = spec.snow_load_kn_m2 ?? 0;
  $("walkable").checked = !!spec.top_walkable;
  $("test-pressure").value = spec.test_pressure_mpa ?? "";

  resinState = (spec.resins ?? (spec.resin ? [spec.resin] : [])).map(rowFromResin);
  if (!resinState.length) {
    resinState = [{ name: "Resin 1", kind: "polyester", density: 1200, hdt: 70, elong: 2.5, price: 250 }];
  }
  renderResinEditors();

  layerState = {};
  for (const def of sectionDefs()) {
    let layers = spec.sections[def.key];
    if (!layers && def.key === "end1") layers = spec.sections.top;
    if (!layers && def.key === "end2") layers = spec.sections.top;
    layerState[def.key] = (layers ?? []).map(rowFromLayer);
  }
  extraSections = [];
  extraSeq = 0;
  for (const extra of spec.extra_sections ?? []) {
    extraSeq += 1;
    const key = `extra-${extraSeq}`;
    extraSections.push({
      key,
      name: extra.name,
      kind: extra.kind,
      count: extra.count ?? 1,
      ringWidth: extra.ring_width_mm ?? 100,
      ringTipWidth: extra.ring_tip_width_mm ?? 60,
      ringDepth: extra.ring_depth_mm ?? 20,
      ringPosition: extra.ring_position ?? "intermediate",
      area: extra.area_m2 ?? 0,
      volume: extra.volume_l ?? 0,
      holdsLiquid: !!extra.holds_liquid,
    });
    layerState[key] = (extra.layers ?? []).map(rowFromLayer);
  }
  // The first shell course is the core Shell block; the rest are extra blocks.
  shellCourses = [];
  courseSeq = 0;
  for (const course of (spec.shell_courses ?? []).slice(1)) {
    courseSeq += 1;
    const key = `course-${courseSeq}`;
    shellCourses.push({ key, height: course.height_mm });
    layerState[key] = (course.layers ?? []).map(rowFromLayer);
  }
  reconcileLayerResins();
  renderSectionEditors();

  accessoryState = (spec.accessories ?? []).map(rowFromAccessory);
  renderAccessoryEditors();

  $("currency").value = spec.pricing.currency;
  for (const [key, id] of Object.entries(PRICING_FIELDS)) {
    $(id).value = spec.pricing[key];
  }
}

/* --------------------------------------------------------- layer editor */

const MASS_OPTIONS = [300, 450, 600, 900, 1200];

function findProduct(row) {
  return REINFORCEMENT_PRODUCTS.find(
    (p) => p.reinforcement === row.reinforcement && p.mass_g === row.mass_g
  );
}

function reinforcementOptions(row) {
  const match = findProduct(row);
  const options = REINFORCEMENT_PRODUCTS.map((p) => {
    const value = `${p.reinforcement}|${p.mass_g}`;
    return `<option value="${value}"${match === p ? " selected" : ""}>${p.label}</option>`;
  });
  if (!match) {
    options.unshift(
      `<option value="${row.reinforcement}|${row.mass_g}" selected>${row.reinforcement} ${row.mass_g} g/m² (custom)</option>`
    );
  }
  return options.join("");
}

function layerRowHtml(section, row, index) {
  const product = findProduct(row);
  let extra;
  if (row.reinforcement === "WR") {
    extra = `<span class="hint" title="fixed">warp 0,5</span>`;
  } else if (row.reinforcement === "FW") {
    const angleLocked = product && product.angle !== undefined ? " disabled" : "";
    extra = `<label class="mini">winding angle °
      <input type="number" step="5" min="0" max="90" data-section="${section}"
             data-index="${index}" data-field="angle" value="${row.angle}"${angleLocked}></label>`;
  } else {
    extra = `<span class="hint">isotropic</span>`;
  }
  const options = reinforcementOptions(row);
  const resinOptions = resinState
    .map((r) => `<option${r.name === row.resin ? " selected" : ""}>${esc(r.name)}</option>`)
    .join("");
  const attrs = `data-section="${section}" data-index="${index}"`;
  return `<tr>
    <td class="seq">${index + 1}</td>
    <td><select ${attrs} data-field="reinforcement">${options}</select></td>
    <td><select ${attrs} data-field="resin">${resinOptions}</select></td>
    <td><input type="number" list="mass-options" min="0" step="50" ${attrs}
               data-field="mass_g" value="${row.mass_g}"${product ? ' disabled title="fixed for the selected product"' : ""}></td>
    <td><input type="number" min="1" step="1" ${attrs} data-field="count" value="${row.count}"></td>
    <td><input type="number" min="1" max="99" step="1" ${attrs} data-field="glass"
               value="${Math.round(row.glass * 10000) / 10000}" disabled title="fixed glass content"></td>
    <td>${extra}</td>
    <td class="num" data-thickness="${section}:${index}">${laminaThicknessMm(row).toFixed(2)}</td>
    <td class="row-actions">
      <button type="button" title="move up" data-action="up" ${attrs}>↑</button>
      <button type="button" title="move down" data-action="down" ${attrs}>↓</button>
      <button type="button" title="remove" data-action="remove" ${attrs}>✕</button>
    </td>
  </tr>`;
}

function symmetryBadgeHtml(rows) {
  if (!rows.length) return `<span class="sym" data-badge="symmetry">empty</span>`;
  const info = symmetryInfo(rows);
  if (info.symmetric) return `<span class="sym ok" data-badge="symmetry">symmetric</span>`;
  return `<span class="sym warn" data-badge="symmetry">not symmetric (${info.mismatches} pair${info.mismatches > 1 ? "s" : ""})</span>`;
}

function sequenceBadgeHtml(rows) {
  if (!rows.length) return "";
  const info = sequenceInfo(rows);
  if (info.valid) return `<span class="sym ok" data-badge="sequence">layup ok</span>`;
  const kinds = [...new Set(info.violations)].join(", ");
  return `<span class="sym warn" data-badge="sequence">CSM required: ${kinds}</span>`;
}

function layerTableHtml(section, rows) {
  if (!rows.length) return `<p class="hint">No layers in this section.</p>`;
  return `<table class="layer-table">
      <thead><tr><th>#</th><th>Reinforcement</th><th>Resin</th><th>Mass g/m²</th><th>Layers</th>
      <th>Glass %</th><th>Extra</th><th class="num">t mm</th><th></th></tr></thead>
      <tbody>${rows.map((row, i) => layerRowHtml(section, row, i)).join("")}</tbody>
    </table>`;
}

function paramsInner(pairs) {
  return pairs
    .map(([k, v]) => `<span class="chip"><b>${esc(k)}</b> ${esc(String(v))}</span>`)
    .join("");
}

function designLiquidLevel() {
  const diameter = num("diameter");
  const height = num("height");
  const field = $("desired-capacity");
  const desired = field && field.value !== "" ? parseFloat(field.value) : null;
  if (desired === null || !Number.isFinite(desired)) return height;
  const area = Math.PI * (diameter / 2) ** 2;
  return area > 0 ? Math.min((desired * 1e6) / area, height) : 0;
}

function sectionParamPairs(section) {
  const D = num("diameter");
  const pairs = [];
  if (section === "shell" || section.startsWith("course-")) {
    const type = text("tank-type");
    pairs.push([
      "shape",
      type === "horizontal" ? "horizontal cylinder" : type === "rectangular" ? "flat panels" : "cylinder",
    ]);
    if (type === "horizontal") {
      pairs.push(["support", text("horizontal-support") === "full" ? "fully supported" : "two saddles"]);
    }
    const extraHeight = shellCourses.reduce((sum, c) => sum + c.height, 0);
    const height =
      section === "shell"
        ? Math.max(num("height") - extraHeight, 0)
        : shellCourses.find((c) => c.key === section)?.height ?? 0;
    pairs.push(["Ø", `${fmt(D, 0)} mm`], ["h", `${fmt(height, 0)} mm`]);
    if (section === "shell") pairs.push(["LL", `${fmt(designLiquidLevel(), 0)} mm`]);
  } else if (section === "bottom") {
    const shapes = {
      flat_supported: "flat (supported)",
      flat_self_supporting: "flat (self-supporting)",
      dished: "dished",
      conical: "cone",
    };
    pairs.push(["shape", shapes[text("bottom-type")] || text("bottom-type")]);
    pairs.push(["Ø", `${fmt(D, 0)} mm`]);
  } else if (section === "end1" || section === "end2") {
    pairs.push(["shape", text(`${section}-type`)], ["Ø", `${fmt(D, 0)} mm`]);
  } else if (section === "top") {
    if (text("tank-type") === "horizontal") {
      pairs.push(["shape", "flat circular ends"], ["Ø", `${fmt(D, 0)} mm`]);
    } else if (text("top-type") === "cone") {
      pairs.push(["shape", "cone"], ["Ø", `${fmt(D, 0)} mm`]);
      const slope = num("cone-slope", 15);
      pairs.push(["slope", `${fmt(slope, 0)}°`], ["Φ", `${fmt(90 - slope, 0)}°`]);
    } else {
      pairs.push(["shape", "flat circular"], ["Ø", `${fmt(D, 0)} mm`], ["edge", text("top-edge")]);
    }
  } else if (section === "knuckle") {
    pairs.push(["shape", "fillet"], ["Ø", `${fmt(D, 0)} mm`], ["r", `${fmt(num("knuckle"), 0)} mm`]);
  } else {
    const extra = extraSections.find((s) => s.key === section);
    if (extra) {
      pairs.push(["shape", extra.kind === "stiffener_ring" ? "trapezoid ring" : "custom"], ["Ø", `${fmt(D, 0)} mm`], ["count", extra.count]);
      if (extra.kind === "stiffener_ring") {
        const area = ((extra.ringWidth + extra.ringTipWidth) / 2) * extra.ringDepth;
        const secondMoment =
          (extra.ringDepth ** 3 *
            (extra.ringWidth ** 2 +
              4 * extra.ringWidth * extra.ringTipWidth +
              extra.ringTipWidth ** 2)) /
          (36 * (extra.ringWidth + extra.ringTipWidth));
        pairs.push(
          ["base/tip", `${fmt(extra.ringWidth, 0)}/${fmt(extra.ringTipWidth, 0)} mm`],
          ["depth", `${fmt(extra.ringDepth, 0)} mm`],
          ["A", `${fmt(area, 0)} mm²`],
          ["I", `${fmt(secondMoment, 0)} mm⁴`]
        );
      } else {
        pairs.push(
          ["area", `${fmt(extra.area, 2)} m²`],
          ["vol", `${fmt(extra.volume, 1)} L`],
          ["liquid", extra.holdsLiquid ? "yes" : "no"]
        );
      }
    }
  }
  return pairs;
}

function sectionParamsHtml(section) {
  const extra = extraSections.find((s) => s.key === section);
  const diagram =
    extra && extra.kind === "stiffener_ring"
      ? `<div class="ring-diagram-wrap" data-ring-diagram="${extra.key}">${ringDiagramSvg(extra)}</div>`
      : "";
  return `<div class="params" data-params="${section}">${paramsInner(sectionParamPairs(section))}</div>${diagram}`;
}

function refreshSectionParams() {
  for (const element of document.querySelectorAll("[data-params]")) {
    element.innerHTML = paramsInner(sectionParamPairs(element.dataset.params));
  }
}

function sectionBlockHtml(section, labelHtml, rows) {
  return `<div class="laminate-block" data-block="${section}">
      <div class="laminate-head">
        ${labelHtml}
        ${symmetryBadgeHtml(rows)}
        ${sequenceBadgeHtml(rows)}
        <span class="thick" data-total-thickness="${section}">t = ${sectionThicknessMm(rows).toFixed(2)} mm</span>
        <span class="spacer"></span>
        <button class="btn small" type="button" data-action="mirror" data-section="${section}">Make symmetric</button>
        <button class="btn small" type="button" data-action="add" data-section="${section}">+ Add layer</button>
      </div>
      ${sectionParamsHtml(section)}
      ${layerTableHtml(section, rows)}
    </div>`;
}

function ringDiagramSvg(extra) {
  const b1 = extra.ringWidth || 1;
  const b2 = extra.ringTipWidth || 1;
  const h = extra.ringDepth || 1;
  const thickness = sectionThicknessMm(layerState[extra.key] || []);
  const scale = 74 / Math.max(b1, b2, h);
  const shellX = 64;
  const cy = 76;
  const hb1 = (b1 * scale) / 2;
  const hb2 = (b2 * scale) / 2;
  const depth = h * scale;
  const x2 = shellX + depth;
  const wall = Math.max(2, thickness * scale);
  const arrow = `rarrow-${extra.key}`;
  const hatch = `rhatch-${extra.key}`;
  return `<svg class="ring-diagram" viewBox="0 0 310 160" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Trapezoid stiffener parameters">
    <defs>
      <marker id="${arrow}" markerWidth="7" markerHeight="7" refX="3.5" refY="3.5" orient="auto">
        <path d="M0,1 L6,3.5 L0,6 z" fill="#333"/>
      </marker>
      <pattern id="${hatch}" width="5" height="5" patternUnits="userSpaceOnUse">
        <path d="M0,5 L5,0" stroke="#8aa0b8" stroke-width="0.8"/>
      </pattern>
    </defs>
    <rect x="${shellX - 14}" y="14" width="14" height="132" fill="url(#${hatch})" stroke="#1f3b5c"/>
    <text x="${shellX - 7}" y="10" font-size="9" text-anchor="middle" fill="#5b6b7c">shell</text>
    <path d="M ${shellX} ${cy - hb1} L ${x2} ${cy - hb2} L ${x2} ${cy + hb2} L ${shellX} ${cy + hb1}"
          fill="none" stroke="#1f3b5c" stroke-width="${wall.toFixed(1)}" stroke-linejoin="round"/>
    <line x1="${shellX - 26}" y1="${cy - hb1}" x2="${shellX - 26}" y2="${cy + hb1}"
          stroke="#333" marker-start="url(#${arrow})" marker-end="url(#${arrow})"/>
    <text x="${shellX - 32}" y="${cy + 3}" font-size="9" text-anchor="end" fill="#1f2a37">b₁ = ${fmt(b1, 0)}</text>
    <line x1="${x2 + 22}" y1="${cy - hb2}" x2="${x2 + 22}" y2="${cy + hb2}"
          stroke="#333" marker-start="url(#${arrow})" marker-end="url(#${arrow})"/>
    <text x="${x2 + 28}" y="${cy + 3}" font-size="9" fill="#1f2a37">b₂ = ${fmt(b2, 0)}</text>
    <line x1="${shellX}" y1="${cy + Math.max(hb1, hb2) + 20}" x2="${x2}" y2="${cy + Math.max(hb1, hb2) + 20}"
          stroke="#333" marker-start="url(#${arrow})" marker-end="url(#${arrow})"/>
    <text x="${(shellX + x2) / 2}" y="${cy + Math.max(hb1, hb2) + 33}" font-size="9" text-anchor="middle" fill="#1f2a37">h = ${fmt(h, 0)} mm</text>
    <text x="${x2 + 8}" y="${cy - hb2 - 6}" font-size="9" fill="#1f2a37">t = ${fmt(thickness, 2)} mm</text>
    <text x="${shellX - 14}" y="156" font-size="9" fill="#5b6b7c">thin-walled membrane · b₁ base · b₂ tip · h depth · t laminate thickness · ${esc(extra.ringPosition === "top_edge" ? "top edge" : "intermediate")}</text>
  </svg>`;
}

function extraLabelHtml(extra) {
  const isRing = extra.kind === "stiffener_ring";
  const geometry = isRing
    ? `<label class="mini">position
         <select data-extra="${extra.key}" data-efield="ringPosition">
           <option value="intermediate"${(extra.ringPosition || "intermediate") === "intermediate" ? " selected" : ""}>intermediate</option>
           <option value="top_edge"${extra.ringPosition === "top_edge" ? " selected" : ""}>top edge</option>
         </select>
       </label>
       ${(extra.ringPosition || "intermediate") === "intermediate" ? `<label class="mini">count <input type="number" min="1" step="1" data-extra="${extra.key}" data-efield="count" value="${extra.count}"></label>` : ""}
       <label class="mini">base width mm <input type="number" min="10" step="10" data-extra="${extra.key}" data-efield="ringWidth" value="${extra.ringWidth}"></label>
       <label class="mini">tip width mm <input type="number" min="10" step="10" data-extra="${extra.key}" data-efield="ringTipWidth" value="${extra.ringTipWidth}"></label>
       <label class="mini">depth mm <input type="number" min="5" step="5" data-extra="${extra.key}" data-efield="ringDepth" value="${extra.ringDepth}"></label>`
    : `<label class="mini">area m² <input type="number" min="0" step="0.1" data-extra="${extra.key}" data-efield="area" value="${extra.area ?? 0}"></label>
       <label class="mini">volume L <input type="number" min="0" step="1" data-extra="${extra.key}" data-efield="volume" value="${extra.volume ?? 0}"></label>
       <label class="inline"><input type="checkbox" data-extra="${extra.key}" data-efield="holdsLiquid"${extra.holdsLiquid ? " checked" : ""}> holds liquid</label>`;
  return `<h4><input type="text" class="inline-name" data-extra="${extra.key}" data-efield="name" value="${esc(extra.name)}"></h4>
    <select data-extra="${extra.key}" data-efield="kind">
      <option value="custom"${isRing ? "" : " selected"}>Custom section</option>
      <option value="stiffener_ring"${isRing ? " selected" : ""}>Stiffener ring</option>
    </select>
    ${geometry}
    <button class="btn small danger" type="button" data-action="remove-extra" data-extra-key="${extra.key}">Remove section</button>`;
}

function courseLabelHtml(course, number) {
  return `<h4>Shell course ${number}</h4>
    <label class="mini">height mm <input type="number" min="10" step="10" data-course="${course.key}" data-cfield="height" value="${course.height}"></label>
    <button class="btn small danger" type="button" data-action="remove-course" data-course-key="${course.key}">Remove</button>`;
}

function renderSectionEditors() {
  const isHorizontal = text("tank-type") === "horizontal";
  const core =
    sectionBlockHtml("shell", `<h4>Shell</h4>`, layerState.shell) +
    `<div class="course-actions">
       <button class="btn small" type="button" data-action="add-course">+ Add shell course</button>
       <span class="hint">the first course takes the remaining height</span>
     </div>` +
    shellCourses
      .map((course, i) =>
        sectionBlockHtml(
          course.key,
          courseLabelHtml(course, i + 2),
          layerState[course.key] || []
        )
      )
      .join("") +
    sectionDefs().filter((def) => def.key !== "shell")
      .map((def) =>
        sectionBlockHtml(
          def.key,
          `<h4>${def.key === "top" && isHorizontal ? "Ends (flat heads)" : def.label}</h4>`,
          layerState[def.key]
        )
      )
      .join("");
  const extras = extraSections
    .map((extra) =>
      sectionBlockHtml(extra.key, extraLabelHtml(extra), layerState[extra.key] || [])
    )
    .join("");
  const extraPanel =
    extras +
    `<div class="add-section">
       <button class="btn small" type="button" data-action="add-extra" data-kind="stiffener_ring">+ Stiffener ring</button>
       <button class="btn small" type="button" data-action="add-extra" data-kind="custom">+ Custom section</button>
     </div>`;
  $("section-editors").innerHTML =
    `<datalist id="mass-options">${MASS_OPTIONS.map((v) => `<option value="${v}">`).join("")}</datalist>` +
    core +
    extraPanel;
}

function refreshBadges(section) {
  const rows = layerState[section];
  const block = document.querySelector(`.laminate-block[data-block="${section}"]`);
  if (!block) return;
  const sym = block.querySelector('[data-badge="symmetry"]');
  if (sym) {
    const info = symmetryInfo(rows);
    sym.className = `sym ${info.symmetric ? "ok" : "warn"}`;
    sym.textContent = rows.length
      ? info.symmetric
        ? "symmetric"
        : `not symmetric (${info.mismatches} pair${info.mismatches > 1 ? "s" : ""})`
      : "empty";
  }
  const seq = block.querySelector('[data-badge="sequence"]');
  if (seq) {
    const info = sequenceInfo(rows);
    seq.className = `sym ${info.valid ? "ok" : "warn"}`;
    seq.textContent = info.valid
      ? "layup ok"
      : `CSM required: ${[...new Set(info.violations)].join(", ")}`;
  }
}

function refreshThickness(section) {
  const rows = layerState[section];
  const block = document.querySelector(`.laminate-block[data-block="${section}"]`);
  if (!block) return;
  rows.forEach((row, index) => {
    const cell = block.querySelector(`[data-thickness="${section}:${index}"]`);
    if (cell) cell.textContent = laminaThicknessMm(row).toFixed(2);
  });
  const total = block.querySelector(`[data-total-thickness="${section}"]`);
  if (total) total.textContent = `t = ${sectionThicknessMm(rows).toFixed(2)} mm`;
  const extra = extraSections.find((s) => s.key === section);
  const diagram = block.querySelector(`[data-ring-diagram="${section}"]`);
  if (extra && extra.kind === "stiffener_ring" && diagram) {
    diagram.innerHTML = ringDiagramSvg(extra);
  }
}

/* --------------------------------------------------------- resin editor */

const RESIN_KINDS = ["polyester", "vinylester", "furane", "phenolic", "epoxy"];

function renderResinEditors() {
  const rows = resinState
    .map(
      (row, i) => `<tr>
        <td class="seq">${i + 1}</td>
        <td><input type="text" data-rindex="${i}" data-rfield="name" value="${esc(row.name)}"></td>
        <td><select data-rindex="${i}" data-rfield="kind">${RESIN_KINDS.map(
          (k) => `<option${k === row.kind ? " selected" : ""}>${k}</option>`
        ).join("")}</select></td>
        <td><input type="number" min="0" step="10" data-rindex="${i}" data-rfield="density" value="${row.density}"></td>
        <td><input type="number" min="0" step="1" data-rindex="${i}" data-rfield="hdt" value="${row.hdt}"></td>
        <td><input type="number" min="0" step="0.1" data-rindex="${i}" data-rfield="elong" value="${row.elong}"></td>
        <td><input type="number" min="0" step="10" data-rindex="${i}" data-rfield="price" value="${row.price}"></td>
        <td class="row-actions"><button type="button" title="remove" data-raction="remove" data-rindex="${i}">✕</button></td>
      </tr>`
    )
    .join("");
  $("resin-editors").innerHTML = `<table class="layer-table">
      <thead><tr><th>#</th><th>Name</th><th>Type</th><th>Density kg/m³</th><th>HDT °C</th>
      <th>Elongation %</th><th>Price / kg</th><th></th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <button class="btn small" type="button" data-raction="add">+ Add resin system</button>`;
}

function refreshAllThickness() {
  for (const def of sectionDefs()) refreshThickness(def.key);
}

function bindResinEditors() {
  const container = $("resin-editors");

  container.addEventListener("input", (event) => {
    const input = event.target;
    if (input.dataset.rfield === undefined) return;
    const row = resinState[Number(input.dataset.rindex)];
    if (!row) return;
    const field = input.dataset.rfield;
    row[field] = input.type === "number" ? parseFloat(input.value) || 0 : input.value;
    if (field === "density") refreshAllThickness();
  });

  container.addEventListener("change", (event) => {
    const input = event.target;
    if (!input.matches("select") && input.dataset.rfield !== "name") return;
    reconcileLayerResins();
    renderResinEditors();
    renderSectionEditors();
  });

  container.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-raction]");
    if (!button) return;
    if (button.dataset.raction === "add") {
      resinState.push({
        name: `Resin ${resinState.length + 1}`,
        kind: "polyester",
        density: 1200,
        hdt: 70,
        elong: 2.5,
        price: 250,
      });
    } else {
      resinState.splice(Number(button.dataset.rindex), 1);
      if (!resinState.length) {
        resinState.push({ name: "Resin 1", kind: "polyester", density: 1200, hdt: 70, elong: 2.5, price: 250 });
      }
    }
    reconcileLayerResins();
    renderResinEditors();
    renderSectionEditors();
  });
}

/* ----------------------------------------------------- accessory editor */

function renderAccessoryEditors() {
  const rows = accessoryState
    .map(
      (row, i) => `<tr>
        <td class="seq">${i + 1}</td>
        <td><input type="text" data-aindex="${i}" data-afield="name" value="${esc(row.name)}"></td>
        <td><input type="number" min="0" step="1" data-aindex="${i}" data-afield="quantity" value="${row.quantity}"></td>
        <td><input type="number" min="0" step="100" data-aindex="${i}" data-afield="unitPrice" value="${row.unitPrice}"></td>
        <td class="row-actions"><button type="button" title="remove" data-araction="remove" data-aindex="${i}">✕</button></td>
      </tr>`
    )
    .join("");
  $("accessory-editors").innerHTML = `<table class="layer-table">
      <thead><tr><th>#</th><th>Item</th><th>Quantity</th><th>Unit price</th><th></th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <button class="btn small" type="button" data-araction="add">+ Add accessory</button>`;
}

function bindAccessoryEditors() {
  const container = $("accessory-editors");

  container.addEventListener("input", (event) => {
    const input = event.target;
    if (input.dataset.afield === undefined) return;
    const row = accessoryState[Number(input.dataset.aindex)];
    if (!row) return;
    row[input.dataset.afield] =
      input.type === "number" ? parseFloat(input.value) || 0 : input.value;
  });

  container.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-araction]");
    if (!button) return;
    if (button.dataset.araction === "add") {
      accessoryState.push({ name: "New accessory", quantity: 1, unitPrice: 0 });
    } else {
      accessoryState.splice(Number(button.dataset.aindex), 1);
    }
    renderAccessoryEditors();
  });
}

function bindSectionEditors() {
  const container = $("section-editors");

  const updateFromInput = (input) => {
    const section = input.dataset.section;
    const index = Number(input.dataset.index);
    const field = input.dataset.field;
    const row = layerState[section]?.[index];
    if (!row || !field) return;
    if (field === "reinforcement") {
      const [reinforcement, mass] = input.value.split("|");
      const massG = parseFloat(mass);
      const product = REINFORCEMENT_PRODUCTS.find(
        (p) => p.reinforcement === reinforcement && p.mass_g === massG
      );
      row.reinforcement = reinforcement;
      row.mass_g = product ? product.mass_g : massG || REINFORCEMENT_DEFAULTS[reinforcement].mass_g;
      row.glass = REINFORCEMENT_DEFAULTS[reinforcement].glass;
      if (product && product.angle !== undefined) row.angle = product.angle;
      else if (reinforcement === "FW" && row.angle === 90) row.angle = 75;
      renderSectionEditors();
      return;
    }
    row[field] = input.type === "number" ? parseFloat(input.value) || 0 : input.value;
    refreshBadges(section);
    refreshThickness(section);
  };

  container.addEventListener("input", (event) => {
    const target = event.target;
    if (target.dataset.efield !== undefined) {
      const extra = extraSections.find((s) => s.key === target.dataset.extra);
      if (!extra) return;
      const field = target.dataset.efield;
      extra[field] =
        target.type === "number"
          ? parseFloat(target.value) || 0
          : target.type === "checkbox"
            ? target.checked
            : target.value;
      if (field === "ringPosition") {
        renderSectionEditors();
        return;
      }
      if (["ringWidth", "ringTipWidth", "ringDepth"].includes(field)) {
        const holder = document.querySelector(`[data-ring-diagram="${extra.key}"]`);
        if (holder) holder.innerHTML = ringDiagramSvg(extra);
      }
      refreshSectionParams();
      return;
    }
    if (target.dataset.cfield !== undefined) {
      const course = shellCourses.find((c) => c.key === target.dataset.course);
      if (!course) return;
      course[target.dataset.cfield] = parseFloat(target.value) || 0;
      refreshSectionParams();
      return;
    }
    if (target.matches("input, select")) updateFromInput(target);
  });
  container.addEventListener("change", (event) => {
    const target = event.target;
    if (target.dataset.efield === "kind") {
      const extra = extraSections.find((s) => s.key === target.dataset.extra);
      if (extra) {
        extra.kind = target.value;
        renderSectionEditors();
      }
      return;
    }
    if (target.matches("select")) updateFromInput(target);
  });

  container.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    const action = button.dataset.action;

    if (action === "add-course") {
      courseSeq += 1;
      const key = `course-${courseSeq}`;
      shellCourses.push({ key, height: 500 });
      layerState[key] = [
        { reinforcement: "SM", mass_g: 30, count: 1, glass: 100 / 11, warp: 0.5, angle: 90, resin: resinState[0]?.name ?? "" },
        { reinforcement: "CSM", mass_g: 450, count: 4, glass: 30, warp: 0.5, angle: 90, resin: resinState[0]?.name ?? "" },
        { reinforcement: "SM", mass_g: 30, count: 1, glass: 100 / 11, warp: 0.5, angle: 90, resin: resinState[0]?.name ?? "" },
      ];
      renderSectionEditors();
      return;
    }
    if (action === "remove-course") {
      const key = button.dataset.courseKey;
      shellCourses = shellCourses.filter((c) => c.key !== key);
      delete layerState[key];
      renderSectionEditors();
      return;
    }
    if (action === "add-extra") {
      extraSeq += 1;
      const key = `extra-${extraSeq}`;
      const kind = button.dataset.kind;
      extraSections.push({
        key,
        name:
          kind === "stiffener_ring"
            ? `Stiffener ring ${extraSections.length + 1}`
            : `Extra section ${extraSections.length + 1}`,
        kind,
        count: 1,
        ringWidth: 100,
        area: 0,
        volume: 0,
        holdsLiquid: false,
      });
      layerState[key] = [
        {
          reinforcement: "SM",
          mass_g: 30,
          count: 1,
          glass: 100 / 11,
          warp: 0.5,
          angle: 90,
          resin: resinState[0]?.name ?? "",
        },
      ];
      renderSectionEditors();
      return;
    }
    if (action === "remove-extra") {
      const key = button.dataset.extraKey;
      extraSections = extraSections.filter((s) => s.key !== key);
      delete layerState[key];
      renderSectionEditors();
      return;
    }

    const section = button.dataset.section;
    const rows = layerState[section];
    const index = Number(button.dataset.index);

    if (action === "add") {
      rows.push({ reinforcement: "CSM", mass_g: 450, count: 1, glass: 30, warp: 0.5, angle: 90 });
    } else if (action === "mirror") {
      layerState[section] = makeSymmetric(rows);
    } else if (action === "remove") {
      rows.splice(index, 1);
    } else if (action === "up" && index > 0) {
      [rows[index - 1], rows[index]] = [rows[index], rows[index - 1]];
    } else if (action === "down" && index < rows.length - 1) {
      [rows[index + 1], rows[index]] = [rows[index], rows[index + 1]];
    } else {
      return;
    }
    renderSectionEditors();
  });
}

/* -------------------------------------------------------------------- api */

async function apiJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (Array.isArray(body.detail)) message = body.detail.join("; ");
      else if (body.detail) message = body.detail;
    } catch (_) {
      /* keep the status text */
    }
    throw new Error(message);
  }
  return response;
}

async function apiText(url, payload) {
  return (await apiJson(url, payload)).text();
}

function showError(message) {
  const box = $("error-box");
  if (!message) {
    box.classList.add("hidden");
    box.textContent = "";
    return;
  }
  box.classList.remove("hidden");
  box.textContent = message;
}

function fmt(value, digits = 2) {
  if (value === null || value === undefined) return "–";
  return Number(value).toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function badge(c) {
  if (c.passed) return `<span class="tag pass">PASS</span>`;
  if (c.advisory) return `<span class="tag warn">ADVISORY</span>`;
  return `<span class="tag fail">FAIL</span>`;
}

/* --------------------------------------------------------------- results */

function checksTable(checks) {
  const rows = checks
    .map(
      (c) => `<tr>
        <td class="mono">${c.check_id}</td>
        <td>${c.title}${c.details ? `<div class="small">${c.details}</div>` : ""}</td>
        <td class="mono">${c.clause}${c.equation ? `<div class="eq">${c.equation}</div>` : ""}</td>
        <td class="num">${fmt(c.actual, 4)}</td>
        <td class="crit">${c.criterion}</td>
        <td class="num">${fmt(c.required, 4)}</td>
        <td>${c.unit}</td>
        <td class="num">${c.margin === null ? "–" : fmt(c.margin * 100, 1) + " %"}</td>
        <td>${badge(c)}</td>
      </tr>`
    )
    .join("");
  return `<table class="checks">
    <thead><tr><th>ID</th><th>Check</th><th>Clause</th><th class="num">Actual</th>
    <th>Crit.</th><th class="num">Required</th><th>Unit</th><th class="num">Margin</th><th>Result</th></tr></thead>
    <tbody>${rows}</tbody></table>`;
}

function renderResult(data, note = "") {
  currentResult = data;
  const passed = data.checks.filter((c) => c.passed).length;
  const total = data.checks.length;
  const globalChecks = data.checks.filter((c) => c.section === "Global");
  const factors = data.design.factors;
  const pricing = data.pricing;
  const currency = data.input.pricing.currency;

  let delta = "";
  if (lastRun) {
    const dPrice = pricing.grand_total - lastRun.price;
    const dChecks = passed - lastRun.passed;
    delta = `<p class="hint">Δ vs previous run: price ${dPrice >= 0 ? "+" : ""}${fmt(dPrice)} ${currency}, checks ${dChecks >= 0 ? "+" : ""}${dChecks} passed.</p>`;
  }
  lastRun = { price: pricing.grand_total, passed };

  const sectionBlocks = data.sections
    .map(
      (s) => `<h3>${s.name} <span class="hint">${fmt(s.area_m2)} m² · t = ${fmt(s.laminate.thickness_mm)} mm · weight ${fmt(s.mass_kg ?? 0, 1)} kg · glass ${fmt(s.laminate.glass_mass_kg_m2)} kg/m² · ${fmt(s.volume_l, 1)} L${s.holds_liquid ? " · holds liquid" : ""}</span></h3>
      ${Object.keys(s.parameters || {}).length ? `<div class="params">${paramsInner(Object.entries(s.parameters))}</div>` : ""}
      <details class="layers">
        <summary>Layer sequence (${s.laminate.layers.length} entries, inner → outer)</summary>
        <table class="checks">
          <thead><tr><th>#</th><th>Reinf.</th><th>Orient.</th><th class="num">g/m²</th><th class="num">Layers</th><th class="num">Glass %</th><th class="num">t mm</th><th class="num">U<sub>i</sub></th><th class="num">X<sub>i</sub></th><th class="num">All. u<sub>i</sub></th></tr></thead>
          <tbody>${s.laminate.layers
            .map(
              (l, i) => `<tr><td>${i + 1}</td><td>${l.reinforcement}</td><td>${l.orientation}</td><td class="num">${fmt(l.mass_kg_m2 * 1000, 0)}</td><td class="num">${l.count}</td><td class="num">${fmt(l.glass_content_pct, 0)}</td><td class="num">${fmt(l.thickness_mm, 3)}</td><td class="num">${fmt(l.utus, 1)}</td><td class="num">${fmt(l.unit_modulus, 0)}</td><td class="num">${fmt(l.allowable_unit_load, 2)}</td></tr>`
            )
            .join("")}</tbody>
        </table>
      </details>
      ${checksTable(s.checks)}`
    )
    .join("");

  const sectionCosts = pricing.section_costs
    .map((s) => `<tr><td>${s.section}</td><td class="num">${fmt(s.subtotal)}</td></tr>`)
    .join("");

  $("results").className = "results";
  $("results").innerHTML = `
    <div class="result-head">
      <span class="badge ${data.overall_pass ? "pass" : "fail"}">${data.overall_pass ? "ELIGIBLE" : "NOT ELIGIBLE"}</span>
      <span class="hint">${passed}/${total} checks passed · ${data.standard_edition} · capacity ${fmt(data.design.capacity.max_l ?? data.design.capacity.total_l, 0)} L · tank weight ${fmt(data.design.weight?.total_kg ?? data.sections.reduce((a, s) => a + (s.mass_kg || 0), 0), 1)} kg (empty)</span>
    </div>
    ${note ? `<p class="note">${note}</p>` : ""}
    ${delta}
    <div class="cards">
      <div class="card"><span class="card-label">Grand total</span><span class="card-value">${fmt(pricing.grand_total)} ${currency}</span></div>
      <div class="card"><span class="card-label">K / F factors</span><span class="card-value">${fmt(factors.k_tension)} / ${fmt(factors.f_buckling)}</span></div>
      <div class="card"><span class="card-label">Design strain</span><span class="card-value">${fmt(data.sections[0].laminate.design_strain_pct, 3)} %</span></div>
      <div class="card"><span class="card-label">Shell thickness</span><span class="card-value">${fmt(data.sections[0].laminate.thickness_mm)} mm</span></div>
      <div class="card"><span class="card-label">Tank weight (empty)</span><span class="card-value">${fmt(data.design.weight?.total_kg ?? data.sections.reduce((a, s) => a + (s.mass_kg || 0), 0), 1)} kg</span></div>
    </div>

    <h2>Validation checks</h2>
    ${sectionBlocks}
    <h3>Global</h3>
    ${checksTable(globalChecks)}

    <h2>Pricing</h2>
    <table class="checks">
      <thead><tr><th>Section</th><th class="num">Subtotal (${currency})</th></tr></thead>
      <tbody>
        ${sectionCosts}
        <tr><td>Raw material total</td><td class="num">${fmt(pricing.material_total)}</td></tr>
        <tr><td>Hand moulding labour</td><td class="num">${fmt(pricing.labour_total)}</td></tr>
        <tr><td>Consumables</td><td class="num">${fmt(pricing.consumables)}</td></tr>
        <tr><td>Overhead</td><td class="num">${fmt(pricing.overhead)}</td></tr>
        <tr><td>Margin</td><td class="num">${fmt(pricing.margin)}</td></tr>
        <tr><td>Packing</td><td class="num">${fmt(pricing.packing)}</td></tr>
        <tr><td>Freight</td><td class="num">${fmt(pricing.freight)}</td></tr>
        <tr><td>Accessories</td><td class="num">${fmt(pricing.accessories_total)}</td></tr>
        <tr><td>Subtotal before tax</td><td class="num">${fmt(pricing.subtotal_before_tax)}</td></tr>
        <tr><td>Tax</td><td class="num">${fmt(pricing.tax)}</td></tr>
        <tr class="total"><td>Grand total</td><td class="num">${fmt(pricing.grand_total)}</td></tr>
      </tbody>
    </table>

    <h2>Downloads</h2>
    <div class="downloads">
      <button class="btn" type="button" data-download="design">Design &amp; validation report</button>
      <button class="btn" type="button" data-download="gad">GAD drawing (SVG)</button>
      <span class="hint">Pricing and quotation are prepared in their own tabs.</span>
    </div>

    <h2>Assumptions</h2>
    <ul class="assumptions">${data.assumptions.map((a) => `<li>${a}</li>`).join("")}</ul>
  `;
  for (const button of document.querySelectorAll("[data-download]")) {
    button.addEventListener("click", () => download(button.dataset.download));
  }
  initDocumentPages(data);
}

/* ---------------------------------------------------------------- actions */

function setBusy(button, busy, label) {
  button.disabled = busy;
  button.textContent = label;
}

async function runDesign() {
  showError("");
  const button = $("btn-run");
  setBusy(button, true, "Running…");
  try {
    const response = await apiJson("/api/design", collectSpec());
    renderResult(await response.json());
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(button, false, "Run design");
  }
}

async function suggestDesign() {
  showError("");
  const button = $("btn-suggest");
  setBusy(button, true, "Suggesting…");
  try {
    const response = await apiJson("/api/suggest", collectSpec());
    const body = await response.json();
    fillForm(body.spec);
    renderResult(body.result, `Suggested design after ${body.rounds} symmetric thickening round(s).`);
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(button, false, "Suggest layers");
  }
}

async function download(kind) {
  showError("");
  try {
    const spec = collectSpec();
    if (kind === "gad") {
      const svg = await apiText("/api/gad.svg", spec);
      triggerDownload(new Blob([svg], { type: "image/svg+xml" }), "gad.svg");
      return;
    }
    const html = await apiText(`/api/reports/${kind}`, spec);
    triggerDownload(new Blob([html], { type: "text/html" }), `${kind}_report.html`);
  } catch (error) {
    showError(error.message);
  }
}

function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function loadDefault() {
  showError("");
  try {
    const response = await fetch("/api/default-spec");
    if (!response.ok) throw new Error("Could not load the example specification");
    fillForm(await response.json());
  } catch (error) {
    showError(error.message);
  }
}

/* ------------------------------------------------------------------- init */

$("btn-run").addEventListener("click", runDesign);
$("btn-suggest").addEventListener("click", suggestDesign);
$("btn-load-default").addEventListener("click", loadDefault);
$("top-type").addEventListener("change", toggleConeSlope);
$("bottom-type").addEventListener("change", toggleBottomSlope);
$("tank-type").addEventListener("change", toggleTankTypeFields);
$("horizontal-support").addEventListener("change", toggleTankTypeFields);
$("underground").addEventListener("change", toggleTankTypeFields);
for (const id of ["diameter", "height", "desired-capacity", "knuckle", "cone-slope", "top-edge", "bottom-cone-slope", "end1-type", "end2-type"]) {
  $(id).addEventListener("input", refreshSectionParams);
  $(id).addEventListener("change", refreshSectionParams);
}
let designFileHandle = null;
let designFileName = null;

$("btn-save-design").addEventListener("click", () => saveDesign(false));
$("btn-save-as-design").addEventListener("click", () => saveDesign(true));
$("btn-open-design").addEventListener("click", () => $("design-upload").click());
$("design-upload").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    fillForm(data);
    designFileName = file.name;
    designFileHandle = null;
    pendingDocumentState = data.ui_state ?? null;
    showError("");
    if (pendingDocumentState) runDesign();
  } catch (error) {
    showError(`Invalid design file: ${error.message}`);
  }
  event.target.value = "";
});
bindResinEditors();
bindAccessoryEditors();
bindSectionEditors();
loadDefault();

/* ---------------------------------------------------- pricing/quotation pages */

let currentResult = null;
let pricingState = null;
let quotationState = null;
let defaultTerms = [];

function showView(view) {
  for (const button of document.querySelectorAll("[data-view]")) {
    button.classList.toggle("active", button.dataset.view === view);
  }
  for (const name of ["design", "pricing", "quotation"]) {
    $(`view-${name}`).classList.toggle("hidden", name !== view);
  }
}

function initDocumentPages(result) {
  initPricingState(result);
  initQuotationState(result);
  if (pendingDocumentState) {
    restoreDocumentState(pendingDocumentState);
    pendingDocumentState = null;
  }
}

function initPricingState(result) {
  const pricing = JSON.parse(JSON.stringify(result.pricing));
  const thicknessByName = Object.fromEntries(
    result.sections.map((s) => [s.name, s.laminate.thickness_mm])
  );
  pricingState = {
    currency: pricing.currency,
    sections: pricing.section_costs.map((s) => ({
      section: s.section,
      thickness: thicknessByName[s.section] ?? null,
      lines: s.lines.map((l) => ({ ...l, hidden: false })),
    })),
    accessories: (pricing.accessory_lines || []).map((l) => ({ ...l, hidden: false })),
    overhead_pct: result.input.pricing.overhead_pct,
    margin_pct: result.input.pricing.margin_pct,
    packing_pct: result.input.pricing.packing_pct,
    freight_flat: result.input.pricing.freight_flat,
    tax_pct: result.input.pricing.tax_pct,
    totals: {},
    summary: Object.fromEntries(
      SUMMARY_ROWS.map(([key]) => [key, { hidden: false, override: null }])
    ),
  };
  recalcPricing();
  renderPricingEditor();
}

function initQuotationState(result) {
  quotationState = {
    reference: result.project.document_no || "",
    date: new Date().toISOString().slice(0, 10),
    customer: result.project.customer || "",
    attention: "",
    quantity: 1,
    orderValue: pricingState ? pricingState.totals.grand : Number(result.pricing.grand_total),
    orderValueEdited: false,
    termsText: defaultTerms.join("\n"),
    notes: "",
  };
  renderQuotationEditor();
}

function recalcPricing() {
  const state = pricingState;
  if (!state) return;
  let material = 0;
  let labour = 0;
  let consumables = 0;
  let accessories = 0;
  for (const section of state.sections) {
    let subtotal = 0;
    for (const line of section.lines) {
      line.amount = (line.quantity || 0) * (line.unit_price || 0);
      // hidden only controls the document display, never the price
      subtotal += line.amount;
      if (line.category === "Labour") labour += line.amount;
      else if (line.category === "Consumables") consumables += line.amount;
      else material += line.amount;
    }
    section.subtotal = subtotal;
  }
  for (const line of state.accessories) {
    line.amount = (line.quantity || 0) * (line.unit_price || 0);
    accessories += line.amount;
  }
  const override = (key) => {
    const entry = state.summary[key];
    return entry && entry.override !== null && entry.override !== undefined
      ? entry.override
      : null;
  };
  const materialEff = override("material") ?? material;
  const labourEff = override("labour") ?? labour;
  const consumablesEff = override("consumables") ?? consumables;
  const accessoriesEff = override("accessories") ?? accessories;
  const direct = materialEff + labourEff + consumablesEff;
  const overhead = override("overhead") ?? (direct * state.overhead_pct) / 100;
  const margin = override("margin") ?? ((direct + overhead) * state.margin_pct) / 100;
  const packing = override("packing") ?? ((direct + overhead + margin) * state.packing_pct) / 100;
  const freight = override("freight") ?? state.freight_flat;
  const subtotal =
    override("subtotal") ?? direct + overhead + margin + packing + freight + accessoriesEff;
  const tax = override("tax") ?? (subtotal * state.tax_pct) / 100;
  const grand = override("grand") ?? subtotal + tax;
  state.totals = {
    material: materialEff,
    labour: labourEff,
    consumables: consumablesEff,
    accessories: accessoriesEff,
    direct,
    overhead,
    margin,
    packing,
    freight,
    subtotal,
    tax,
    grand,
  };
  if (quotationState && !quotationState.orderValueEdited) {
    const quantity = quotationState.quantity || 1;
    quotationState.orderValue = state.totals.grand * quantity;
    const field = $("q-order-value");
    if (field) field.value = quotationState.orderValue.toFixed(2);
  }
}

function pricingLineHtml(line, sectionIndex, lineIndex) {
  const ref = `${sectionIndex}:${lineIndex}`;
  return `<tr class="${line.hidden ? "line-hidden" : ""}">
    <td>${esc(line.category)}</td>
    <td>${esc(line.item)}</td>
    <td class="num"><input type="number" step="any" data-line="${ref}" data-lfield="quantity" value="${line.quantity}"></td>
    <td>${esc(line.unit)}</td>
    <td class="num"><input type="number" step="any" data-line="${ref}" data-lfield="unit_price" value="${line.unit_price}"></td>
    <td class="num" data-amount="${ref}">${fmt(line.amount)}</td>
    <td class="center"><input type="checkbox" data-line="${ref}" data-lfield="hidden"${line.hidden ? "" : " checked"} title="show in document"></td>
    <td><button class="btn small danger" type="button" data-action="remove-line" data-line="${ref}">✕</button></td>
  </tr>`;
}

function accessoryLineHtml(line, index) {
  return `<tr class="${line.hidden ? "line-hidden" : ""}">
    <td>${esc(line.item)}</td>
    <td class="num"><input type="number" step="any" data-aline="${index}" data-alfield="quantity" value="${line.quantity}"></td>
    <td>${esc(line.unit)}</td>
    <td class="num"><input type="number" step="any" data-aline="${index}" data-alfield="unit_price" value="${line.unit_price}"></td>
    <td class="num" data-aamount="${index}">${fmt(line.amount)}</td>
    <td class="center"><input type="checkbox" data-aline="${index}" data-alfield="hidden"${line.hidden ? "" : " checked"}></td>
    <td><button class="btn small danger" type="button" data-action="remove-aline" data-aline="${index}">✕</button></td>
  </tr>`;
}

const SUMMARY_ROWS = [
  ["material", "Raw materials"],
  ["labour", "Hand moulding labour"],
  ["consumables", "Consumables"],
  ["overhead", "Overhead"],
  ["margin", "Margin"],
  ["packing", "Packing"],
  ["freight", "Freight"],
  ["accessories", "Accessories"],
  ["subtotal", "Subtotal before tax"],
  ["tax", "Tax"],
  ["grand", "Grand total"],
];

function pricingParametersHtml() {
  return `<h3>Commercial parameters</h3>
    <table class="checks">
      <tbody>
        <tr><td>Overhead %</td><td><input type="number" step="any" data-pct="overhead_pct" value="${pricingState.overhead_pct}"></td>
            <td>Margin %</td><td><input type="number" step="any" data-pct="margin_pct" value="${pricingState.margin_pct}"></td></tr>
        <tr><td>Packing %</td><td><input type="number" step="any" data-pct="packing_pct" value="${pricingState.packing_pct}"></td>
            <td>Freight (flat)</td><td><input type="number" step="any" data-pct="freight_flat" value="${pricingState.freight_flat}"></td></tr>
        <tr><td>Tax %</td><td><input type="number" step="any" data-pct="tax_pct" value="${pricingState.tax_pct}"></td><td></td><td></td></tr>
      </tbody>
    </table>`;
}

function pricingSummaryHtml() {
  const t = pricingState.totals;
  const rows = SUMMARY_ROWS.map(([key, label]) => {
    const entry = pricingState.summary[key];
    const overridden = entry.override !== null && entry.override !== undefined;
    return `<tr class="${entry.hidden ? "line-hidden" : ""}">
      <td>${label}${overridden ? ' <span class="hint">(edited)</span>' : ""}</td>
      <td class="num"><input class="summary-input" type="number" step="any" data-summary="${key}" value="${Math.round(t[key] * 100) / 100}"></td>
      <td class="center"><input type="checkbox" data-summary-show="${key}"${entry.hidden ? "" : " checked"} title="show in document"></td>
      <td>${overridden ? `<button class="icon-btn" type="button" data-action="reset-summary" data-summary="${key}" title="reset to calculated value">↺</button>` : ""}</td>
    </tr>`;
  }).join("");
  return `<h3>Summary <span class="hint">edit a value or untick it to hide it from the document</span></h3>
    <table class="checks">
      <thead><tr><th>Item</th><th class="num">Value</th><th>Show</th><th></th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

function selectAllCell(key, lines) {
  const allVisible = lines.length > 0 && lines.every((line) => !line.hidden);
  return `<input type="checkbox" data-select-all="${key}"${allVisible ? " checked" : ""} title="show/hide all">`;
}

function renderPricingEditor() {
  if (!pricingState) return;
  const sections = pricingState.sections.map((section, si) => `
    <h3>${esc(section.section)} <span class="hint">${section.thickness !== null && section.thickness !== undefined ? `t = ${fmt(section.thickness)} mm · ` : ""}subtotal ${fmt(section.subtotal)} ${pricingState.currency}</span></h3>
    <table class="checks editable">
      <thead><tr><th>Category</th><th>Item</th><th class="num">Qty</th><th>Unit</th>
      <th class="num">Unit price</th><th class="num">Amount</th><th>${selectAllCell(`section:${si}`, section.lines)} Show</th><th></th></tr></thead>
      <tbody>
        ${section.lines.map((line, li) => pricingLineHtml(line, si, li)).join("")}
        <tr class="add-row">
          <td><input data-add="category" data-si="${si}" placeholder="Category"></td>
          <td><input data-add="item" data-si="${si}" placeholder="New item"></td>
          <td><input type="number" step="any" data-add="quantity" data-si="${si}" value="1"></td>
          <td><input data-add="unit" data-si="${si}" value="kg" size="4"></td>
          <td><input type="number" step="any" data-add="unit_price" data-si="${si}" value="0"></td>
          <td colspan="2"></td>
          <td><button class="btn small" type="button" data-action="add-line" data-si="${si}">+ Add</button></td>
        </tr>
      </tbody>
    </table>`).join("");

  const accessories = `<h3>Accessories</h3>
    <table class="checks editable">
      <thead><tr><th>Item</th><th class="num">Qty</th><th>Unit</th><th class="num">Unit price</th>
      <th class="num">Amount</th><th>${selectAllCell("accessories", pricingState.accessories)} Show</th><th></th></tr></thead>
      <tbody>
        ${pricingState.accessories.map((line, i) => accessoryLineHtml(line, i)).join("")}
        <tr class="add-row">
          <td><input data-aadd="item" placeholder="New accessory"></td>
          <td><input type="number" step="any" data-aadd="quantity" value="1"></td>
          <td><input data-aadd="unit" value="ea" size="4"></td>
          <td><input type="number" step="any" data-aadd="unit_price" value="0"></td>
          <td colspan="2"></td>
          <td><button class="btn small" type="button" data-action="add-aline">+ Add</button></td>
        </tr>
      </tbody>
    </table>`;

  $("pricing-editor").className = "pricing-editor";
  $("pricing-editor").innerHTML =
    `<div id="pricing-lines">${sections}${accessories}</div>
     <div id="pricing-parameters">${pricingParametersHtml()}</div>
     <div id="pricing-summary">${pricingSummaryHtml()}</div>`;
}

function refreshPricingSummary() {
  const summary = $("pricing-summary");
  if (summary) summary.innerHTML = pricingSummaryHtml();
}

function pricingToDict() {
  const state = pricingState;
  const clean = (line) => ({
    category: line.category,
    item: line.item,
    quantity: line.quantity,
    unit: line.unit,
    unit_price: line.unit_price,
    amount: line.amount,
    hidden: !!line.hidden,
  });
  return {
    currency: state.currency,
    section_costs: state.sections.map((section) => ({
      section: section.section,
      subtotal: section.subtotal,
      lines: section.lines.map(clean),
    })),
    accessory_lines: state.accessories.map(clean),
    material_total: state.totals.material,
    labour_total: state.totals.labour,
    consumables: state.totals.consumables,
    overhead: state.totals.overhead,
    margin: state.totals.margin,
    packing: state.totals.packing,
    freight: state.totals.freight,
    accessories_total: state.totals.accessories,
    subtotal_before_tax: state.totals.subtotal,
    tax: state.totals.tax,
    grand_total: state.totals.grand,
    summary_hidden: SUMMARY_ROWS.filter(
      ([key]) => pricingState.summary[key]?.hidden
    ).map(([key]) => key),
  };
}

function renderQuotationEditor() {
  if (!quotationState) return;
  const currency = pricingState ? pricingState.currency : "";
  $("quotation-editor").className = "quotation-editor";
  $("quotation-editor").innerHTML = `
    <div class="quote-grid">
      <label>Reference <input id="q-reference" type="text" value="${esc(quotationState.reference)}"></label>
      <label>Date <input id="q-date" type="date" value="${esc(quotationState.date)}"></label>
      <label>Customer <input id="q-customer" type="text" value="${esc(quotationState.customer)}"></label>
      <label>Kind attention <input id="q-attention" type="text" value="${esc(quotationState.attention)}"></label>
      <label>Final order value (${currency}) <input id="q-order-value" type="number" step="any" value="${quotationState.orderValue.toFixed(2)}"></label>
      <label>Tank quantity <input id="q-quantity" type="number" min="1" step="1" value="${quotationState.quantity}"></label>
    </div>
    <label>Terms and conditions (one per line)
      <textarea id="q-terms" rows="10">${esc(quotationState.termsText)}</textarea>
    </label>
    <label>Notes
      <textarea id="q-notes" rows="3">${esc(quotationState.notes)}</textarea>
    </label>
    <p class="hint">The order value is pre-filled from the pricing total; editing it overrides the calculated value in the quotation.</p>
  `;
  $("q-reference").addEventListener("input", (e) => { quotationState.reference = e.target.value; });
  $("q-date").addEventListener("input", (e) => { quotationState.date = e.target.value; });
  $("q-customer").addEventListener("input", (e) => { quotationState.customer = e.target.value; });
  $("q-attention").addEventListener("input", (e) => { quotationState.attention = e.target.value; });
  $("q-order-value").addEventListener("focus", () => {
    quotationState.orderValueEdited = true;
  });
  $("q-order-value").addEventListener("input", (e) => {
    quotationState.orderValue = parseFloat(e.target.value) || 0;
    quotationState.orderValueEdited = true;
  });
  $("q-quantity").addEventListener("input", (e) => {
    quotationState.quantity = Math.max(1, Math.round(parseFloat(e.target.value) || 1));
    if (!quotationState.orderValueEdited && pricingState) {
      quotationState.orderValue = pricingState.totals.grand * quotationState.quantity;
      $("q-order-value").value = quotationState.orderValue.toFixed(2);
    }
  });
  $("q-terms").addEventListener("input", (e) => { quotationState.termsText = e.target.value; });
  $("q-notes").addEventListener("input", (e) => { quotationState.notes = e.target.value; });
}

function quotationToDict() {
  if (!quotationState) return {};
  return {
    reference: quotationState.reference,
    date: quotationState.date,
    customer: quotationState.customer,
    attention: quotationState.attention,
    quantity: quotationState.quantity,
    order_value: quotationState.orderValue,
    terms: quotationState.termsText
      .split("\n")
      .map((term) => term.trim())
      .filter(Boolean),
    notes: quotationState.notes,
  };
}

async function downloadEdited(kind, format = "html") {
  if (!currentResult) {
    showError("Run a design first.");
    return;
  }
  showError("");
  try {
    const payload = {
      result: currentResult,
      pricing: pricingToDict(),
      quotation: quotationToDict(),
    };
    const url = format === "docx" ? "/api/render/quotation.docx" : `/api/render/${kind}`;
    const response = await apiJson(url, payload);
    if (format === "docx") {
      triggerDownload(await response.blob(), "quotation.docx");
    } else {
      triggerDownload(
        new Blob([await response.text()], { type: "text/html" }),
        `${kind}.html`
      );
    }
  } catch (error) {
    showError(error.message);
  }
}

/* ------------------------------------------------------------ page events */

$("pricing-editor").addEventListener("input", (event) => {
  const input = event.target;
  if (!pricingState) return;
  if (input.dataset.selectAll) {
    const key = input.dataset.selectAll;
    if (key === "accessories") {
      pricingState.accessories.forEach((line) => { line.hidden = !input.checked; });
    } else {
      const si = Number(key.split(":")[1]);
      pricingState.sections[si].lines.forEach((line) => { line.hidden = !input.checked; });
    }
    recalcPricing();
    renderPricingEditor();
    return;
  }
  if (input.dataset.pct) {
    pricingState[input.dataset.pct] = parseFloat(input.value) || 0;
    recalcPricing();
    refreshPricingSummary();
    return;
  }
  if (input.dataset.line) {
    const [si, li] = input.dataset.line.split(":").map(Number);
    const line = pricingState.sections[si].lines[li];
    const field = input.dataset.lfield;
    if (field === "hidden") line.hidden = !input.checked;
    else line[field] = parseFloat(input.value) || 0;
    recalcPricing();
    const amount = document.querySelector(`[data-amount="${si}:${li}"]`);
    if (amount) amount.textContent = fmt(line.amount);
    refreshPricingSummary();
    if (field === "hidden") renderPricingEditor();
    return;
  }
  if (input.dataset.aline) {
    const index = Number(input.dataset.aline);
    const line = pricingState.accessories[index];
    const field = input.dataset.alfield;
    if (field === "hidden") line.hidden = !input.checked;
    else line[field] = parseFloat(input.value) || 0;
    recalcPricing();
    const amount = document.querySelector(`[data-aamount="${index}"]`);
    if (amount) amount.textContent = fmt(line.amount);
    refreshPricingSummary();
    if (field === "hidden") renderPricingEditor();
  }
});

$("pricing-editor").addEventListener("change", (event) => {
  const input = event.target;
  if (!pricingState) return;
  if (input.dataset.summary) {
    const entry = pricingState.summary[input.dataset.summary];
    const value = input.value === "" ? NaN : parseFloat(input.value);
    entry.override = Number.isFinite(value) ? value : null;
    recalcPricing();
    renderPricingEditor();
    return;
  }
  if (input.dataset.summaryShow) {
    pricingState.summary[input.dataset.summaryShow].hidden = !input.checked;
    renderPricingEditor();
  }
});

$("pricing-editor").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button || !pricingState) return;
  const action = button.dataset.action;
  if (action === "reset-summary") {
    pricingState.summary[button.dataset.summary].override = null;
    recalcPricing();
    renderPricingEditor();
    return;
  }
  if (action === "remove-line") {
    const [si, li] = button.dataset.line.split(":").map(Number);
    pricingState.sections[si].lines.splice(li, 1);
    recalcPricing();
    renderPricingEditor();
  } else if (action === "remove-aline") {
    pricingState.accessories.splice(Number(button.dataset.aline), 1);
    recalcPricing();
    renderPricingEditor();
  } else if (action === "add-line") {
    const si = Number(button.dataset.si);
    const row = button.closest("tr");
    const value = (field) => row.querySelector(`[data-add="${field}"]`).value;
    pricingState.sections[si].lines.push({
      category: value("category") || "Other",
      item: value("item") || "New item",
      quantity: parseFloat(value("quantity")) || 0,
      unit: value("unit") || "ea",
      unit_price: parseFloat(value("unit_price")) || 0,
      amount: 0,
      hidden: false,
    });
    recalcPricing();
    renderPricingEditor();
  } else if (action === "add-aline") {
    const row = button.closest("tr");
    const value = (field) => row.querySelector(`[data-aadd="${field}"]`).value;
    pricingState.accessories.push({
      category: "Accessory",
      item: value("item") || "New accessory",
      quantity: parseFloat(value("quantity")) || 0,
      unit: value("unit") || "ea",
      unit_price: parseFloat(value("unit_price")) || 0,
      amount: 0,
      hidden: false,
    });
    recalcPricing();
    renderPricingEditor();
  }
});

$("btn-reset-pricing").addEventListener("click", () => {
  if (currentResult) initPricingState(currentResult);
});
$("btn-download-pricing").addEventListener("click", () => downloadEdited("pricing"));
$("btn-download-quotation").addEventListener("click", () => downloadEdited("quotation"));
$("btn-download-quotation-word").addEventListener("click", () =>
  downloadEdited("quotation", "docx")
);

document.addEventListener("click", (event) => {
  const tab = event.target.closest("[data-view]");
  if (tab) showView(tab.dataset.view);
});

fetch("/api/quotation-defaults")
  .then((response) => response.json())
  .then((data) => {
    defaultTerms = data.terms || [];
    if (quotationState && !quotationState.termsText) {
      quotationState.termsText = defaultTerms.join("\n");
      renderQuotationEditor();
    }
  })
  .catch(() => {});

/* ------------------------------------------------------- save/open helpers */

let pendingDocumentState = null;

function designFilePayload() {
  return {
    ...collectSpec(),
    ui_state: {
      pricing: pricingState
        ? {
            sections: pricingState.sections,
            accessories: pricingState.accessories,
            overhead_pct: pricingState.overhead_pct,
            margin_pct: pricingState.margin_pct,
            packing_pct: pricingState.packing_pct,
            freight_flat: pricingState.freight_flat,
            tax_pct: pricingState.tax_pct,
            summary: pricingState.summary,
          }
        : null,
      quotation: quotationState ? { ...quotationState } : null,
    },
  };
}

async function saveDesign(saveAs) {
  const payload = JSON.stringify(designFilePayload(), null, 2);
  if (window.showSaveFilePicker) {
    try {
      if (saveAs || !designFileHandle) {
        designFileHandle = await window.showSaveFilePicker({
          suggestedName: designFileName || "tank-design.json",
          types: [
            { description: "Tank design", accept: { "application/json": [".json"] } },
          ],
        });
        designFileName = designFileHandle.name;
      }
      const writable = await designFileHandle.createWritable();
      await writable.write(payload);
      await writable.close();
      return;
    } catch (error) {
      if (error.name === "AbortError") return;
    }
  }
  if (saveAs || !designFileName) {
    const name = window.prompt("File name", designFileName || "tank-design.json");
    if (name === null) return;
    designFileName = name.trim() || "tank-design.json";
    if (!designFileName.endsWith(".json")) designFileName += ".json";
  }
  triggerDownload(new Blob([payload], { type: "application/json" }), designFileName);
}

function restoreDocumentState(saved) {
  if (saved.pricing) {
    pricingState.sections = saved.pricing.sections ?? pricingState.sections;
    pricingState.accessories = saved.pricing.accessories ?? pricingState.accessories;
    for (const key of ["overhead_pct", "margin_pct", "packing_pct", "freight_flat", "tax_pct"]) {
      if (saved.pricing[key] !== undefined) pricingState[key] = saved.pricing[key];
    }
    pricingState.summary = saved.pricing.summary ?? pricingState.summary;
    recalcPricing();
    renderPricingEditor();
  }
  if (saved.quotation) {
    quotationState = { ...quotationState, ...saved.quotation, orderValueEdited: true };
    renderQuotationEditor();
  }
}

/* --------------------------------------------------------------- splitter */

(function initSplitter() {
  const layout = $("view-design");
  const splitter = $("splitter");
  let ratio = 0.47;
  try {
    const stored = parseFloat(localStorage.getItem("tankdesigner.split"));
    if (Number.isFinite(stored)) ratio = stored;
  } catch (_) {
    /* storage unavailable */
  }
  const apply = () => {
    layout.style.gridTemplateColumns = `${ratio}fr 8px ${1 - ratio}fr`;
  };
  apply();
  splitter.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    splitter.setPointerCapture(event.pointerId);
    splitter.classList.add("dragging");
    const rect = layout.getBoundingClientRect();
    const move = (e) => {
      ratio = Math.min(0.75, Math.max(0.25, (e.clientX - rect.left) / rect.width));
      apply();
    };
    const up = () => {
      splitter.classList.remove("dragging");
      splitter.removeEventListener("pointermove", move);
      splitter.removeEventListener("pointerup", up);
      try {
        localStorage.setItem("tankdesigner.split", String(ratio));
      } catch (_) {
        /* storage unavailable */
      }
    };
    splitter.addEventListener("pointermove", move);
    splitter.addEventListener("pointerup", up);
  });
})();
