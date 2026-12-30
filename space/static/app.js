const $ = (id) => document.getElementById(id);
const icons = {
  sun: '<circle cx="20" cy="20" r="9" fill="var(--sun)"/><path d="M20 2v5m0 26v5M2 20h5m26 0h5M7 7l4 4m18 18 4 4M7 33l4-4m18-18 4-4"/>',
  wind: '<path d="M3 15h15a5 5 0 1 0-5-5M4 21h28a5 5 0 1 0-5-5M8 27h13a5 5 0 1 1-5 5"/>',
  cloud:
    '<path fill="var(--distance)" d="M11 25a7 7 0 0 1-1-14 10 10 0 0 1 20 2 6 6 0 1 1 0 12Z"/><path d="M12 30l-2 5m11-5-2 5m11-5-2 5"/>',
  haze: '<circle fill="var(--sun)" cx="21" cy="15" r="10"/><path d="M2 21h21M8 27h29M4 33h22"/>',
  speed:
    '<path d="M2 8h9a3 3 0 1 0-3-3M2 12h17a3 3 0 1 0-3-3M5 16h8a3 3 0 1 1-3 3"/>',
  angle: '<path d="M3 11 21 3l-8 18-2-8Z"/>',
  heat: '<path d="M9 13V5a3 3 0 0 1 6 0v8a5 5 0 1 1-6 0M12 9v8"/><circle cx="12" cy="17" r="1"/>',
  moisture:
    '<path d="M12 2C9 7 5 11 5 15a7 7 0 0 0 14 0c0-4-4-8-7-13Z M9 15q0 3 3 3"/>',
};
function icon(name, day = false) {
  return `<svg aria-hidden="true" viewBox="0 0 ${day ? "40 40" : "24 24"}" stroke-linecap="round" stroke-linejoin="round" fill="none" stroke="currentColor">${icons[name]}</svg>`;
}
const pct = (n) => (n * 100).toFixed(1) + "%";
const compass = (degrees) =>
  ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(degrees / 45) % 8];
const norm = (d) => (d + 360) % 360;
const bound = (x) => Math.min(100, Math.max(0, x));
const dateText = (day) =>
  new Date(day).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
const specs = [
  ["speed", "Wind speed · 10 m", 0, 300, 1, 100],
  ["angle", "Wind direction", -180, 180, 1, 0],
  ["heat", "Temperature · 2 m", -6, 6, 0.1, 0],
  ["moisture", "Humidity · 700 hPa", -30, 30, 1, 0],
];
let fields, cases, current, values, session, ort;
let selected = 5,
  generation = 0,
  pending = false;
const idx = (name) => fields.indexOf(name);
const speed = (w) =>
  Math.hypot(w[idx("u_wind_10m_ms")], w[idx("v_wind_10m_ms")]);
const bearing = (w) =>
  norm(
    (Math.atan2(-w[idx("u_wind_10m_ms")], -w[idx("v_wind_10m_ms")]) * 180) /
      Math.PI,
  );

function weather(original) {
  const w = original.slice();
  const factor = $("speed").valueAsNumber / 100;
  const angle = ($("angle").valueAsNumber * Math.PI) / 180;
  const cos = Math.cos(angle),
    sin = Math.sin(angle);
  fields.forEach((name, i) => {
    if (name.startsWith("u_wind_")) {
      const j = idx("v" + name.slice(1)),
        u = original[i],
        v = original[j];
      w[i] = factor * (u * cos + v * sin);
      w[j] = factor * (v * cos - u * sin);
    }
    if (name.startsWith("relative_humidity_") && $("moisture").valueAsNumber)
      w[i] = bound(original[i] + $("moisture").valueAsNumber);
  });
  w[idx("wind_gust_sfc_ms")] *= factor;
  if ($("heat").valueAsNumber) {
    for (const level of [2, 80, 100])
      w[idx(`temperature_${level}m_k`)] += $("heat").valueAsNumber;
    w[idx("dewpoint_2m_k")] = Math.min(
      w[idx("dewpoint_2m_k")],
      w[idx("temperature_2m_k")],
    );
  }
  return w;
}

function readouts() {
  const noon = current.weather[1];
  const format = {
    speed: (n) => ((speed(noon) * n) / 100).toFixed(1) + " m/s",
    angle: (n) => {
      const a = Math.round(norm(bearing(noon) + n)) % 360;
      return a + "° " + compass(a);
    },
    heat: (n) =>
      (noon[idx("temperature_2m_k")] - 273.15 + n).toFixed(1) + " °C",
    moisture: (n) =>
      bound(noon[idx("relative_humidity_700hpa_pct")] + n).toFixed(1) + "%",
  };
  for (const [id, , min, max] of specs) {
    const input = $(id),
      n = input.valueAsNumber,
      content = format[id](n);
    input.style.setProperty(
      "--progress",
      (100 * (n - min)) / (max - min) + "%",
    );
    input.setAttribute("aria-valuetext", content);
    $(id + "Out").textContent = content;
    $(id + "Min").textContent = id === "angle" ? "−180°" : format[id](min);
    $(id + "Max").textContent = id === "angle" ? "+180°" : format[id](max);
  }
}
function chart() {
  if (!values) return;
  const el = $("chart"),
    width = el.clientWidth,
    height = el.clientHeight;
  const step = (width - 53) / 10,
    x = (i) => 37 + i * step,
    y = (v) => 9 + (1 - v) * (height - 36);
  const pts = (arr) => arr.map((v, i) => [x(i), y(v)].join(",")).join(" ");
  const path = pts(values);
  const grid = [0, 0.25, 0.5, 0.75, 1]
    .map(
      (n) =>
        `<path stroke="var(--line)" stroke-dasharray="${n ? "3 4" : "0"}" d="M37 ${y(n)}H${x(10)}"/><text x="29" y="${y(n) + 4}">${n * 100}%</text>`,
    )
    .join("");
  const marks = values
    .map(
      (v, i) =>
        `<circle cx="${x(i)}" cy="${y(v)}" r="${i === selected ? 6 : 3}" fill="${i === selected ? "var(--sun)" : "var(--paper)"}" stroke="${i === selected ? "var(--paper)" : "var(--ridge)"}" stroke-width="2"/><text x="${x(i)}" y="${height - 5}" text-anchor="middle" fill="${selected === i ? "var(--rubric)" : "var(--muted)"}" font-weight="${selected === i ? 700 : 400}">${i * 10}</text>`,
    )
    .join("");
  const svg = `<svg aria-hidden="true" viewBox="0 0 ${width} ${height}" fill="var(--muted)" font-size="11" text-anchor="end">
  <defs><linearGradient id="fill" x2="0" y2="1"><stop stop-color="var(--distance)" stop-opacity=".46"/><stop offset="1" stop-color="var(--distance)" stop-opacity=".02"/></linearGradient></defs>
  ${grid}<polygon points="37,${y(0)} ${path} ${x(10)},${y(0)}" fill="url(#fill)"/>
  <path d="M${x(selected)} 9V${y(0)}" stroke="var(--rubric)" stroke-dasharray="4 3"/>
  <polyline points="${pts(current.baseline)}" stroke="var(--rubric)" stroke-dasharray="6 4" stroke-width="2" fill="none"/>
  <polyline points="${path}" fill="none" stroke="var(--ridge)" stroke-width="3" stroke-linejoin="round"/>
  <circle cx="${x(selected)}" cy="${y(values[selected])}" r="10" fill="var(--sun)" fill-opacity=".24"/>${marks}</svg>`;
  if (!el.firstChild) {
    el.innerHTML = svg;
    values.forEach((_, i) => {
      const b = document.createElement("button");
      b.onclick = () => {
        selected = i;
        render();
      };
      el.appendChild(b);
    });
  } else el.firstChild.outerHTML = svg;
  [...el.querySelectorAll("button")].forEach((b, i) => {
    b.style.left = x(i) + "px";
    b.style.width = Math.min(step, 31) + "px";
    b.title = `XC${i * 10} · ${pct(values[i])} (original ${pct(current.baseline[i])})`;
    b.setAttribute("aria-label", b.title);
    b.setAttribute("aria-pressed", selected === i);
  });
}
function render() {
  const p = values[selected],
    ref = current.baseline[selected],
    diff = (p - ref) * 100;
  $("score").textContent = pct(p);
  $("original").textContent = pct(ref);
  $("target").value = selected;
  $("meaning").textContent =
    `Chance of a recorded flight above ${selected * 10} XC points`;
  const same = Math.abs(diff) < 0.05;
  $("delta").textContent = same
    ? "No change"
    : (diff > 0 ? "+" : "−") + Math.abs(diff).toFixed(1) + " pp";
  $("delta").className = same ? "" : diff > 0 ? "up" : "down";
  $("delta").title = "Difference from the original in percentage points";
  chart();
}
async function run() {
  if (pending || !session) return;
  pending = true;
  const version = generation;
  const float = (arr) =>
    new ort.Tensor("float32", Float32Array.from(arr), [1, arr.length]);
  try {
    const inputs = {
      site: float(current.site),
      site_id: new ort.Tensor(
        "int64",
        BigInt64Array.of(BigInt(current.id)),
        [1],
      ),
      date: float(current.calendar),
    };
    current.weather.forEach(
      (w, i) => (inputs["weather_" + [9, 12, 15][i]] = float(weather(w))),
    );
    const result = await session.run(inputs);
    if (version === generation) {
      values = Array.from(result.predictions.data);
      render();
    }
  } catch (error) {
    fail(error);
  } finally {
    pending = false;
    if (version !== generation) run();
  }
}
function change() {
  readouts();
  generation++;
  requestAnimationFrame(run);
}
function reset() {
  for (const [id, , , , , initial] of specs) $(id).value = initial;
  values = current.baseline;
  render();
  change();
}
function choose(i) {
  current = cases[i];
  [...$("days").children].forEach((b, j) =>
    b.setAttribute("aria-pressed", i === j),
  );
  const rows = [
    ["10 m wind (m/s)", speed],
    ["Wind from (°)", bearing],
    ["Gust (m/s)", (w) => w[idx("wind_gust_sfc_ms")]],
    ["2 m temperature (°C)", (w) => w[idx("temperature_2m_k")] - 273.15],
    ["700 hPa humidity (%)", (w) => w[idx("relative_humidity_700hpa_pct")]],
  ];
  $("data").innerHTML =
    `<p>${current.name}, ${current.country} · ${current.site[2]} m launch · ${dateText(current.date)} 2025 · GFS grid ${current.grid[0]}° N, ${current.grid[1]}° E</p><table><thead><tr><th>Original profile</th><th>09 UTC</th><th>12 UTC</th><th>15 UTC</th></tr></thead><tbody>${rows.map(([label, fn]) => "<tr><td>" + label + "</td>" + current.weather.map((w) => "<td>" + fn(w).toFixed(1) + "</td>").join("") + "</tr>").join("")}</tbody></table>`;
  reset();
}
$("download").onclick = () => {
  const rows = [
    ["site_id", "date", "hour_utc", ...fields],
    ...current.weather.map((w, i) => [
      current.id,
      current.date,
      [9, 12, 15][i],
      ...w,
    ]),
  ];
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([rows.map((row) => row.join(",")).join("\n")], {
      type: "text/csv",
    }),
  );
  a.download = `glideator-${current.id}-${current.date}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
$("about").onclick = () => $("guide").showModal();
$("reset").onclick = reset;
$("target").onchange = (e) => {
  selected = Number(e.target.value);
  render();
};
function fail(error) {
  console.error(error);
  session = null;
  $("controls").disabled = true;
  $("status").innerHTML =
    'Simulation unavailable. Try reloading in a browser with WebAssembly support. <button onclick="location.reload()">Reload</button>';
  if (current) reset();
}
async function get(path) {
  const res = await fetch(path);
  if (!res.ok) throw Error(path + " " + res.status);
  return res;
}
async function init() {
  ({ fields, cases } = await (await get("cases.json")).json());
  $("days").innerHTML = cases
    .map(
      (c) =>
        `<button class="day" title="${c.name}, ${c.country} · ${c.site[2]} m">${icon(c.icon, true)}<span><b>${c.name}</b><small><time datetime="${c.date}">${dateText(c.date)}</time> · ${c.label}</small></span></button>`,
    )
    .join("");
  [...$("days").children].forEach((b, i) => (b.onclick = () => choose(i)));
  $("target").innerHTML = cases[0].baseline
    .map((_, i) => `<option value="${i}">XC${i * 10}</option>`)
    .join("");
  $("controls").innerHTML = specs
    .map(
      ([id, label, min, max, step]) =>
        `<div class="control"><div class="caption">${icon(id)}<label for="${id}">${label}</label><output id="${id}Out" for="${id}"></output></div><input id="${id}" type="range" min="${min}" max="${max}" step="${step}"><div aria-hidden="true" class="row limits"><span id="${id}Min"></span><span id="${id}Max"></span></div></div>`,
    )
    .join("");
  $("controls").oninput = change;
  choose(0);
  new ResizeObserver(chart).observe($("chart"));
  const [runtime, binary, weights] = await Promise.all([
    import("./ort.wasm.min.mjs"),
    get("runtime.gz"),
    get("model.onnx"),
  ]);
  ort = runtime;
  ort.env.wasm.numThreads = 1;
  const bytes = new Uint8Array(await binary.arrayBuffer());
  ort.env.wasm.wasmBinary =
    bytes[0] === 31
      ? new Uint8Array(
          await new Response(
            new Blob([bytes])
              .stream()
              .pipeThrough(new DecompressionStream("gzip")),
          ).arrayBuffer(),
        )
      : bytes;
  session = await ort.InferenceSession.create(
    new Uint8Array(await weights.arrayBuffer()),
    { executionProviders: ["wasm"] },
  );
  $("controls").disabled = false;
  $("status").textContent = "Values at 12 UTC · changes apply all day";
  run();
}
init().catch(fail);
