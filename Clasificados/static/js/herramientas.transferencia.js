/* =========================================================
   Herramientas: Transferencia (usado) y Patentamiento (0km)
   - Sin dependencias extra; usa Bootstrap ya cargado.
   - Parámetros compartibles por URL.
   - Formato ARS estilo "50.000.000" (sin ,00 si exacto).
   ========================================================= */

/* ---------- Datos provistos (patentamiento 0km) ---------- */
const gastosFijosPatentamiento = {
  tituloAutomotor: 1120,
  cedula: 5250,
  chapaPatente: 12110,
  altaImpositiva: 3490,
  formulario01Nacional: 24070,
  formulario01Importado: 43370,
  formulario12: 6120,
  formulario13: 3390
};

const alicuotasPatentamiento = {
  "BUENOS AIRES": 0.025, "CATAMARCA": 0.01, "CHACO": 0.01, "CHUBUT": 0.02,
  "CABA": 0.03, "CORDOBA": 0.015, "CORRIENTES": 0.01, "ENTRE RIOS": 0.0225,
  "FORMOSA": 0.015, "JUJUY": 0.02, "LA PAMPA": 0, "LA RIOJA": 0.0075,
  "MENDOZA": 0.03, "MISIONES": 0.03, "NEUQUEN": 0.015, "RÍO NEGRO": 0.02,
  "SALTA": 0.025, "SAN JUAN": 0, "SAN LUIS": 0.005, "SANTA CRUZ": 0.03,
  "SANTA FE": 0.012, "SANTIAGO DEL ESTERO": 0, "TIERRA DEL FUEGO": 0.01, "TUCUMAN": 0
};

/* ---------- Datos provistos (transferencia usado) ---------- */
const gastosFijosTransferencia = 17068; // $17.068
const tasasTransferencia = {
  "BUENOS AIRES": 0.046, "CATAMARCA": 0.026, "CHACO": 0.031, "CHUBUT": 0.036,
  "CABA": 0.046, "CORDOBA": 0.031, "CORRIENTES": 0.026, "ENTRE RIOS": 0.031,
  "FORMOSA": 0.023, "JUJUY": 0.036, "LA PAMPA": 0.026, "LA RIOJA": 0.023,
  "MENDOZA": 0.031, "MISIONES": 0.046, "NEUQUEN": 0.03, "RÍO NEGRO": 0.036,
  "SALTA": 0.041, "SAN JUAN": 0.021, "SAN LUIS": 0.021, "SANTA CRUZ": 0.046,
  "SANTA FE": 0.028, "SANTIAGO DEL ESTERO": 0.026, "TIERRA DEL FUEGO": 0.026, "TUCUMAN": 0.026
};

/* ---------- Provincias ---------- */
const PROVINCIAS = [
  "BUENOS AIRES","CATAMARCA","CHACO","CHUBUT",
  "CABA","CORDOBA","CORRIENTES","ENTRE RIOS",
  "FORMOSA","JUJUY","LA PAMPA","LA RIOJA",
  "MENDOZA","MISIONES","NEUQUEN","RÍO NEGRO",
  "SALTA","SAN JUAN","SAN LUIS","SANTA CRUZ",
  "SANTA FE","SANTIAGO DEL ESTERO","TIERRA DEL FUEGO","TUCUMAN"
];

/* =========================================================
   Utilidades
   ========================================================= */
function parseNumberAR(str) {
  // Permite 12.345.678,90 o 12345678.90 o "35.299.000"
  if (!str) return 0;
  str = String(str).trim();
  // Si tiene coma decimal, reemplazar punto de miles y luego cambiar coma por punto
  if (str.includes(",")) {
    str = str.replace(/\./g, "").replace(",", ".");
  } else {
    // No tiene coma, quitar puntos de miles
    str = str.replace(/\./g, "");
  }
  const n = Number(str);
  return isFinite(n) ? n : 0;
}

function formatARS(value) {
  const n = Number(value || 0);
  const fixed = n.toFixed(2);                // "1234567.00"
  let [ent, dec] = fixed.split(".");         // ["1234567", "00"]
  // Miles con . (puntos)
  ent = ent.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  // Si decimales son "00", no mostrar
  return dec === "00" ? `${ent}` : `${ent},${dec}`;
}

function setSelectOptions(select, options, keepValue) {
  if (!select) return;
  const current = keepValue ? select.value : null;
  select.innerHTML = options.map(v => `<option value="${v}">${v}</option>`).join("");
  if (keepValue && current && options.includes(current)) {
    select.value = current;
  }
}

/* =========================================================
   Cálculos
   ========================================================= */
function calcularTransferencia(precio, provincia) {
  const arancel = precio * 0.01;
  const tasa = tasasTransferencia[provincia] || 0;
  const impuestoProvincial = precio * tasa;
  const gastos = gastosFijosTransferencia;
  return {
    arancel,
    impuestoProvincial,
    gastosFijos: gastos,
    total: arancel + impuestoProvincial + gastos,
    aliqLabel: `${(tasa * 100).toFixed(1).replace(".0", "")}% ${provincia}`
  };
}

function totalGastosPatentamiento(origen) {
  // Sumamos todos los conceptos, el 01 depende del origen
  const base = gastosFijosPatentamiento;
  const subtotal =
    base.tituloAutomotor +
    base.cedula +
    base.chapaPatente +
    base.altaImpositiva +
    base.formulario12 +
    base.formulario13 +
    (origen === "importado" ? base.formulario01Importado : base.formulario01Nacional);
  return subtotal;
}

function calcularPatentamiento(precio, esNacional, provincia) {
  const arancel = esNacional ? precio * 0.015 : precio * 0.02;
  const tasa = alicuotasPatentamiento[provincia] || 0;
  const impuestoProvincial = precio * tasa;
  const gastos = totalGastosPatentamiento(esNacional ? "nacional" : "importado");
  return {
    arancel,
    impuestoProvincial,
    gastosFijos: gastos,
    total: arancel + impuestoProvincial + gastos,
    aliqLabel: `${(tasa * 100).toFixed(2).replace(/\.?0+$/,"")}% ${provincia}`,
    arancelTag: esNacional ? "1,5% (Nac/Mercosur)" : "2% (Importado)"
  };
}

/* =========================================================
   DOM wiring
   ========================================================= */
document.addEventListener("DOMContentLoaded", () => {
  // Transferencia (usado)
  const uProv = document.getElementById("u-provincia");
  const uPrecio = document.getElementById("u-precio");
  const uArancel = document.getElementById("u-arancel");
  const uImp = document.getElementById("u-impuesto");
  const uAliq = document.getElementById("u-aliq");
  const uGastos = document.getElementById("u-gastos");
  const uTotal = document.getElementById("u-total");
  const uCopy = document.getElementById("u-copy");
  const uReset = document.getElementById("u-reset");

  // Patentamiento (0km)
  const cProv = document.getElementById("c-provincia");
  const cPrecio = document.getElementById("c-precio");
  const cArancel = document.getElementById("c-arancel");
  const cImp = document.getElementById("c-impuesto");
  const cAliq = document.getElementById("c-aliq");
  const cArancelTag = document.getElementById("c-arancel-tag");
  const cGastosTot = document.getElementById("c-gastos-total");
  const cGastosList = document.getElementById("c-gastos-list");
  const cTotal = document.getElementById("c-total");
  const cCopy = document.getElementById("c-copy");
  const cReset = document.getElementById("c-reset");

  // Poblar selects
  setSelectOptions(uProv, PROVINCIAS);
  setSelectOptions(cProv, PROVINCIAS);

  // Estado inicial desde URL
  const params = new URLSearchParams(location.search);

  // --- Usado ---
  const uProvinciaInit = params.get("u_prov") || "CABA";
  const uPrecioInit = params.get("u_precio") || "";
  uProv.value = PROVINCIAS.includes(uProvinciaInit) ? uProvinciaInit : "CABA";
  uPrecio.value = uPrecioInit;

  // --- 0km ---
  const cProvinciaInit = params.get("c_prov") || "CABA";
  const cPrecioInit = params.get("c_precio") || "";
  const cOrigenInit = (params.get("c_origen") || "nacional").toLowerCase();
  cProv.value = PROVINCIAS.includes(cProvinciaInit) ? cProvinciaInit : "CABA";
  cPrecio.value = cPrecioInit;
  const cNac = document.getElementById("c-nac");
  const cImpRadio = document.getElementById("c-imp");
  if (cOrigenInit === "importado") cImpRadio.checked = true; else cNac.checked = true;

  /* ---------- Render funciones ---------- */
  function renderUsado() {
    const provincia = uProv.value;
    const precio = parseNumberAR(uPrecio.value);
    if (!precio || precio < 0) {
      uArancel.textContent = "—";
      uImp.textContent = "—";
      uAliq.textContent = "—";
      uGastos.textContent = "—";
      uTotal.textContent = "—";
      return;
    }
    const r = calcularTransferencia(precio, provincia);
    uArancel.textContent = `$ ${formatARS(r.arancel)}`;
    uImp.textContent = `$ ${formatARS(r.impuestoProvincial)}`;
    uAliq.textContent = r.aliqLabel;
    uGastos.textContent = `$ ${formatARS(r.gastosFijos)}`;
    uTotal.textContent = `$ ${formatARS(r.total)}`;
  }

  function renderCero() {
    const provincia = cProv.value;
    const precio = parseNumberAR(cPrecio.value);
    const esNacional = document.getElementById("c-nac").checked;
    if (!precio || precio < 0) {
      cArancel.textContent = "—";
      cImp.textContent = "—";
      cAliq.textContent = "—";
      cArancelTag.textContent = "—";
      cGastosTot.textContent = "—";
      cGastosList.innerHTML = "";
      cTotal.textContent = "—";
      return;
    }
    const r = calcularPatentamiento(precio, esNacional, provincia);
    cArancel.textContent = `$ ${formatARS(r.arancel)}`;
    cImp.textContent = `$ ${formatARS(r.impuestoProvincial)}`;
    cAliq.textContent = r.aliqLabel;
    cArancelTag.textContent = r.arancelTag;
    cGastosTot.textContent = `$ ${formatARS(r.gastosFijos)}`;

    // Desglose
    const g = gastosFijosPatentamiento;
    const fila = (label, val) =>
      `<div class="d-flex align-items-center justify-content-between py-1 border-soft border-top">
         <span class="text-secondary">${label}</span>
         <span class="fw-semibold">$ ${formatARS(val)}</span>
       </div>`;
    const g01 = esNacional ? g.formulario01Nacional : g.formulario01Importado;
    cGastosList.innerHTML = [
      fila("Título automotor", g.tituloAutomotor),
      fila("Cédula", g.cedula),
      fila("Chapas patente", g.chapaPatente),
      fila("Alta impositiva", g.altaImpositiva),
      fila("Formulario 01", g01),
      fila("Formulario 12", g.formulario12),
      fila("Formulario 13", g.formulario13)
    ].join("");

    cTotal.textContent = `$ ${formatARS(r.total)}`;
  }

  /* ---------- Eventos: Usado ---------- */
  uProv.addEventListener("change", () => { renderUsado(); syncUrl(); });
  uPrecio.addEventListener("input", () => { renderUsado(); syncUrl(); });

  uCopy.addEventListener("click", async () => {
    const url = buildUrl({
      u_prov: uProv.value,
      u_precio: uPrecio.value
    });
    await navigator.clipboard.writeText(url);
    toast("Enlace copiado");
  });

  uReset.addEventListener("click", () => {
    uProv.value = "CABA";
    uPrecio.value = "";
    renderUsado(); syncUrl();
  });

  /* ---------- Eventos: 0km ---------- */
  cProv.addEventListener("change", () => { renderCero(); syncUrl(); });
  cPrecio.addEventListener("input", () => { renderCero(); syncUrl(); });
  document.getElementById("c-nac").addEventListener("change", () => { renderCero(); syncUrl(); });
  document.getElementById("c-imp").addEventListener("change", () => { renderCero(); syncUrl(); });

  cCopy.addEventListener("click", async () => {
    const url = buildUrl({
      c_prov: cProv.value,
      c_precio: cPrecio.value,
      c_origen: document.getElementById("c-nac").checked ? "nacional" : "importado"
    });
    await navigator.clipboard.writeText(url);
    toast("Enlace copiado");
  });

  cReset.addEventListener("click", () => {
    cProv.value = "CABA";
    cPrecio.value = "";
    document.getElementById("c-nac").checked = true;
    renderCero(); syncUrl();
  });

  /* ---------- Helpers de URL/Toast ---------- */
  function buildUrl(extraParams) {
    const u = new URL(location.href);
    const p = new URLSearchParams();
    // conservar pestaña activa
    const activeTab = document.querySelector("#calcTabs .nav-link.active")?.id?.includes("cero") ? "cero" : "usado";
    p.set("tab", activeTab);

    // Usado
    const up = uProv.value || "CABA";
    const upr = uPrecio.value || "";
    if (upr) { p.set("u_prov", up); p.set("u_precio", upr); }

    // 0km
    const cp = cProv.value || "CABA";
    const cpr = cPrecio.value || "";
    const co = document.getElementById("c-nac").checked ? "nacional" : "importado";
    if (cpr) { p.set("c_prov", cp); p.set("c_precio", cpr); p.set("c_origen", co); }

    // + extras que se quieran forzar
    for (const k in extraParams) { p.set(k, extraParams[k]); }

    u.search = p.toString();
    return u.toString();
  }

  function syncUrl() {
    const url = buildUrl({});
    window.history.replaceState({}, "", url);
  }

  function toast(msg) {
    // mini toast liviano
    const el = document.createElement("div");
    el.textContent = msg;
    el.style.position = "fixed";
    el.style.left = "50%";
    el.style.bottom = "20px";
    el.style.transform = "translateX(-50%)";
    el.style.background = "rgba(0,0,0,.8)";
    el.style.color = "#fff";
    el.style.padding = ".4rem .7rem";
    el.style.borderRadius = "8px";
    el.style.fontSize = ".875rem";
    el.style.zIndex = "2000";
    document.body.appendChild(el);
    setTimeout(() => { el.remove(); }, 1400);
  }

  /* ---------- Restaurar tab desde URL ---------- */
  const tabParam = params.get("tab");
  if (tabParam === "cero") {
    const btn = document.getElementById("cero-tab");
    const tab = new bootstrap.Tab(btn);
    tab.show();
  }

  // Render inicial
  renderUsado();
  renderCero();
  syncUrl();
});
