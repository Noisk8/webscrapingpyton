const STORAGE_KEYS = {
  theme: "secop_theme_v1",
  view: "secop_view_v1",
  history: "secop_history_v1",
};

const DEFAULT_DATASETS = [
  "SECOP II - Procesos (p6dx-8zbt)",
  "SECOP II - Contratos electrónicos (jbjy-vk9h)",
];

const MODE_CONFIG = {
  keyword: {
    placeholder: "Ej: tecnología, hospital, alcaldía, CO1.PCCNTR...",
    hint: "Busca por objeto del contrato, entidad contratante, proveedor, referencia o ID del proceso.",
    showDataset: true,
    showLimit: true,
  },
  url: {
    placeholder: "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=...",
    hint: "Pega la URL pública del proceso en SECOP II (debe contener el parámetro noticeUID).",
    showDataset: true,
    showLimit: false,
  },
  provider: {
    placeholder: "Ej: 890900608 o 900.123.456-7",
    hint: "Consulta la ficha oficial del proveedor registrado en SECOP II (dataset qmzu-gj57) usando su NIT.",
    showDataset: false,
    showLimit: false,
  },
};

const state = {
  mode: "keyword",
  view: localStorage.getItem(STORAGE_KEYS.view) || "cards",
  records: [],
  filteredRecords: [],
  skip: 0,
  limit: 20,
  hasMore: false,
  lastQuery: null,
  history: loadHistory(),
};

// --- Elementos DOM ---
const el = {
  themeToggle: document.getElementById("theme-toggle"),
  sunIcon: document.getElementById("theme-icon-sun"),
  moonIcon: document.getElementById("theme-icon-moon"),
  statusPill: document.getElementById("status-pill"),
  statusText: document.getElementById("status"),
  modeTabs: Array.from(document.querySelectorAll(".mode-tab")),
  form: document.getElementById("search-form"),
  queryInput: document.getElementById("query"),
  clearQueryBtn: document.getElementById("clear-query-btn"),
  datasetWrapper: document.getElementById("dataset-wrapper"),
  datasetSelect: document.getElementById("dataset"),
  limitWrapper: document.getElementById("limit-wrapper"),
  limitSelect: document.getElementById("limit"),
  toggleFiltersBtn: document.getElementById("toggle-filters-btn"),
  filtersBadge: document.getElementById("filters-badge"),
  advancedFilters: document.getElementById("advanced-filters"),
  filterDepartamento: document.getElementById("filter-departamento"),
  filterModalidad: document.getElementById("filter-modalidad"),
  filterFechaDesde: document.getElementById("filter-fecha-desde"),
  filterFechaHasta: document.getElementById("filter-fecha-hasta"),
  filterValorMin: document.getElementById("filter-valor-min"),
  filterValorMax: document.getElementById("filter-valor-max"),
  clearFiltersBtn: document.getElementById("clear-filters-btn"),
  submitBtn: document.getElementById("submit-btn"),
  modeHint: document.getElementById("mode-hint"),
  quickExamples: document.getElementById("quick-examples"),
  exampleChips: Array.from(document.querySelectorAll("#quick-examples .chip")),
  historyBar: document.getElementById("history-bar"),
  historyChips: document.getElementById("history-chips"),
  clearHistoryBtn: document.getElementById("clear-history-btn"),
  summaryStrip: document.getElementById("summary-strip"),
  kpiCount: document.getElementById("kpi-count"),
  kpiDataset: document.getElementById("kpi-dataset"),
  kpiTotalValue: document.getElementById("kpi-total-value"),
  kpiEntities: document.getElementById("kpi-entities"),
  kpiSuppliers: document.getElementById("kpi-suppliers"),
  resultsTitle: document.getElementById("results-title"),
  resultsSubtitle: document.getElementById("results-subtitle"),
  toolbarControls: document.getElementById("toolbar-controls"),
  localFilter: document.getElementById("local-filter"),
  statusFilter: document.getElementById("status-filter"),
  sortSelect: document.getElementById("sort-select"),
  viewBtns: Array.from(document.querySelectorAll(".view-btn")),
  exportCsvBtn: document.getElementById("export-csv-btn"),
  exportJsonBtn: document.getElementById("export-json-btn"),
  contractSelector: document.getElementById("contract-selector"),
  contractSelectorList: document.getElementById("contract-selector-list"),
  contractSelectorCancel: document.getElementById("contract-selector-cancel"),
  resultsContainer: document.getElementById("results-container"),
  paginationBar: document.getElementById("pagination-bar"),
  paginationInfo: document.getElementById("pagination-info"),
  prevPageBtn: document.getElementById("prev-page-btn"),
  nextPageBtn: document.getElementById("next-page-btn"),
  pageIndicator: document.getElementById("page-indicator"),
  toast: document.getElementById("toast"),
  drawerBackdrop: document.getElementById("drawer-backdrop"),
  drawer: document.getElementById("detail-drawer"),
  drawerBadges: document.getElementById("drawer-badges"),
  drawerTitle: document.getElementById("drawer-title"),
  drawerSubtitle: document.getElementById("drawer-subtitle"),
  drawerClose: document.getElementById("drawer-close"),
  drawerBody: document.getElementById("drawer-body"),
  drawerFooter: document.getElementById("drawer-footer"),
  modalBackdrop: document.getElementById("modal-backdrop"),
  modal: document.getElementById("modal"),
  modalTitle: document.getElementById("modal-title"),
  modalBody: document.getElementById("modal-body"),
  modalClose: document.getElementById("modal-close"),
};

// --- Inicialización ---
document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  initViewButtons();
  setMode("keyword");
  loadDatasets();
  renderHistory();
  bindEvents();
});

function bindEvents() {
  el.themeToggle.addEventListener("click", toggleTheme);

  el.modeTabs.forEach((tab) => {
    tab.addEventListener("click", () => setMode(tab.dataset.mode));
  });

  el.queryInput.addEventListener("input", () => {
    el.clearQueryBtn.classList.toggle("hidden", !el.queryInput.value.trim());
  });

  el.clearQueryBtn.addEventListener("click", () => {
    el.queryInput.value = "";
    el.clearQueryBtn.classList.add("hidden");
    el.queryInput.focus();
  });

  el.exampleChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      setMode("keyword");
      el.queryInput.value = chip.dataset.term || "";
      el.clearQueryBtn.classList.remove("hidden");
      executeSearch({ mode: "keyword", query: el.queryInput.value, dataset: el.datasetSelect.value, skip: 0 });
    });
  });

  el.clearHistoryBtn.addEventListener("click", () => {
    state.history = [];
    saveHistory();
    renderHistory();
  });

  el.form.addEventListener("submit", onSubmit);

  el.toggleFiltersBtn.addEventListener("click", () => {
    const isHidden = el.advancedFilters.classList.toggle("hidden");
    el.toggleFiltersBtn.setAttribute("aria-expanded", String(!isHidden));
  });

  [
    el.filterDepartamento,
    el.filterModalidad,
    el.filterFechaDesde,
    el.filterFechaHasta,
    el.filterValorMin,
    el.filterValorMax,
  ].forEach((input) => {
    input.addEventListener("input", updateFiltersBadge);
    input.addEventListener("change", updateFiltersBadge);
  });

  el.clearFiltersBtn.addEventListener("click", () => {
    clearServerFilters();
    updateFiltersBadge();
  });

  el.localFilter.addEventListener("input", applyLocalFiltersAndRender);
  el.statusFilter.addEventListener("change", applyLocalFiltersAndRender);
  el.sortSelect.addEventListener("change", () => {
    const sortVal = el.sortSelect.value;
    if (state.lastQuery && state.lastQuery.mode === "keyword") {
      executeSearch({ ...state.lastQuery, sort: sortVal, skip: 0 });
    } else {
      applyLocalFiltersAndRender();
    }
  });

  el.viewBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      state.view = btn.dataset.view;
      localStorage.setItem(STORAGE_KEYS.view, state.view);
      initViewButtons();
      renderResultsList();
    });
  });

  el.exportCsvBtn.addEventListener("click", exportCsv);
  el.exportJsonBtn.addEventListener("click", exportJson);
  el.contractSelectorCancel.addEventListener("click", () => {
    el.contractSelector.classList.add("hidden");
    if (state.lastQuery && state.lastQuery.mode === "url") {
      executeSearch({
        ...state.lastQuery,
        skip: 0,
      });
    }
  });

  el.prevPageBtn.addEventListener("click", () => changePage(-1));
  el.nextPageBtn.addEventListener("click", () => changePage(1));

  el.drawerClose.addEventListener("click", closeDrawer);
  el.drawerBackdrop.addEventListener("click", closeDrawer);
  el.modalClose.addEventListener("click", closeModal);
  el.modalBackdrop.addEventListener("click", closeModal);

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (!el.modal.classList.contains("hidden")) {
        closeModal();
      } else if (!el.drawer.classList.contains("hidden")) {
        closeDrawer();
      }
    }
  });
}

// --- Tema Claro / Oscuro ---
function initTheme() {
  const saved = localStorage.getItem(STORAGE_KEYS.theme);
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  const theme = saved || (prefersDark ? "dark" : "light");
  applyTheme(theme);
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem(STORAGE_KEYS.theme, theme);
  const isDark = theme === "dark";
  el.sunIcon.classList.toggle("hidden", !isDark);
  el.moonIcon.classList.toggle("hidden", isDark);
}

function toggleTheme() {
  const current = document.documentElement.getAttribute("data-theme") || "light";
  applyTheme(current === "dark" ? "light" : "dark");
}

function initViewButtons() {
  el.viewBtns.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === state.view);
  });
}

// --- Modos y Datasets ---
function setMode(mode) {
  state.mode = MODE_CONFIG[mode] ? mode : "keyword";
  const cfg = MODE_CONFIG[state.mode];

  el.modeTabs.forEach((tab) => {
    const active = tab.dataset.mode === state.mode;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });

  el.queryInput.placeholder = cfg.placeholder;
  el.modeHint.textContent = cfg.hint;
  el.datasetWrapper.classList.toggle("hidden", !cfg.showDataset);
  el.limitWrapper.classList.toggle("hidden", !cfg.showLimit);
  el.toggleFiltersBtn.classList.toggle("hidden", state.mode !== "keyword");
  if (state.mode !== "keyword") {
    el.advancedFilters.classList.add("hidden");
    el.toggleFiltersBtn.setAttribute("aria-expanded", "false");
  }
  el.quickExamples.classList.toggle("hidden", state.mode !== "keyword");
}

function getServerFilters() {
  const filters = {
    departamento: el.filterDepartamento.value.trim(),
    modalidad: el.filterModalidad.value.trim(),
    fecha_desde: el.filterFechaDesde.value.trim(),
    fecha_hasta: el.filterFechaHasta.value.trim(),
    valor_min: el.filterValorMin.value.trim(),
    valor_max: el.filterValorMax.value.trim(),
  };
  return Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== ""));
}

function clearServerFilters() {
  el.filterDepartamento.value = "";
  el.filterModalidad.value = "";
  el.filterFechaDesde.value = "";
  el.filterFechaHasta.value = "";
  el.filterValorMin.value = "";
  el.filterValorMax.value = "";
}

function updateFiltersBadge() {
  const count = Object.keys(getServerFilters()).length;
  el.filtersBadge.textContent = String(count);
  el.filtersBadge.classList.toggle("hidden", count === 0);
}

async function loadDatasets() {
  try {
    const res = await fetch("/meta/datasets");
    if (!res.ok) throw new Error("No se pudo cargar datasets");
    const data = await res.json();
    const options = data.datasets?.map((d) => d.name) || DEFAULT_DATASETS;
    renderDatasetOptions(options, data.default);
  } catch {
    renderDatasetOptions(DEFAULT_DATASETS, DEFAULT_DATASETS[0]);
  }
}

function renderDatasetOptions(options, defaultValue) {
  el.datasetSelect.innerHTML = "";
  options.forEach((name) => {
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name;
    el.datasetSelect.appendChild(opt);
  });
  if (defaultValue && options.includes(defaultValue)) {
    el.datasetSelect.value = defaultValue;
  }
}

// --- Ejecución de consultas ---
async function onSubmit(e) {
  e.preventDefault();
  const rawQuery = el.queryInput.value.trim();
  const serverFilters = state.mode === "keyword" ? getServerFilters() : {};

  if (!rawQuery && Object.keys(serverFilters).length === 0) {
    notify(
      state.mode === "keyword"
        ? "Ingresa una palabra clave o selecciona al menos un filtro avanzado."
        : "Ingresa una URL SECOP II o NIT.",
      "error"
    );
    return;
  }

  let effectiveMode = state.mode;
  if (effectiveMode === "keyword" && /noticeuid=/i.test(rawQuery)) {
    effectiveMode = "url";
    setMode("url");
    notify("Detectamos una URL SECOP II: cambiamos a modo URL / noticeUID.", "info");
  }

  await executeSearch({
    mode: effectiveMode,
    query: rawQuery,
    dataset: el.datasetSelect.value,
    skip: 0,
    filters: effectiveMode === "keyword" ? serverFilters : {},
  });
}

async function executeSearch({ mode, query, dataset, skip = 0, sort = null, filters = null, contract_id = null }) {
  const limit = Number(el.limitSelect.value) || 20;
  const activeSort = sort ?? el.sortSelect.value ?? "default";
  const activeFilters = filters ?? (mode === "keyword" ? getServerFilters() : {});

  if (mode === "provider") {
    const nit = query.replace(/\D/g, "");
    if (!nit) {
      notify("Ingresa un NIT válido (solo dígitos).", "error");
      return;
    }
    addToHistory({ mode, query: nit, dataset: "Proveedores (qmzu-gj57)" });
    await showProveedor(nit);
    return;
  }

  setLoading(true, "Consultando Datos Abiertos...");
  renderSkeletons();
  el.summaryStrip.classList.add("hidden");
  el.toolbarControls.classList.add("hidden");
  el.paginationBar.classList.add("hidden");

  try {
    if (mode === "url") {
      const res = await fetch("/lookup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: query, dataset, contract_id }),
      });
      if (!res.ok) throw new Error(await extractError(res));
      const data = await res.json();

      const record = data.record || {};

      // Si hay múltiples contratos para el mismo aviso, mostrar selector interactivo
      if (record._multiple_contracts && record._contract_ids && record._contract_ids.length > 1 && !contract_id) {
        el.contractSelectorList.innerHTML = "";
        el.contractSelectorTitle.textContent = `Selecciona un contrato (aviso ${record._notice_uid || "desconocido"})`;
        record._contract_ids.forEach((cid) => {
          const item = document.createElement("div");
          item.className = "contract-item";
          item.innerHTML = `
            <strong>Contrato ${cid}</strong>
            <span>Seleccionar este contrato</span>
          `;
          item.addEventListener("click", () => {
            el.contractSelector.classList.add("hidden");
            executeSearch({
              mode,
              query,
              dataset,
              skip: 0,
              contract_id: cid,
              filters: {},
            });
          });
          el.contractSelectorList.appendChild(item);
        });
        el.contractSelector.classList.remove("hidden");
        el.resultsContainer.innerHTML = "";
        el.summaryStrip.classList.add("hidden");
        el.toolbarControls.classList.add("hidden");
        el.paginationBar.classList.add("hidden");
        el.resultsTitle.textContent = "Varios contratos para el mismo aviso";
        el.resultsSubtitle.textContent = `Elige uno de los ${record._contract_ids.length} contratos disponibles`;
        state.records = [];
        state.filteredRecords = [];
        state.lastQuery = { mode, query, dataset, limit: 1, skip: 0, contract_id: null };
        setStatus("Listo", "ready");
        notify("Selecciona un contrato para continuar.", "info");
        return;
      }

      state.records = record ? [record] : [];
      state.skip = 0;
      state.limit = 1;
      state.hasMore = false;
      state.lastQuery = { mode, query, dataset, limit: 1, skip: 0, contract_id: contract_id || null };

      el.resultsTitle.textContent = "Detalle de consulta por URL / noticeUID";
      el.resultsSubtitle.textContent = dataset;
      addToHistory({ mode, query, dataset });
    } else {
      const params = new URLSearchParams({
        dataset,
        limit: String(limit),
        skip: String(skip),
        sort: activeSort,
      });
      if (query) params.set("term", query);
      Object.entries(activeFilters).forEach(([k, v]) => {
        if (v !== "" && v !== null && v !== undefined) params.set(k, String(v));
      });

      const res = await fetch(`/search?${params.toString()}`);
      if (!res.ok) throw new Error(await extractError(res));
      const data = await res.json();

      state.records = data.records || [];
      state.skip = data.skip ?? skip;
      state.limit = data.limit ?? limit;
      state.hasMore = Boolean(data.has_more);
      state.lastQuery = {
        mode,
        query,
        dataset,
        limit: state.limit,
        skip: state.skip,
        sort: data.sort || activeSort,
        filters: activeFilters,
      };

      const filterCount = Object.keys(activeFilters).length;
      el.resultsTitle.textContent = query
        ? `Resultados para "${query}"`
        : `Resultados filtrados (${filterCount} filtro${filterCount === 1 ? "" : "s"})`;
      el.resultsSubtitle.textContent = `${dataset} · ${state.records.length} registro(s) en esta página`;
      if (skip === 0 && sort === null && query) {
        addToHistory({ mode, query, dataset });
      }
    }

    resetLocalControls(state.lastQuery?.sort || "default");
    populateStatusFilter(state.records);
    applyLocalFiltersAndRender();
    updateSummaryKPIs();
    updatePagination();
    setStatus("Listo", "ready");
    notify("Consulta completada.", "success");
  } catch (err) {
    console.error(err);
    state.records = [];
    state.filteredRecords = [];
    state.lastQuery = null;
    el.summaryStrip.classList.add("hidden");
    el.toolbarControls.classList.add("hidden");
    el.paginationBar.classList.add("hidden");
    el.resultsTitle.textContent = "No se pudo completar la consulta";
    el.resultsSubtitle.textContent = err.message || "Error inesperado.";
    renderEmptyState("Error al consultar", err.message || "Intenta nuevamente o verifica tu consulta.");
    setStatus("Error", "error");
    notify(err.message || "Error al consultar.", "error");
  } finally {
    setLoading(false);
  }
}

async function changePage(direction) {
  if (!state.lastQuery || state.lastQuery.mode !== "keyword") return;
  const nextSkip = Math.max(0, state.skip + direction * state.limit);
  await executeSearch({
    ...state.lastQuery,
    skip: nextSkip,
  });
  document.getElementById("results-section").scrollIntoView({ behavior: "smooth", block: "start" });
}

// --- Filtros locales, ordenamiento y KPIs ---
function resetLocalControls(sortValue = "default") {
  el.localFilter.value = "";
  el.sortSelect.value = sortValue;
}

function populateStatusFilter(records) {
  const statuses = new Set();
  records.forEach((rec) => {
    const st = getRecordStatus(rec);
    if (st && st !== "No disponible") statuses.add(st);
  });
  el.statusFilter.innerHTML = '<option value="">Todos los estados</option>';
  Array.from(statuses)
    .sort((a, b) => a.localeCompare(b, "es"))
    .forEach((st) => {
      const opt = document.createElement("option");
      opt.value = st;
      opt.textContent = st;
      el.statusFilter.appendChild(opt);
    });
}

function applyLocalFiltersAndRender() {
  const text = el.localFilter.value.trim().toLowerCase();
  const statusVal = el.statusFilter.value;
  const sortVal = el.sortSelect.value;

  let list = state.records.filter((rec) => {
    if (statusVal && getRecordStatus(rec) !== statusVal) return false;
    if (!text) return true;
    return Object.values(rec).some((v) => String(v || "").toLowerCase().includes(text));
  });

  if (sortVal === "value_desc") {
    list = [...list].sort((a, b) => (parseAmount(b["Valor del contrato"]) ?? -1) - (parseAmount(a["Valor del contrato"]) ?? -1));
  } else if (sortVal === "value_asc") {
    list = [...list].sort((a, b) => {
      const va = parseAmount(a["Valor del contrato"]);
      const vb = parseAmount(b["Valor del contrato"]);
      if (va === null && vb === null) return 0;
      if (va === null) return 1;
      if (vb === null) return -1;
      return va - vb;
    });
  } else if (sortVal === "recent") {
    list = [...list].sort((a, b) => getRecordTimestamp(b) - getRecordTimestamp(a));
  }

  state.filteredRecords = list;

  const hasAny = state.records.length > 0;
  el.toolbarControls.classList.toggle("hidden", !hasAny);
  el.summaryStrip.classList.toggle("hidden", !hasAny);

  renderResultsList();
}

function updateSummaryKPIs() {
  const recs = state.records;
  if (!recs.length) {
    el.summaryStrip.classList.add("hidden");
    return;
  }

  let totalValue = 0;
  const entities = new Set();
  const suppliers = new Set();

  recs.forEach((r) => {
    const val = parseAmount(r["Valor del contrato"]);
    if (val !== null) totalValue += val;
    if (isAvailable(r["Entidad contratante"])) entities.add(r["Entidad contratante"]);
    if (isAvailable(r["Proveedor adjudicado"])) suppliers.add(r["Proveedor adjudicado"]);
  });

  el.kpiCount.textContent = state.hasMore ? `${recs.length}+` : String(recs.length);
  el.kpiDataset.textContent = state.lastQuery?.dataset || "—";
  el.kpiTotalValue.textContent = formatCompactCOP(totalValue);
  el.kpiTotalValue.title = formatCurrency(totalValue);
  el.kpiEntities.textContent = String(entities.size);
  el.kpiSuppliers.textContent = String(suppliers.size);
}

function updatePagination() {
  if (!state.lastQuery || state.lastQuery.mode !== "keyword" || !state.records.length) {
    el.paginationBar.classList.add("hidden");
    return;
  }
  el.paginationBar.classList.remove("hidden");
  const start = state.skip + 1;
  const end = state.skip + state.records.length;
  const page = Math.floor(state.skip / state.limit) + 1;

  el.paginationInfo.textContent = `Mostrando ${start}–${end}${state.hasMore ? " (hay más resultados disponibles)" : ""}`;
  el.pageIndicator.textContent = `Página ${page}`;
  el.prevPageBtn.disabled = state.skip <= 0;
  el.nextPageBtn.disabled = !state.hasMore;
}

// --- Renderizado de resultados (Tarjetas y Tabla) ---
function renderResultsList() {
  el.resultsContainer.innerHTML = "";
  const list = state.filteredRecords;

  if (!state.records.length) {
    renderEmptyState(
      "Sin resultados encontrados",
      "Prueba con otro término más amplio, revisa el dataset seleccionado o verifica el noticeUID."
    );
    return;
  }

  if (!list.length) {
    renderEmptyState(
      "Ningún registro coincide con el filtro local",
      "Limpia el filtro de texto o cambia el estado seleccionado para volver a ver los resultados."
    );
    return;
  }

  if (state.view === "table") {
    renderTableView(list);
  } else {
    renderCardsView(list);
  }
}

function renderCardsView(records) {
  const grid = document.createElement("div");
  grid.className = "cards-grid";

  records.forEach((rec) => {
    const card = document.createElement("article");
    card.className = "result-card";
    card.tabIndex = 0;

    // Top: Referencia + Badge de estado
    const top = document.createElement("div");
    top.className = "card-top";

    const ref = document.createElement("span");
    ref.className = "card-ref";
    ref.textContent = isAvailable(rec["Referencia"]) ? rec["Referencia"] : rec["ID del proceso"] || "Sin referencia";
    top.appendChild(ref);

    const status = getRecordStatus(rec);
    top.appendChild(createStatusBadge(status));
    card.appendChild(top);

    // Título (Objeto)
    const title = document.createElement("h3");
    title.className = "card-title";
    title.textContent = isAvailable(rec["Objeto / descripción"])
      ? rec["Objeto / descripción"]
      : "Sin descripción disponible";
    title.title = title.textContent;
    card.appendChild(title);

    // Entidad y Proveedor
    const entityBlock = document.createElement("div");
    entityBlock.className = "card-entity";

    const entLine = document.createElement("div");
    const entLabel = document.createElement("span");
    entLabel.textContent = "Entidad: ";
    const entName = document.createElement("strong");
    entName.textContent = rec["Entidad contratante"] || "No disponible";
    entLine.append(entLabel, entName);
    entityBlock.appendChild(entLine);

    const provLine = document.createElement("div");
    const provLabel = document.createElement("span");
    provLabel.textContent = "Proveedor: ";
    const provName = document.createElement("strong");
    provName.textContent = rec["Proveedor adjudicado"] || "No disponible";
    provLine.append(provLabel, provName);
    entityBlock.appendChild(provLine);

    card.appendChild(entityBlock);

    // Métricas destacadas
    const metrics = document.createElement("div");
    metrics.className = "card-metrics";

    const m1 = document.createElement("div");
    m1.className = "metric-item";
    const m1Label = document.createElement("span");
    m1Label.textContent = "Valor contractual";
    const m1Val = document.createElement("strong");
    m1Val.className = "amount tabular";
    m1Val.textContent = formatCurrency(rec["Valor del contrato"]);
    m1.append(m1Label, m1Val);

    const m2 = document.createElement("div");
    m2.className = "metric-item";
    const dateInfo = getPrimaryDate(rec);
    const m2Label = document.createElement("span");
    m2Label.textContent = dateInfo.label;
    const m2Val = document.createElement("strong");
    m2Val.textContent = formatDate(dateInfo.value);
    m2.append(m2Label, m2Val);

    metrics.append(m1, m2);
    card.appendChild(metrics);

    // Tags de modalidad / ubicación / competencia
    const tags = document.createElement("div");
    tags.className = "card-tags";
    if (isAvailable(rec["Modalidad de contratación"])) {
      tags.appendChild(createMetaTag(rec["Modalidad de contratación"]));
    }
    if (isAvailable(rec["Fase"])) {
      tags.appendChild(createMetaTag(`Fase: ${rec["Fase"]}`));
    } else if (isAvailable(rec["Tipo de contrato"])) {
      tags.appendChild(createMetaTag(rec["Tipo de contrato"]));
    }
    if (isAvailable(rec["Ubicación"])) {
      tags.appendChild(createMetaTag(rec["Ubicación"]));
    }
    if (isAvailable(rec["Proveedores únicos con oferta"])) {
      const nOferentes = Number(rec["Proveedores únicos con oferta"]);
      const label = nOferentes === 1 ? "1 oferente único" : `${rec["Proveedores únicos con oferta"]} oferentes`;
      tags.appendChild(createMetaTag(label));
    }
    if (tags.children.length) card.appendChild(tags);

    // Footer de acciones
    const footer = document.createElement("div");
    footer.className = "card-footer";

    const detailBtn = document.createElement("button");
    detailBtn.type = "button";
    detailBtn.className = "link-inline";
    detailBtn.textContent = "Ver ficha completa →";
    detailBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      openDrawer(rec);
    });
    footer.appendChild(detailBtn);

    const actions = document.createElement("div");
    actions.className = "card-actions";

    const nitProv = cleanDigits(rec["NIT proveedor"]);
    if (nitProv) {
      const provBtn = document.createElement("button");
      provBtn.type = "button";
      provBtn.className = "btn-secondary";
      provBtn.style.padding = "5px 10px";
      provBtn.style.fontSize = "12px";
      provBtn.textContent = "Ficha Proveedor";
      provBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        showProveedor(nitProv);
      });
      actions.appendChild(provBtn);
    }

    if (isAvailable(rec["URL proceso"])) {
      const ext = document.createElement("a");
      ext.href = rec["URL proceso"];
      ext.target = "_blank";
      ext.rel = "noopener noreferrer";
      ext.className = "link-inline";
      ext.textContent = "SECOP ↗";
      ext.addEventListener("click", (e) => e.stopPropagation());
      actions.appendChild(ext);
    }

    footer.appendChild(actions);
    card.appendChild(footer);

    card.addEventListener("click", () => openDrawer(rec));
    card.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openDrawer(rec);
      }
    });

    grid.appendChild(card);
  });

  el.resultsContainer.appendChild(grid);
}

function renderTableView(records) {
  const wrap = document.createElement("div");
  wrap.className = "table-wrap";

  const table = document.createElement("table");
  table.className = "data-table";

  const thead = document.createElement("thead");
  const headRow = document.createElement("tr");
  [
    { text: "Objeto / Referencia" },
    { text: "Entidad" },
    { text: "Proveedor" },
    { text: "Estado" },
    { text: "Fecha" },
    { text: "Valor", cls: "num" },
    { text: "Acciones" },
  ].forEach((col) => {
    const th = document.createElement("th");
    th.textContent = col.text;
    if (col.cls) th.className = col.cls;
    headRow.appendChild(th);
  });
  thead.appendChild(headRow);
  table.appendChild(thead);

  const tbody = document.createElement("tbody");
  records.forEach((rec) => {
    const tr = document.createElement("tr");
    tr.addEventListener("click", () => openDrawer(rec));

    // Objeto
    const tdObj = document.createElement("td");
    const objTitle = document.createElement("div");
    objTitle.className = "cell-title";
    objTitle.textContent = rec["Objeto / descripción"] || "No disponible";
    objTitle.title = objTitle.textContent;
    const objSub = document.createElement("span");
    objSub.className = "cell-sub mono";
    objSub.textContent = rec["Referencia"] || rec["ID del proceso"] || "—";
    tdObj.append(objTitle, objSub);

    // Entidad
    const tdEnt = document.createElement("td");
    tdEnt.textContent = rec["Entidad contratante"] || "No disponible";
    if (isAvailable(rec["Ubicación"])) {
      const sub = document.createElement("span");
      sub.className = "cell-sub";
      sub.textContent = rec["Ubicación"];
      tdEnt.appendChild(sub);
    }

    // Proveedor
    const tdProv = document.createElement("td");
    tdProv.textContent = rec["Proveedor adjudicado"] || "No disponible";
    const nitProv = cleanDigits(rec["NIT proveedor"]);
    if (nitProv) {
      const sub = document.createElement("span");
      sub.className = "cell-sub mono";
      sub.textContent = `NIT ${nitProv}`;
      tdProv.appendChild(sub);
    }

    // Estado
    const tdSt = document.createElement("td");
    tdSt.appendChild(createStatusBadge(getRecordStatus(rec)));

    // Fecha
    const tdDate = document.createElement("td");
    const dateInfo = getPrimaryDate(rec);
    tdDate.textContent = formatDate(dateInfo.value);
    const dateSub = document.createElement("span");
    dateSub.className = "cell-sub";
    dateSub.textContent = dateInfo.label;
    tdDate.appendChild(dateSub);

    // Valor
    const tdVal = document.createElement("td");
    tdVal.className = "num tabular";
    const strongVal = document.createElement("strong");
    strongVal.textContent = formatCurrency(rec["Valor del contrato"]);
    tdVal.appendChild(strongVal);

    // Acciones
    const tdAct = document.createElement("td");
    const actBtn = document.createElement("button");
    actBtn.type = "button";
    actBtn.className = "link-inline";
    actBtn.textContent = "Detalle";
    actBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      openDrawer(rec);
    });
    tdAct.appendChild(actBtn);

    tr.append(tdObj, tdEnt, tdProv, tdSt, tdDate, tdVal, tdAct);
    tbody.appendChild(tr);
  });

  table.appendChild(tbody);
  wrap.appendChild(table);
  el.resultsContainer.appendChild(wrap);
}

// --- Slide-over Detail Drawer ---
function openDrawer(rec) {
  el.drawerBadges.innerHTML = "";
  el.drawerBadges.appendChild(createStatusBadge(getRecordStatus(rec)));
  if (isAvailable(rec["Modalidad de contratación"])) {
    el.drawerBadges.appendChild(createMetaTag(rec["Modalidad de contratación"]));
  }

  el.drawerTitle.textContent = isAvailable(rec["Objeto / descripción"])
    ? rec["Objeto / descripción"]
    : "Detalle del registro";

  const idLabel = rec["ID del contrato"] && rec["ID del contrato"] !== "No disponible"
    ? `Contrato ${rec["ID del contrato"]}`
    : `Proceso ${rec["ID del proceso"] || "—"}`;
  el.drawerSubtitle.textContent = `${idLabel} · Notice UID: ${rec["Notice UID"] || "No disponible"}`;

  el.drawerBody.innerHTML = "";

  // 1. Partes involucradas
  const partesBlock = createDrawerSection("Partes involucradas");
  const partesGrid = document.createElement("div");
  partesGrid.className = "detail-grid";

  addDetailRow(partesGrid, "Entidad contratante", rec["Entidad contratante"]);
  addNitDetailRow(partesGrid, "NIT entidad", rec["NIT entidad"], false);
  ["Orden entidad", "Sector", "Rama", "Orden"].forEach((k) => {
    if (k in rec) addDetailRow(partesGrid, k, rec[k]);
  });
  addDetailRow(partesGrid, "Proveedor adjudicado", rec["Proveedor adjudicado"]);
  addNitDetailRow(partesGrid, "NIT proveedor", rec["NIT proveedor"], true);
  if ("Es PyME" in rec) addDetailRow(partesGrid, "Es PyME", rec["Es PyME"]);
  partesBlock.appendChild(partesGrid);
  el.drawerBody.appendChild(partesBlock);

  // 2. Información financiera
  const finKeys = [
    "Valor del contrato",
    "Presupuesto base",
    "Valor facturado",
    "Valor pagado",
    "Valor pendiente de pago",
    "Valor pago adelantado",
  ].filter((k) => k in rec);

  if (finKeys.length) {
    const finBlock = createDrawerSection("Información económica");
    const finGrid = document.createElement("div");
    finGrid.className = "detail-grid";
    finKeys.forEach((k) => addDetailRow(finGrid, k, formatCurrency(rec[k]), "tabular"));
    if ("Origen de recursos" in rec) {
      addDetailRow(finGrid, "Origen de recursos", rec["Origen de recursos"]);
    }
    finBlock.appendChild(finGrid);

    const total = parseAmount(rec["Valor del contrato"]);
    const pagado = parseAmount(rec["Valor pagado"]);
    if (total && total > 0 && pagado !== null) {
      const pct = Math.min(100, Math.max(0, Math.round((pagado / total) * 100)));
      const barWrap = document.createElement("div");
      barWrap.className = "exec-bar-wrap";
      const barHead = document.createElement("div");
      barHead.className = "exec-bar-head";
      const lbl = document.createElement("span");
      lbl.textContent = "Avance de pagos sobre valor del contrato";
      const pctEl = document.createElement("strong");
      pctEl.textContent = `${pct}%`;
      barHead.append(lbl, pctEl);

      const track = document.createElement("div");
      track.className = "exec-bar-track";
      const fill = document.createElement("div");
      fill.className = "exec-bar-fill";
      fill.style.width = `${pct}%`;
      track.appendChild(fill);

      barWrap.append(barHead, track);
      finBlock.appendChild(barWrap);
    }
    el.drawerBody.appendChild(finBlock);
  }

  // 3. Cronología y ubicación
  const timeBlock = createDrawerSection("Cronología, plazo y ubicación");
  const timeGrid = document.createElement("div");
  timeGrid.className = "detail-grid";
  [
    "Fase",
    "Ubicación",
    "Duración",
    "Días adicionados",
    "Prorrogable",
    "Tipo de contrato",
    "Fecha de publicación",
    "Fecha de adjudicación",
    "Fecha de firma",
    "Fecha de inicio",
    "Fecha de fin",
  ].forEach((k) => {
    if (k in rec) {
      const val = k.startsWith("Fecha") ? formatDate(rec[k], true) : rec[k];
      addDetailRow(timeGrid, k, val);
    }
  });
  timeBlock.appendChild(timeGrid);
  el.drawerBody.appendChild(timeBlock);

  // 4. Competencia, supervisión y modalidad
  const govKeys = [
    "Proveedores invitados",
    "Proveedores únicos con oferta",
    "Respuestas al procedimiento",
    "Justificación modalidad",
    "Categoría principal",
    "Supervisor",
    "Ordenador del gasto",
  ].filter((k) => k in rec);
  if (govKeys.length) {
    const govBlock = createDrawerSection("Competencia, supervisión y clasificación");
    const govGrid = document.createElement("div");
    govGrid.className = "detail-grid";
    govKeys.forEach((k) => addDetailRow(govGrid, k, rec[k]));
    govBlock.appendChild(govGrid);
    el.drawerBody.appendChild(govBlock);
  }

  // 4. Descripción e identificadores
  const metaBlock = createDrawerSection("Descripción completa e identificadores");
  const metaGrid = document.createElement("div");
  metaGrid.className = "detail-grid";
  [
    "Descripción del contrato",
    "Notice UID",
    "ID del proceso",
    "ID del contrato",
    "Referencia",
    "Adjudicado",
    "Consultado",
  ].forEach((k) => {
    if (k in rec) addDetailRow(metaGrid, k, rec[k]);
  });
  metaBlock.appendChild(metaGrid);
  el.drawerBody.appendChild(metaBlock);

  // Footer
  el.drawerFooter.innerHTML = "";
  const leftBtns = document.createElement("div");
  leftBtns.className = "card-actions";

  if (isAvailable(rec["Notice UID"])) {
    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "btn-secondary";
    copyBtn.textContent = "Copiar Notice UID";
    copyBtn.addEventListener("click", () => copyText(rec["Notice UID"], "Notice UID copiado."));
    leftBtns.appendChild(copyBtn);
  }

  const jsonBtn = document.createElement("button");
  jsonBtn.type = "button";
  jsonBtn.className = "btn-secondary";
  jsonBtn.textContent = "Descargar JSON";
  jsonBtn.addEventListener("click", () => downloadJsonFile(rec, `secop_registro_${rec["Notice UID"] || "detalle"}.json`));
  leftBtns.appendChild(jsonBtn);
  el.drawerFooter.appendChild(leftBtns);

  if (isAvailable(rec["URL proceso"])) {
    const secopLink = document.createElement("a");
    secopLink.href = rec["URL proceso"];
    secopLink.target = "_blank";
    secopLink.rel = "noopener noreferrer";
    secopLink.className = "btn-primary";
    secopLink.style.textDecoration = "none";
    secopLink.textContent = "Abrir en SECOP II ↗";
    el.drawerFooter.appendChild(secopLink);
  }

  el.drawer.classList.remove("hidden");
  el.drawerBackdrop.classList.remove("hidden");
}

function closeDrawer() {
  el.drawer.classList.add("hidden");
  el.drawerBackdrop.classList.add("hidden");
}

function createDrawerSection(title) {
  const sec = document.createElement("section");
  sec.className = "section-block";
  const h4 = document.createElement("h4");
  h4.textContent = title;
  sec.appendChild(h4);
  return sec;
}

function addDetailRow(grid, label, value, extraClass = "") {
  const l = document.createElement("div");
  l.className = "detail-label";
  l.textContent = label;
  const v = document.createElement("div");
  v.className = `detail-value ${extraClass}`.trim();
  v.textContent = isAvailable(value) ? String(value) : "No disponible";
  grid.append(l, v);
}

function addNitDetailRow(grid, label, value, allowSecopLookup) {
  const l = document.createElement("div");
  l.className = "detail-label";
  l.textContent = label;

  const v = document.createElement("div");
  v.className = "detail-value";

  const nit = cleanDigits(value);
  if (!nit) {
    v.textContent = "No disponible";
    grid.append(l, v);
    return;
  }

  const wrap = document.createElement("div");
  wrap.style.display = "flex";
  wrap.style.alignItems = "center";
  wrap.style.gap = "10px";
  wrap.style.flexWrap = "wrap";

  // RUES no soporta consultas directas por parámetros URL (?nit=...).
  // Llevamos al usuario a la página principal de RUES donde el buscador está visible,
  // y agregamos un botón de búsqueda en Google como alternativa directa.
  const ruesLink = document.createElement("a");
  ruesLink.href = "https://www.rues.org.co/";
  ruesLink.target = "_blank";
  ruesLink.rel = "noopener noreferrer";
  ruesLink.className = "link-inline mono";
  ruesLink.title = `Buscar NIT ${nit} en RUES (página principal: use el buscador de identificación)`;
  ruesLink.textContent = `${value} (RUES ↗)`;
  wrap.appendChild(ruesLink);

  // Botón de búsqueda directa en Google (funciona con parámetros de URL)
  const googleLink = document.createElement("a");
  googleLink.href = `https://www.google.com/search?q=site%3Awarees.org.co+${nit}+RUES`;
  googleLink.target = "_blank";
  googleLink.rel = "noopener noreferrer";
  googleLink.className = "btn-secondary";
  googleLink.style.padding = "4px 10px";
  googleLink.style.fontSize = "12px";
  googleLink.title = `Buscar NIT ${nit} en RUES mediante Google`;
  googleLink.textContent = "Buscar en Google ↗";
  wrap.appendChild(googleLink);

  if (allowSecopLookup) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn-secondary";
    btn.style.padding = "4px 10px";
    btn.style.fontSize = "12px";
    btn.textContent = "Ver ficha SECOP II";
    btn.addEventListener("click", () => showProveedor(nit));
    wrap.appendChild(btn);
  }

  v.appendChild(wrap);
  grid.append(l, v);
}

// --- Modal de Proveedor ---
async function showProveedor(nit) {
  setLoading(true, `Consultando proveedor ${nit}...`);
  try {
    const res = await fetch(`/proveedor/${nit}`);
    if (!res.ok) throw new Error(await extractError(res));
    const data = await res.json();
    const record = data.record || data;
    openModal(`Proveedor NIT ${data.nit || nit}`, record);
  } catch (err) {
    notify(err.message || "No se pudo consultar el proveedor.", "error");
  } finally {
    setLoading(false);
    setStatus("Listo", "ready");
  }
}

function openModal(title, obj) {
  el.modalTitle.textContent = title;
  el.modalBody.innerHTML = "";

  const grid = document.createElement("div");
  grid.className = "detail-grid";
  Object.entries(obj || {}).forEach(([k, v]) => {
    const displayVal = k.toLowerCase().includes("fecha") ? formatDate(v, true) : v;
    addDetailRow(grid, k, displayVal);
  });
  el.modalBody.appendChild(grid);

  el.modal.classList.remove("hidden");
  el.modalBackdrop.classList.remove("hidden");
}

function closeModal() {
  el.modal.classList.add("hidden");
  el.modalBackdrop.classList.add("hidden");
}

// --- Exportación ---
async function exportCsv() {
  if (!state.lastQuery) {
    notify("Realiza una consulta antes de exportar.", "error");
    return;
  }

  const { mode, query, dataset, limit, skip, contract_id } = state.lastQuery;
  setLoading(true, "Generando CSV...");

  try {
    let url;
    let opts = {};
    if (mode === "url") {
      url = "/export/csv";
      opts = {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: query, dataset, contract_id: contract_id || undefined }),
      };
    } else {
      const params = new URLSearchParams({
        dataset,
        limit: String(limit),
        skip: String(skip),
        sort: state.lastQuery.sort || "default",
      });
      if (query) params.set("term", query);
      Object.entries(state.lastQuery.filters || {}).forEach(([k, v]) => {
        if (v !== "" && v !== null && v !== undefined) params.set(k, String(v));
      });
      url = `/export/csv?${params.toString()}`;
    }

    const res = await fetch(url, opts);
    if (!res.ok) throw new Error(await extractError(res));

    const blob = await res.blob();
    const downloadUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = downloadUrl;
    const safeDataset = dataset.replace(/[^a-z0-9]/gi, "_");
    a.download = `secop_export_${safeDataset}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(downloadUrl);

    notify("Archivo CSV descargado.", "success");
  } catch (err) {
    console.error(err);
    notify(err.message || "Error al exportar CSV.", "error");
  } finally {
    setLoading(false);
    setStatus("Listo", "ready");
  }
}

function exportJson() {
  if (!state.filteredRecords.length) {
    notify("No hay registros en la vista actual para exportar.", "error");
    return;
  }
  const suffix = state.lastQuery?.mode === "url" ? "lookup" : "busqueda";
  downloadJsonFile(state.filteredRecords, `secop_${suffix}_${Date.now()}.json`);
  notify("JSON descargado.", "success");
}

function downloadJsonFile(data, filename) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// --- Historial en localStorage ---
function loadHistory() {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.history);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveHistory() {
  localStorage.setItem(STORAGE_KEYS.history, JSON.stringify(state.history));
}

function addToHistory(entry) {
  const deduped = state.history.filter(
    (item) => !(item.mode === entry.mode && item.query === entry.query && item.dataset === entry.dataset)
  );
  state.history = [entry, ...deduped].slice(0, 6);
  saveHistory();
  renderHistory();
}

function renderHistory() {
  el.historyChips.innerHTML = "";
  el.historyBar.classList.toggle("hidden", state.history.length === 0);

  state.history.forEach((item) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip";
    const labelPrefix = item.mode === "url" ? "URL" : item.mode === "provider" ? "NIT" : "Buscar";
    const shortQuery = item.query.length > 26 ? `${item.query.slice(0, 26)}…` : item.query;
    btn.textContent = `${labelPrefix}: ${shortQuery}`;
    btn.title = `${item.query} (${item.dataset})`;
    btn.addEventListener("click", () => {
      setMode(item.mode);
      el.queryInput.value = item.query;
      el.clearQueryBtn.classList.remove("hidden");
      if (item.dataset && Array.from(el.datasetSelect.options).some((o) => o.value === item.dataset)) {
        el.datasetSelect.value = item.dataset;
      }
      executeSearch({ mode: item.mode, query: item.query, dataset: el.datasetSelect.value, skip: 0 });
    });
    el.historyChips.appendChild(btn);
  });
}

// --- Utilidades de UI y formato ---
function renderSkeletons() {
  el.resultsContainer.innerHTML = "";
  const grid = document.createElement("div");
  grid.className = "skeleton-grid";
  for (let i = 0; i < 6; i++) {
    const card = document.createElement("div");
    card.className = "skeleton-card";
    grid.appendChild(card);
  }
  el.resultsContainer.appendChild(grid);
}

function renderEmptyState(title, message) {
  el.resultsContainer.innerHTML = "";
  const box = document.createElement("div");
  box.className = "empty-state";
  const h3 = document.createElement("h3");
  h3.textContent = title;
  const p = document.createElement("p");
  p.textContent = message;
  box.append(h3, p);
  el.resultsContainer.appendChild(box);
}

function createStatusBadge(status) {
  const badge = document.createElement("span");
  const s = String(status || "").toLowerCase();
  let cls = "badge-neutral";
  if (/terminado|celebrado|ejecutado|adjudicado|seleccionado|aprobado|activo/.test(s)) {
    cls = "badge-success";
  } else if (/tramite|trámite|proceso|publicado|presentaci|evaluaci|borrador/.test(s)) {
    cls = "badge-warn";
  } else if (/cancelado|desierto|revocado|rechazado|anulado/.test(s)) {
    cls = "badge-danger";
  }
  badge.className = `badge ${cls}`;
  badge.textContent = status || "Sin estado";
  return badge;
}

function createMetaTag(text) {
  const span = document.createElement("span");
  span.className = "meta-tag";
  span.textContent = text;
  span.title = text;
  return span;
}

function getRecordStatus(rec) {
  for (const key of ["Estado del contrato", "Estado del procedimiento", "Adjudicado"]) {
    if (isAvailable(rec[key])) return rec[key];
  }
  return "Sin estado";
}

function getPrimaryDate(rec) {
  const candidates = [
    ["Fecha de firma", "Firma"],
    ["Fecha de adjudicación", "Adjudicación"],
    ["Fecha de publicación", "Publicación"],
    ["Fecha de inicio", "Inicio"],
  ];
  for (const [key, label] of candidates) {
    if (isAvailable(rec[key])) return { label, value: rec[key] };
  }
  return { label: "Fecha", value: "No disponible" };
}

function getRecordTimestamp(rec) {
  const raw = getPrimaryDate(rec).value;
  if (!isAvailable(raw)) return 0;
  const ms = Date.parse(raw);
  return Number.isNaN(ms) ? 0 : ms;
}

function isAvailable(value) {
  if (value === null || value === undefined) return false;
  const str = String(value).trim();
  return str !== "" && str !== "No disponible";
}

function cleanDigits(value) {
  return String(value || "").replace(/\D/g, "");
}

function parseAmount(value) {
  if (!isAvailable(value)) return null;
  const cleaned = String(value).replace(/[^0-9.-]/g, "");
  if (!/\d/.test(cleaned)) return null;
  const num = Number(cleaned);
  return Number.isFinite(num) ? num : null;
}

function formatCurrency(value) {
  const num = parseAmount(value);
  if (num === null) return "No disponible";
  return new Intl.NumberFormat("es-CO", {
    style: "currency",
    currency: "COP",
    maximumFractionDigits: 0,
  }).format(num);
}

function formatCompactCOP(num) {
  if (!Number.isFinite(num) || num === 0) return "$0";
  if (num >= 1e9) return `$${(num / 1e9).toFixed(2)} MM`;
  if (num >= 1e6) return `$${(num / 1e6).toFixed(1)} M`;
  return formatCurrency(num);
}

function formatDate(value, withTime = false) {
  if (!isAvailable(value)) return "No disponible";
  const str = String(value).trim();
  const parsed = new Date(str);
  if (Number.isNaN(parsed.getTime())) return str;
  const opts = { year: "numeric", month: "short", day: "numeric" };
  if (withTime && /\d{2}:\d{2}/.test(str) && !/T00:00:00/.test(str)) {
    opts.hour = "2-digit";
    opts.minute = "2-digit";
  }
  return new Intl.DateTimeFormat("es-CO", opts).format(parsed);
}

function setStatus(text, tone = "ready") {
  el.statusText.textContent = text;
  el.statusPill.className = `status-pill ${tone}`;
}

function setLoading(loading, message = "Consultando...") {
  el.submitBtn.disabled = loading;
  el.queryInput.disabled = loading;
  el.datasetSelect.disabled = loading;
  el.limitSelect.disabled = loading;
  if (loading) {
    setStatus(message, "loading");
  }
}

let toastTimer = null;
function notify(msg, type = "info") {
  el.toast.textContent = msg;
  el.toast.className = `toast ${type}`;
  el.toast.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.toast.classList.add("hidden"), 4000);
}

async function copyText(text, successMsg) {
  try {
    await navigator.clipboard.writeText(text);
    notify(successMsg, "success");
  } catch {
    notify("No se pudo copiar al portapapeles.", "error");
  }
}

async function extractError(res) {
  try {
    const data = await res.json();
    return data.detail || res.statusText;
  } catch {
    return res.statusText;
  }
}
