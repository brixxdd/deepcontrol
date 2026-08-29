/* ==========================================================================
   DeepControl · Lógica del frontend (app.js)
   Comunica con el backend Python mediante Eel.
   ========================================================================== */

const MODELS = ["Flash", "Pro", "Vision Exp"];

let barChart = null;
let lineChart = null;

/* ---------- Utilidades ---------- */
function fmtUSD(x) {
  return "$" + Number(x || 0).toFixed(2);
}
function fmtUSD4(x) {
  return "$" + Number(x || 0).toFixed(4);
}
function fmtInt(x) {
  return Number(x || 0).toLocaleString("es-MX");
}

// Mapa de nombres de modelo de la API a nombres amigables.
const MODEL_FRIENDLY = {
  "deepseek-chat": "Flash",
  "deepseek-v4-flash": "Flash",
  "deepseek-reasoner": "Pro",
  "deepseek-v4-pro": "Pro",
  "deepseek-vision": "Vision Exp",
  "deepseek-v4-vision": "Vision Exp",
};
function friendlyModel(m) {
  return MODEL_FRIENDLY[m] || m || "—";
}
function todayISO() {
  return new Date().toISOString().slice(0, 10);
}
function toast(mensaje, tipo = "info") {
  const box = document.getElementById("toasts");
  const el = document.createElement("div");
  el.className = "toast " + tipo;
  el.textContent = mensaje;
  box.appendChild(el);
  setTimeout(() => { el.style.opacity = "0"; el.style.transition = "opacity .4s"; }, 3800);
  setTimeout(() => el.remove(), 4300);
}
function showSpinner(on) {
  document.getElementById("spinner").classList.toggle("hidden", !on);
}
function setBtnBusy(btnId, busy, textoNormal) {
  const b = document.getElementById(btnId);
  if (!b) return;
  if (busy) { b.dataset.txt = b.textContent; b.textContent = "…"; b.disabled = true; }
  else { b.textContent = b.dataset.txt || textoNormal; b.disabled = false; }
}

/* ---------- Pestañas ---------- */
function switchTab(nombre) {
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === nombre));
  document.querySelectorAll(".panel").forEach(p => p.classList.toggle("active", p.id === "tab-" + nombre));
}

/* ---------- Inicialización ---------- */
async function init() {
  try {
    const res = await eel.py_get_dashboard()();
    if (!res.ok) throw new Error(res.error);

    renderSettings(res.settings);

    if (!res.settings.api_key) {
      document.getElementById("overlay").classList.remove("hidden");
    } else if (res.settings.auto_sync) {
      // Sincronización automática al abrir (activada por defecto).
      doSync(true);
    }
    renderDashboard(res);
  } catch (e) {
    toast("No se pudo conectar con el backend de Python: " + e, "error");
  }
}

/* ---------- Dashboard ---------- */
async function renderDashboard(res) {
  document.getElementById("mSpent").textContent = fmtUSD(res.total_spent);
  document.getElementById("mRequests").textContent = fmtInt(res.total_requests);
  document.getElementById("mTokens").textContent = fmtInt(res.total_tokens);
  document.getElementById("lastSync").textContent =
    "Última sincronización: " + (res.last_sync || "nunca");

  // Saldo: se prefiere el real de la API; si falla, el local del JSON.
  const bal = document.getElementById("mBalance");
  const src = document.getElementById("balanceSource");
  const card = document.getElementById("card-balance");
  card.classList.remove("critical", "ok");

  const apiBal = await eel.py_get_balance()();
  if (apiBal.ok) {
    bal.textContent = fmtUSD(apiBal.balance);
    src.textContent = "saldo real de la API";
  } else {
    bal.textContent = fmtUSD(res.balance);
    src.textContent = "saldo local (API no disponible)";
  }
  if (parseFloat(bal.textContent.replace(/[$,\s]/g, "")) < 1) {
    card.classList.add("critical");
  } else {
    card.classList.add("ok");
  }

  renderBarChart(res.charts.bar_fechas, res.charts.bar_gastos);
  renderProjections(res.projections);
  renderRecords(res.records);
}

function renderBarChart(fechas, gastos) {
  const ctx = document.getElementById("chartBar");
  if (barChart) barChart.destroy();
  if (!window.Chart) { toast("Chart.js no se pudo cargar", "error"); return; }
  barChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: fechas,
      datasets: [{
        label: "Gasto (USD)",
        data: gastos,
        backgroundColor: "rgba(91,140,255,0.55)",
        borderColor: "rgba(91,140,255,1)",
        borderWidth: 1,
        borderRadius: 6,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { labels: { color: "#eef1ff" } } },
      scales: {
        x: { ticks: { color: "rgba(238,241,255,0.7)" }, grid: { color: "rgba(255,255,255,0.05)" } },
        y: { ticks: { color: "rgba(238,241,255,0.7)", callback: v => "$" + Number(v).toFixed(2) }, grid: { color: "rgba(255,255,255,0.05)" } },
      },
    },
  });
}

/* ---------- Proyecciones ---------- */
function renderProjections(proj) {
  document.getElementById("pAvg").textContent = fmtUSD(proj.avg_daily);
  document.getElementById("pSpent").textContent = fmtUSD(proj.spent_14);
  document.getElementById("pBalance").textContent = fmtUSD(proj.balance_14);

  const dias = proj.days_remaining;
  const light = document.getElementById("trafficLight");
  light.classList.remove("green", "yellow", "red");

  if (dias === null) {
    document.getElementById("pDays").textContent = "—";
    document.getElementById("pSummary").textContent = "Sin gasto registrado";
    document.getElementById("pSummarySub").textContent =
      "Registra o sincroniza consumo para proyectar.";
    light.classList.add("yellow");
    return;
  }
  document.getElementById("pDays").textContent = dias + " días";

  const resumen = `Al ritmo actual, el saldo durará ${dias} días.`;
  document.getElementById("pSummary").textContent = resumen;
  document.getElementById("pSummarySub").textContent =
    "Gasto estimado en 14 días: " + fmtUSD(proj.spent_14) +
    " · Requests: " + fmtInt(proj.requests_14) +
    " · Tokens: " + fmtInt(proj.tokens_14);

  if (dias > 30) light.classList.add("green");
  else if (dias >= 10) light.classList.add("yellow");
  else light.classList.add("red");

  renderLineChart();
}

async function renderLineChart() {
  const res = await eel.py_get_dashboard()();
  if (!res.ok) return;
  const ctx = document.getElementById("chartLine");
  if (lineChart) lineChart.destroy();
  if (!window.Chart) return;
  lineChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: res.charts.line_fechas,
      datasets: [{
        label: "Gasto (USD)",
        data: res.charts.line_gastos,
        borderColor: "rgba(53,208,186,1)",
        backgroundColor: "rgba(53,208,186,0.12)",
        fill: true,
        tension: 0.35,
        pointRadius: 2,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { labels: { color: "#eef1ff" } } },
      scales: {
        x: { ticks: { color: "rgba(238,241,255,0.6)", maxTicksLimit: 10 }, grid: { color: "rgba(255,255,255,0.05)" } },
        y: { ticks: { color: "rgba(238,241,255,0.7)", callback: v => "$" + Number(v).toFixed(2) }, grid: { color: "rgba(255,255,255,0.05)" } },
      },
    },
  });
}

/* ---------- Registros ---------- */
function renderRecords(records) {
  const tbody = document.getElementById("recordsBody");
  const orden = [...records].sort((a, b) =>
    String(b.fecha).localeCompare(String(a.fecha)));
  const slice = orden.slice(0, 50);
  if (slice.length === 0) {
    tbody.innerHTML = '<tr><td colspan="9" style="text-align:center;color:var(--text-dim)">Aún no hay registros</td></tr>';
    return;
  }
  tbody.innerHTML = "";
  slice.forEach(r => {
    const tr = document.createElement("tr");
    const tin = r.tokens_in !== undefined ? fmtInt(r.tokens_in) : "—";
    const tout = r.tokens_out !== undefined ? fmtInt(r.tokens_out) : "—";
    const chit = r.cache_hit !== undefined ? fmtInt(r.cache_hit) : "—";
    const cmiss = r.cache_miss !== undefined ? fmtInt(r.cache_miss) : "—";
    const source = r.source === "api" ? "api" : "manual";
    const origen = source === "api" ? "API" : "Manual";
    tr.innerHTML = `
      <td>${r.fecha}</td>
      <td>${friendlyModel(r.modelo)}</td>
      <td>${tin}</td>
      <td>${tout}</td>
      <td>${chit}</td>
      <td>${cmiss}</td>
      <td>${fmtUSD4(r.costo)}</td>
      <td><span class="badge ${source}">${origen}</span></td>
      <td><button class="btn-del" onclick="delRecord('${r.fecha}', '${r.modelo || ""}', '${source}')">✕</button></td>`;
    tbody.appendChild(tr);
  });
}

async function delRecord(fecha, modelo, source) {
  if (!confirm("¿Eliminar este registro?")) return;
  showSpinner(true);
  const res = await eel.py_delete_record({ fecha, modelo, source })();
  showSpinner(false);
  if (res.ok) { toast("Registro eliminado", "success"); refreshAll(); }
  else toast(res.error || "No se pudo eliminar", "error");
}

/* ---------- Formulario de registro ---------- */
function setFormDefaultDate() {
  document.getElementById("f_fecha").value = todayISO();
}

async function calcCost() {
  const p = {
    tokens_in: Number(document.getElementById("f_tin").value || 0),
    tokens_out: Number(document.getElementById("f_tout").value || 0),
    cache_hit: Number(document.getElementById("f_chit").value || 0),
    cache_miss: Number(document.getElementById("f_cmiss").value || 0),
  };
  const res = await eel.py_estimate_cost(p)();
  if (res.ok) {
    document.getElementById("f_costo").value = res.costo;
    toast("Costo estimado: $" + Number(res.costo).toFixed(6), "info");
  } else {
    toast(res.error || "Error al estimar", "error");
  }
}

document.addEventListener("submit", async (e) => {
  if (e.target.id !== "recordForm") return;
  e.preventDefault();
  const costoRaw = document.getElementById("f_costo").value;
  const payload = {
    fecha: document.getElementById("f_fecha").value,
    modelo: document.getElementById("f_modelo").value,
    tokens_in: Number(document.getElementById("f_tin").value || 0),
    tokens_out: Number(document.getElementById("f_tout").value || 0),
    cache_hit: Number(document.getElementById("f_chit").value || 0),
    cache_miss: Number(document.getElementById("f_cmiss").value || 0),
    costo: costoRaw === "" ? -1 : Number(costoRaw),
  };
  showSpinner(true);
  const res = await eel.py_add_record(payload)();
  showSpinner(false);
  if (res.ok) {
    toast("Registro guardado", "success");
    e.target.reset();
    setFormDefaultDate();
    refreshAll();
  } else {
    toast(res.error || "No se pudo guardar", "error");
  }
});

/* ---------- Sincronización ---------- */
async function doSync(auto = false) {
  const btnId = "btnSync";
  setBtnBusy(btnId, true, "⟳ Sincronizar");
  showSpinner(true);
  try {
    // 1) Trae el historial real de los últimos 30 días desde la API.
    const hist = await eel.get_usage_history("", 30)();
    if (!hist.ok) {
      const msg = hist.error || "Error al obtener el historial";
      // El endpoint de uso no existe en la API real de DeepSeek.
      if (/usage|404/.test(msg)) {
        toast("El endpoint de uso (billing/usage) no existe en la API real. Se usa el modo manual.", "info");
      } else {
        toast(msg, "error");
      }
      if (auto) toast("Usando modo manual", "info");
      return;
    }
    // 2) Guarda los registros en el JSON (sin duplicados, sin tocar manuales).
    const saved = await eel.py_save_usage(hist.records)();
    if (saved.ok) {
      toast(`Sincronizados ${saved.count} registros de la API`, "success");
      refreshAll();
    } else {
      toast(saved.error || "Error al guardar los registros", "error");
    }
  } finally {
    showSpinner(false);
    setBtnBusy(btnId, false, "⟳ Sincronizar");
  }
}

/* ---------- Configuración ---------- */
function renderSettings(settings) {
  document.getElementById("s_key").value = settings.api_key || "";
  document.getElementById("s_balance").value =
    settings.initial_balance == null ? "" : settings.initial_balance;
  document.getElementById("s_model").value = settings.model || "Flash";
  document.getElementById("s_autosync").checked = settings.auto_sync !== false;
  buildPrices(settings.prices);
}

function buildPrices(precios) {
  const grid = document.getElementById("pricesGrid");
  const campos = [
    ["input_per_million", "Entrada (input)"],
    ["output_per_million", "Salida (output)"],
    ["cache_hit_per_million", "Cache acierto (hit)"],
    ["cache_miss_per_million", "Cache fallo (miss)"],
  ];
  grid.innerHTML = "";
  campos.forEach(([clave, etiqueta]) => {
    const label = document.createElement("label");
    label.innerHTML = `${etiqueta} <input type="number" id="p_${clave}" step="0.0001" min="0" value="${precios && precios[clave] != null ? precios[clave] : 0}">`;
    grid.appendChild(label);
  });
}

function toggleKey() {
  const input = document.getElementById("s_key");
  input.type = input.type === "password" ? "text" : "password";
}
function toggleKeyModal() {
  const input = document.getElementById("m_key");
  input.type = input.type === "password" ? "text" : "password";
}

async function saveKey() {
  const key = document.getElementById("s_key").value.trim();
  showSpinner(true);
  const res = await eel.py_save_api_key(key)();
  showSpinner(false);
  if (res.ok) toast("API Key guardada", "success");
  else toast(res.error || "Error al guardar", "error");
}

async function saveInitialKey() {
  const key = document.getElementById("m_key").value.trim();
  if (!key) { toast("Escribe una API Key", "error"); return; }
  showSpinner(true);
  const res = await eel.py_save_api_key(key)();
  showSpinner(false);
  if (res.ok) {
    document.getElementById("overlay").classList.add("hidden");
    toast("API Key guardada. Bienvenido", "success");
    doSync(true);
  } else {
    toast(res.error || "Error al guardar", "error");
  }
}

async function saveSettings() {
  const payload = {
    initial_balance: Number(document.getElementById("s_balance").value || 0),
    model: document.getElementById("s_model").value,
    api_key: document.getElementById("s_key").value.trim(),
    auto_sync: document.getElementById("s_autosync").checked,
    input_per_million: Number(document.getElementById("p_input_per_million").value || 0),
    output_per_million: Number(document.getElementById("p_output_per_million").value || 0),
    cache_hit_per_million: Number(document.getElementById("p_cache_hit_per_million").value || 0),
    cache_miss_per_million: Number(document.getElementById("p_cache_miss_per_million").value || 0),
  };
  showSpinner(true);
  const res = await eel.py_save_settings(payload)();
  showSpinner(false);
  if (res.ok) { toast("Configuración guardada", "success"); refreshAll(); }
  else toast(res.error || "Error al guardar", "error");
}

async function verifyApi() {
  showSpinner(true);
  const res = await eel.py_verify_api()();
  showSpinner(false);
  if (res.ok) toast("Conexión correcta · Saldo: " + fmtUSD(res.balance), "success");
  else toast("Error: " + res.error, "error");
}

async function exportData() {
  showSpinner(true);
  const res = await eel.py_export_data()();
  showSpinner(false);
  if (res.ok) toast("Respaldo guardado en: " + res.path, "success");
  else toast(res.error || "No se pudo exportar", "error");
}

async function clearData() {
  if (!confirm("¿Seguro que quieres borrar TODOS los datos?")) return;
  showSpinner(true);
  const res = await eel.py_clear_data()();
  showSpinner(false);
  if (res.ok) { toast("Datos restablecidos", "info"); refreshAll(); }
  else toast(res.error || "Error al borrar", "error");
}

/* ---------- Recarga completa ---------- */
async function refreshAll() {
  const res = await eel.py_get_dashboard()();
  if (res.ok) {
    renderSettings(res.settings);
    renderDashboard(res);
    renderProjections(res.projections);
  } else {
    toast(res.error || "Error al recargar", "error");
  }
}

/* ---------- Arranque ---------- */
setFormDefaultDate();
if (typeof eel !== "undefined") {
  window.addEventListener("DOMContentLoaded", () => init());
} else {
  document.addEventListener("DOMContentLoaded", () =>
    toast("Eel no está disponible: ejecuta la app con 'deepcontrol' o 'python main.py'", "error"));
}
