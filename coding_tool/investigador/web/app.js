/* Investigador local — interfaz.
   Sin dependencias ni paso de compilacion: el navegador lo carga tal cual.
   El servidor expone /api/estado, /api/extraer y /api/independencia.

   Principio que gobierna la pantalla: el sistema ORGANIZA la evidencia y
   nunca dicta el veredicto. Las senales se muestran; quien decide es la
   persona. Por eso ninguna fuente se descarta sola y los fallos se nombran. */
"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const STORAGE = "investigador-workspace-v1";
const THEME_KEY = "investigador-theme-v1";
const TOPE_FUENTES = 100;
const TOPE_URLS = 25;

const labels = { web: "Web", vault: "Vault", repo: "Repositorio" };
const icons = { web: "globe", vault: "book", repo: "code" };

/* Cuatro valores, no un booleano: el plan demuestra que un veredicto si/no
   falla 3 de los 5 casos de prueba. */
const verdicts = {
  pending: "Pendiente de revisión",
  discard: "Descartar",
  mixed: "Descartar cifra / conservar mecanismo",
  correction: "Válido con corrección",
  nuance: "Válido con matiz",
  valid: "Válido · control aceptado",
};

const cases = [
  { id: "A", title: "Dedo de 10–14 mm · “MIT Touch Lab”", failure: "Cita fantasma", expected: "Descartar la atribución. El plan propone contrastar con Parhi (2006) y Bi (2013).", query: "¿La cifra de 10–14 mm atribuida al MIT Touch Lab aparece realmente en la fuente original?" },
  { id: "B", title: "65% alcanza cuota frente a 22%", failure: "Marketing sin metodología", expected: "Descartar la cifra. Revisar el sustituto propuesto: Rodriguez y Boyer (2020).", query: "¿Qué metodología respalda la afirmación de que el CRM móvil aumenta el cumplimiento de cuota del 22% al 65%?" },
  { id: "C", title: "50–70% de implementaciones CRM fracasan", failure: "Definiciones incompatibles", expected: "Descartar el porcentaje agregado; revisar el mecanismo en Speier y Venkatesh (2002).", query: "¿Se puede verificar que entre el 50% y el 70% de los CRM fracasan usando una definición consistente de fracaso?" },
  { id: "D", title: "Sesión móvil de aproximadamente 72 s", failure: "Atribución cruzada", expected: "Válido con corrección de fuente: Böhmer (2011), según el plan. No Oulasvirta (2005).", query: "¿La duración de sesión móvil de 72 segundos corresponde a Böhmer (2011) o a Oulasvirta (2005)?" },
  { id: "E", title: "Leer en móvil es 2× más difícil", failure: "Fuente revisada por sus autores", expected: "Citar con matiz: consultar la actualización de NN/g de 2016 indicada en el plan.", query: "¿Sigue vigente la afirmación de NN/g de que leer contenido en móvil es dos veces más difícil?" },
];

/* El estado de cada etapa se declara aqui, no se adivina en pantalla. */
const stages = [
  { title: "Expandir la pregunta", detail: "Varias consultas desde una sola pregunta.", state: "pending" },
  { title: "Buscar", detail: "SearXNG autoalojado, con DuckDuckGo de respaldo si Docker está apagado.", state: "ready" },
  { title: "Descargar y extraer", detail: "Quita menú, anuncios y pie; conserva el artículo y su fecha.", state: "ready" },
  { title: "Deduplicar y detectar ecos", detail: "Dominio, similitud de texto y menciones entre fuentes. Sin modelo.", state: "ready" },
  { title: "Ordenar por relevancia", detail: "BM25 sobre todo, embeddings sobre los mejores, fusión por RRF.", state: "ready" },
  { title: "Veredicto", detail: "Lo dicta una persona. El sistema aporta evidencia.", state: "human" },
  { title: "Expediente", detail: "Salida extractiva con referencia y fecha de consulta.", state: "ready" },
];

const stageTag = {
  ready: { label: "Disponible", color: "green" },
  pending: { label: "Pendiente", color: "amber" },
  human: { label: "Revisión humana", color: "violet" },
};

/* ---------- utilidades ---------- */

function icon(name) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  element.classList.add("icon");
  element.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#i-${name}`);
  element.append(use);
  return element;
}

function node(tag, className = "", text = "") {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
}

const today = () => new Date().toISOString().slice(0, 10);
const pad = value => String(value).padStart(2, "0");

let toastTimer = null;
function toast(message) {
  const box = $("#toast");
  box.textContent = message;
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, 4200);
}

/* ---------- estado ---------- */

let dossiers = [];
let activeId = null;
let filter = "all";
let serviceState = null;
let storageAvailable = true;

function newDossier(query = "") {
  return {
    id: crypto.randomUUID(), query, date: today(), demo: false,
    sources: [], groups: null, elapsed: null,
    ranking: null, rankModes: null, rankNotice: "", rankElapsed: null,
    scopes: ["web", "vault", "repo"],
    review: { verdict: "pending", notes: "", replacement: "", savedAt: null },
  };
}

function demoDossier() {
  const original = "Texto de demostración: una guía de diseño recomienda estudiar el tamaño del objetivo táctil, la distancia entre controles y la postura de la mano. La precisión depende de la tarea y del contexto de uso. Conviene acudir al estudio original antes de adoptar una cifra universal.";
  const base = newDossier("¿Qué tamaño de objetivo táctil mejora la precisión en interfaces móviles?");
  base.demo = true;
  base.sources = [
    { id: "C1", title: "Tamaño del objetivo y precisión táctil", scope: "web", url: "https://estudio.example.org/objetivos-tactiles", date: "2024-03-10", accessed: today(), text: original },
    { id: "C2", title: "La misma recomendación en otra guía", scope: "web", url: "https://guia.example.net/precision-movil", date: "2025-02-17", accessed: today(), text: original },
    { id: "C3", title: "Un resumen que cita la guía original", scope: "web", url: "https://resumen.example.com/diseno", date: "2025-06-01", accessed: today(), text: "Texto de demostración: este artículo remite a estudio.example.org para justificar su recomendación. La mención es una señal de dependencia que debe revisar una persona; por sí sola no demuestra que todo el documento sea una copia." },
    { id: "C4", title: "Semillero móvil UX · notas de contraste", scope: "vault", url: "vault://03-Recursos/semillero-movil-ux.md", date: "", accessed: today(), text: "Texto de demostración inspirado en el caso A del plan: comprobar por separado el número, el autor y las condiciones del experimento. Registrar qué falta verificar y qué referencia podría sustituir una atribución incorrecta." },
    { id: "C5", title: "Criterios de aceptación · controles móviles", scope: "repo", url: "repo://producto/docs/criterios-moviles.md", date: "", accessed: today(), text: "Texto de demostración: validar el formulario en pantallas pequeñas con controles separados y etiquetas visibles. El repositorio describe requisitos del producto; no constituye evidencia experimental sobre el tamaño del dedo humano." },
    { id: "C6", title: "Accesibilidad y contexto de uso", scope: "web", url: "https://accesibilidad.example.edu/contexto", date: "2025-01-20", accessed: today(), text: "Texto de demostración: las necesidades de acceso varían según las capacidades motoras, el dispositivo y el entorno. Una recomendación debe especificar su población y permitir que cada persona complete la interacción sin depender exclusivamente de gestos precisos." },
  ];
  return base;
}

const active = () => dossiers.find(item => item.id === activeId) || dossiers[0];

function isDossier(item) {
  return item && typeof item === "object" && typeof item.id === "string"
    && Array.isArray(item.sources) && item.review && typeof item.review === "object";
}

function persist() {
  if (!storageAvailable) return;
  try {
    localStorage.setItem(STORAGE, JSON.stringify({ dossiers, activeId }));
  } catch {
    storageAvailable = false;
    toast("No se pudo guardar en el navegador. Exporta tu expediente para conservarlo.");
  }
}

function load() {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE) || "null");
    const list = (raw?.dossiers || []).filter(isDossier);
    if (list.length) {
      dossiers = list;
      activeId = list.some(item => item.id === raw.activeId) ? raw.activeId : list[0].id;
      return;
    }
  } catch { storageAvailable = false; }
  dossiers = [demoDossier()];
  activeId = dossiers[0].id;
}

/* Cualquier cambio en las fuentes invalida la agrupacion y la revision:
   un veredicto guardado sobre otra evidencia ya no es ese veredicto. */
function invalidateReview() {
  const current = active();
  current.groups = null;
  current.elapsed = null;
  if (current.review.savedAt) {
    current.review.savedAt = null;
    toast("Cambió la evidencia: la revisión vuelve a quedar pendiente.");
  }
}

/* ---------- render ---------- */

function currentSources() {
  const current = active();
  const list = current.sources.filter(source => current.scopes.includes(source.scope));
  if (!current.ranking) return list;
  // El ranking manda sobre el orden de llegada. Lo no clasificado va al final
  // en vez de desaparecer: ocultar una fuente sin decirlo seria peor que no
  // ordenarla.
  const puesto = new Map(current.ranking.map(fila => [fila.id, fila.rank]));
  return [...list].sort((a, b) =>
    (puesto.get(a.id) ?? Infinity) - (puesto.get(b.id) ?? Infinity));
}

function rankingFor(id) {
  const current = active();
  if (!current.ranking) return null;
  return current.ranking.find(fila => fila.id === id) || null;
}

function sourceLocation(source) {
  if (source.scope === "web") {
    try { return new URL(source.url).hostname; } catch { return source.url; }
  }
  return source.url.replace(/^[a-z]+:\/\//, "");
}

/* El servidor no envia el total: se deriva de los miembros. Mantener esta
   funcion como unica fuente del conteo evita que la cifra se calcule distinto
   en cada pantalla. */
function groupSize(group) {
  return 1 + (group.duplicates?.length || 0) + (group.derivatives?.length || 0);
}

/* Relacion de una fuente dentro de su grupo. Es una SENAL, nunca un descarte. */
function relationFor(id) {
  const groups = active().groups;
  if (!groups) return { label: "Sin comparar", color: "violet" };
  for (const group of groups) {
    if (group.representative === id) {
      return groupSize(group) > 1
        ? { label: "Origen del grupo", color: "green" }
        : { label: "Sin relación detectada", color: "green" };
    }
    if ((group.duplicates || []).includes(id)) return { label: "Copia probable", color: "amber" };
    if ((group.derivatives || []).includes(id)) return { label: "Eco / cita detectada", color: "amber" };
  }
  return { label: "Sin comparar", color: "violet" };
}

function renderHistory() {
  const list = $("#history-list");
  list.replaceChildren();
  $("#dossier-count").textContent = pad(dossiers.length);

  for (const item of dossiers) {
    const button = node("button", `history-item${item.id === activeId ? " on" : ""}`);
    const tag = item.demo ? "EJEMPLO DE EXPEDIENTE"
      : item.review.savedAt ? "REVISIÓN GUARDADA" : "EN CURSO";
    button.append(node("span", "history-tag", tag));
    button.append(node("strong", "", item.query || "Sin pregunta todavía"));
    const meta = node("div", "history-meta");
    meta.append(
      node("span", "", `${item.sources.length} documento${item.sources.length === 1 ? "" : "s"}`),
      node("span", "", `${item.date.slice(8)}/${item.date.slice(5, 7)}`),
    );
    button.append(meta);
    button.addEventListener("click", () => {
      activeId = item.id;
      filter = "all";
      persist();
      render();
    });
    list.append(button);
  }
}

function renderMetrics() {
  const current = active();
  const groups = current.groups;

  $("#metric-docs").textContent = pad(current.sources.length);
  const byScope = { web: 0, vault: 0, repo: 0 };
  for (const source of current.sources) byScope[source.scope] = (byScope[source.scope] || 0) + 1;
  $("#metric-docs-foot").textContent = current.sources.length
    ? `${byScope.web} web · ${byScope.vault} vault · ${byScope.repo} repos`
    : "Sin fuentes todavía";

  $("#metric-groups").textContent = groups ? pad(groups.length) : "—";
  const included = groups ? groups.reduce((sum, group) => sum + groupSize(group), 0) : 0;
  $("#metric-echoes").textContent = groups ? pad(included - groups.length) : "—";

  $("#metric-review").textContent = verdicts[current.review.verdict];
  $("#metric-review-foot").textContent = current.review.savedAt
    ? `Guardada el ${current.review.savedAt}`
    : "Tu decisión cierra el expediente";

  $("#evidence-count").textContent = String(currentSources().length);
  $("#dossier-id").textContent = `EXP-${current.id.slice(0, 6).toUpperCase()}`;
  $("#cutoff").textContent = `CORTE ${today()}`;
  $("#trace-date").textContent = today();
  $("#trace-certainty").textContent = current.review.savedAt
    ? `${verdicts[current.review.verdict]} · revisado`
    : "Pendiente de revisión";
  $("#demo-banner").hidden = !current.demo;
  $("#timing-label").textContent = current.elapsed == null
    ? "Sin medición todavía"
    : `Agrupación medida: ${current.elapsed} ms`;
}

function sourceCard(source) {
  const card = node("article", "source-card");
  const top = node("div", "source-card-top");
  const origin = node("div", "source-origin");
  origin.append(icon(icons[source.scope]));
  origin.append(node("span", "", `${labels[source.scope]} / ${sourceLocation(source)}`));
  const relation = relationFor(source.id);
  top.append(origin, node("span", `pill ${relation.color}`, relation.label));
  const fila = rankingFor(source.id);
  if (fila) {
    const denso = fila.dense_rank ? `denso #${fila.dense_rank}` : "solo lexico";
    top.append(node("span", "pill blue",
      `#${fila.rank} - BM25 #${fila.bm25_rank}, ${denso}`));
  }
  card.append(top);

  const title = node("div", "source-title");
  title.append(node("span", "mono", source.id), node("h3", "", source.title));
  card.append(title, node("p", "source-excerpt", source.text));
  // El pasaje ganador es la cita textual, no un resumen: una parafrasis puede
  // desviarse de la fuente y es justo lo que el caso D castiga.
  if (fila && fila.passage) {
    const pasaje = node("blockquote", "source-passage", fila.passage);
    pasaje.title = "Fragmento mas cercano a tu pregunta";
    card.append(pasaje);
  }

  const footer = node("div", "source-footer");
  footer.append(node("span", "mono",
    source.date ? `PUBLICADA ${source.date}` : `CONSULTADA ${source.accessed}`));
  const see = node("button", "text-btn", "Ver evidencia ");
  see.append(icon("arrow"));
  see.addEventListener("click", () => openDetail(source));
  footer.append(see);
  card.append(footer);
  return card;
}

function renderSources() {
  const container = $("#source-list");
  container.replaceChildren();
  const search = $("#source-search").value.trim().toLowerCase();
  const list = currentSources().filter(source => {
    if (filter !== "all" && source.scope !== filter) return false;
    if (!search) return true;
    return `${source.title} ${source.text} ${source.url}`.toLowerCase().includes(search);
  });

  if (!list.length) {
    const empty = node("div", "empty-state");
    empty.append(icon("file"), node("h3", "", "Todavía no hay evidencia"));
    empty.append(node("p", "", active().sources.length
      ? "Ninguna fuente coincide con el filtro o la búsqueda activa."
      : "Lee URLs para que se descarguen solas, o añade un fragmento a mano."));
    if (!active().sources.length) {
      const button = node("button", "btn primary", "Leer URLs");
      button.prepend(icon("link"));
      button.addEventListener("click", openUrlsDialog);
      empty.append(button);
    }
    container.append(empty);
    return;
  }
  for (const source of list) container.append(sourceCard(source));
}

function renderClusters() {
  const container = $("#cluster-list");
  container.replaceChildren();
  const current = active();

  if (!current.groups) {
    const empty = node("div", "empty-state");
    empty.append(icon("branch"), node("h3", "", "Sin comparar todavía"));
    empty.append(node("p", "", "Pulsa «Organizar fuentes» para ver qué documentos comparten origen, texto o se citan entre sí."));
    container.append(empty);
    return;
  }

  const byId = new Map(current.sources.map(source => [source.id, source]));
  current.groups.forEach((group, index) => {
    const card = node("section", "panel cluster-card");
    const head = node("div", "cluster-head");
    head.append(
      node("h3", "", `Grupo ${pad(index + 1)}`),
      node("span", `pill ${groupSize(group) > 1 ? "amber" : "green"}`,
        `${groupSize(group)} documento${groupSize(group) > 1 ? "s" : ""}`),
    );
    card.append(head);

    const ordered = [group.representative, ...(group.duplicates || []), ...(group.derivatives || [])];
    ordered.forEach((id, position) => {
      const source = byId.get(id);
      if (!source) return;
      const row = node("div", "cluster-node");
      row.append(node("span", "mono", source.id));
      const body = node("div");
      body.append(node("b", "", source.title));
      const role = position === 0 ? "Origen probable del grupo"
        : (group.duplicates || []).includes(id) ? "Texto casi idéntico"
        : "Menciona a otra fuente del grupo";
      body.append(node("small", "", `${role} · ${sourceLocation(source)}`));
      row.append(body);
      card.append(row);
    });

    if (group.reasons?.length) {
      const reasons = node("div", "cluster-reasons");
      for (const reason of group.reasons) reasons.append(node("span", "", reason));
      card.append(reasons);
    }
    container.append(card);
  });
}

function renderPipeline() {
  const container = $("#pipeline-list");
  container.replaceChildren();
  stages.forEach((stage, index) => {
    const row = node("div", "pipeline-step");
    const body = node("div");
    body.append(node("b", "", stage.title), node("p", "", stage.detail));
    const tag = stageTag[stage.state];
    row.append(node("span", "step-num", pad(index + 1)), body,
      node("span", `pill ${tag.color}`, tag.label));
    container.append(row);
  });
}

function renderCases() {
  const container = $("#cases-list");
  container.replaceChildren();
  for (const item of cases) {
    const card = node("article", "panel case-card");
    card.append(node("span", "case-letter", item.id));
    const body = node("div");
    body.append(node("h3", "", item.title), node("p", "", item.expected),
      node("small", "", `Modo de fallo: ${item.failure}`));
    const button = node("button", "btn small", "Investigar este caso");
    button.addEventListener("click", () => {
      const dossier = newDossier(item.query);
      dossiers.unshift(dossier);
      activeId = dossier.id;
      filter = "all";
      persist();
      showMain("workspace");
      render();
      toast(`Caso ${item.id} cargado. Añade fuentes para contrastarlo.`);
    });
    card.append(body, button);
    container.append(card);
  }
}

function render() {
  const current = active();
  $("#query").value = current.query;
  $$(".scopes input").forEach(input => { input.checked = current.scopes.includes(input.value); });
  $("#verdict").value = current.review.verdict;
  $("#review-notes").value = current.review.notes;
  $("#replacement").value = current.review.replacement;
  $("#review-feedback").textContent = current.review.savedAt
    ? `Revisión guardada el ${current.review.savedAt}.` : "";
  renderHistory();
  renderMetrics();
  renderSources();
  renderClusters();
  renderPipeline();
}

/* ---------- detalle ---------- */

function openDetail(source) {
  const panel = $("#source-detail");
  panel.replaceChildren();

  const heading = node("div", "dialog-heading");
  const titles = node("div");
  titles.append(node("div", "eyebrow small", `FUENTE ${source.id}`), node("h2", "", source.title));
  const close = node("button", "icon-btn");
  close.type = "button";
  close.setAttribute("aria-label", "Cerrar");
  close.append(icon("close"));
  close.addEventListener("click", () => $("#detail-dialog").close());
  heading.append(titles, close);

  const meta = node("div", "detail-meta");
  const link = node("a", "", source.url);
  if (source.scope === "web") {
    link.href = source.url;
    link.target = "_blank";
    link.rel = "noreferrer noopener";
  }
  meta.append(link);
  meta.append(node("div", "mono",
    `CONSULTADA ${source.accessed}${source.date ? ` · PUBLICADA ${source.date}` : ""}`));

  const actions = node("div", "dialog-actions");
  const remove = node("button", "btn danger-btn", "Retirar del expediente");
  remove.type = "button";
  remove.addEventListener("click", () => {
    const current = active();
    current.sources = current.sources.filter(item => item.id !== source.id);
    invalidateReview();
    persist();
    render();
    $("#detail-dialog").close();
    toast("Fuente retirada. Vuelve a organizar para actualizar los grupos.");
  });
  const copy = node("button", "btn", "Copiar referencia");
  copy.type = "button";
  copy.addEventListener("click", async () => {
    const citation = `[${source.id}] ${source.title}\n${source.url}\nConsulta: ${source.accessed}\n\n${source.text}`;
    try { await navigator.clipboard.writeText(citation); toast("Referencia copiada."); }
    catch { toast("El navegador no permitió copiar. Puedes exportar el expediente."); }
  });
  const done = node("button", "btn primary", "Cerrar");
  done.type = "button";
  done.addEventListener("click", () => $("#detail-dialog").close());
  actions.append(remove, copy, done);

  panel.append(heading, meta, node("div", "detail-text", source.text), actions);
  $("#detail-dialog").showModal();
}

/* ---------- acciones ---------- */

async function organize(event) {
  event.preventDefault();
  const current = active();
  current.query = $("#query").value.trim();
  const sources = currentSources();
  if (sources.length < 2) { toast("Hacen falta al menos dos fuentes para compararlas."); return; }

  const button = $("#organize-btn");
  button.disabled = true;
  try {
    const payload = sources.map(source => ({
      id: source.id, url: source.url, title: source.title,
      text: source.text, scope: source.scope, date: source.date || null,
    }));
    const response = await fetch("/api/independencia", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sources: payload }),
      signal: AbortSignal.timeout(30000),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "No se pudo agrupar.");
    current.groups = data.groups || [];
    current.elapsed = data.elapsed_ms ?? null;
    persist();
    render();
    showTab("independence");
    const echoes = current.groups.reduce((sum, group) => sum + groupSize(group), 0) - current.groups.length;
    toast(echoes
      ? `${sources.length} documentos → ${current.groups.length} fuentes. ${echoes} son copias o ecos.`
      : `${sources.length} documentos, ${current.groups.length} fuentes independientes.`);
  } catch (error) {
    toast(error.name === "TimeoutError" ? "La agrupación tardó demasiado." : error.message);
  } finally {
    button.disabled = false;
  }
}

/* Ordenar NO descarta nada: reordena y marca. Con 0,76 de exactitud en tareas
   de juicio, cualquier filtro automatico tiraria justo la fuente rara que
   contradice al consenso, que es lo que esta herramienta busca. */
async function runRank() {
  const current = active();
  const query = $("#query").value.trim();
  if (!query) { toast("Escribe la pregunta contra la que quieres ordenar."); return; }
  const sources = currentSources();
  if (sources.length < 2) { toast("Hacen falta al menos dos fuentes para ordenar."); return; }
  current.query = query;

  const button = $("#rank-btn");
  button.disabled = true;
  const label = button.textContent;
  button.textContent = "Ordenando…";
  try {
    const response = await fetch("/api/ordenar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        sources: sources.map(source => ({ id: source.id, text: source.text })),
      }),
      signal: AbortSignal.timeout(180000),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "No se pudo ordenar.");

    current.ranking = data.ranking || [];
    current.rankModes = data.modes || [];
    current.rankNotice = data.notice || "";
    current.rankElapsed = data.elapsed_ms;
    persist();
    renderSources();
    renderPipeline();

    const segundos = (data.elapsed_ms / 1000).toFixed(1);
    /* La degradacion se dice en voz alta. Un orden solo lexico es valido, pero
       el usuario tiene que saber que la etapa densa no corrio. */
    toast(current.rankNotice
      ? `Orden solo lexico en ${segundos} s. Ollama no respondio.`
      : `${current.ranking.length} fuentes ordenadas en ${segundos} s (${current.rankModes.join(" + ")}).`);
  } catch (error) {
    toast(error.name === "TimeoutError"
      ? "El orden tardo demasiado. Prueba con menos fuentes."
      : error.message);
  } finally {
    button.disabled = false;
    button.textContent = label;
  }
}

let searchResults = [];

/* Buscar devuelve CANDIDATOS. No se añaden solos al expediente: la persona
   elige cuales merecen leerse. Un buscador que decide por ti es justo lo que
   esta herramienta existe para evitar. */
async function runSearch() {
  const current = active();
  const query = $("#query").value.trim();
  if (!query) { toast("Escribe primero qué quieres investigar."); return; }
  if (current.demo) { toast("Crea una investigación nueva para buscar de verdad."); return; }
  current.query = query;

  const button = $("#search-btn");
  const label = button.textContent;
  button.disabled = true;
  button.textContent = "Buscando…";
  try {
    const response = await fetch("/api/buscar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, max: 10 }),
      signal: AbortSignal.timeout(45000),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "No se pudo buscar.");

    const known = new Set(current.sources.map(source => source.url));
    searchResults = (data.results || []).map(item => ({ ...item, known: known.has(item.url) }));
    if (!searchResults.length) { toast("Sin resultados. Prueba con otras palabras."); return; }

    const domains = new Set(searchResults.map(item => item.domain).filter(Boolean)).size;
    /* El motor se nombra: no es lo mismo un agregador que un solo buscador,
       y esa diferencia pertenece a la trazabilidad. */
    $("#search-summary").textContent =
      `${searchResults.length} candidatos de ${domains} dominios · motor: ${data.engine} · ${(data.elapsed_ms / 1000).toFixed(1)} s`;
    renderSearchResults();
    $("#search-dialog").showModal();
  } catch (error) {
    toast(error.name === "TimeoutError" ? "La búsqueda tardó demasiado." : error.message);
  } finally {
    button.disabled = false;
    button.textContent = label;
  }
}

function renderSearchResults() {
  const container = $("#search-results");
  container.replaceChildren();
  searchResults.forEach((item, index) => {
    const card = node("article", "source-card");
    const top = node("div", "source-card-top");
    const origin = node("div", "source-origin");
    origin.append(icon("globe"), node("span", "", `${item.position}. ${item.domain || item.url}`));
    top.append(origin, node("span", `pill ${item.known ? "amber" : "blue"}`,
      item.known ? "Ya está en el expediente" : "Candidato"));
    card.append(top);

    const title = node("label", "source-title");
    const box = node("input");
    box.type = "checkbox";
    box.checked = !item.known;
    box.disabled = item.known;
    box.style.width = "13px";
    box.addEventListener("change", () => { searchResults[index].picked = box.checked; });
    searchResults[index].picked = box.checked;
    title.append(box, node("h3", "", item.title));
    card.append(title);
    if (item.snippet) card.append(node("p", "source-excerpt", item.snippet));
    card.append(node("div", "source-footer")).append(node("span", "mono", item.url));
    container.append(card);
  });
}

async function addSelectedResults() {
  const picked = searchResults.filter(item => item.picked && !item.known).map(item => item.url);
  if (!picked.length) { toast("Marca al menos un resultado."); return; }
  $("#search-dialog").close();
  await fetchUrlList(picked, $("#search-add"));
}

function openUrlsDialog() {
  if (active().demo) { toast("Crea una investigación nueva para leer URLs reales."); return; }
  $("#urls-form").reset();
  $("#urls-dialog").showModal();
}

async function fetchUrls(event) {
  event.preventDefault();
  const entries = String(new FormData(event.currentTarget).get("urls") || "")
    .split(String.fromCharCode(10)).map(line => line.trim()).filter(Boolean);
  const urls = [...new Set(entries)];
  if (!urls.length) { toast("Pega al menos una URL."); return; }
  $("#urls-dialog").close();
  await fetchUrlList(urls, $("#fetch-submit"));
}

/* Descarga y limpia un lote. La usan el lector de URLs y la busqueda, para que
   una sola ruta decida como entra una fuente al expediente. */
async function fetchUrlList(urls, button) {
  if (urls.length > TOPE_URLS) { toast(`Son hasta ${TOPE_URLS} URLs por tanda.`); return; }
  const current = active();
  const known = new Set(current.sources.map(source => source.url));
  const pending = urls.filter(url => !known.has(url));
  if (!pending.length) { toast("Todas esas referencias ya están en el expediente."); return; }
  if (current.sources.length + pending.length > TOPE_FUENTES) {
    toast(`Este expediente admite hasta ${TOPE_FUENTES} fuentes.`); return;
  }

  const label = button?.textContent;
  if (button) { button.disabled = true; button.textContent = `Leyendo ${pending.length}…`; }
  toast(`Descargando ${pending.length} página${pending.length === 1 ? "" : "s"}…`);
  try {
    const response = await fetch("/api/extraer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ urls: pending }),
      signal: AbortSignal.timeout(120000),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "No se pudo leer el lote.");

    let sequence = Math.max(0, ...current.sources.map(source => Number(source.id.slice(1)) || 0));
    for (const source of data.sources || []) {
      current.sources.push({
        id: `C${++sequence}`, title: source.title || source.url, url: source.url,
        text: source.text, scope: "web", date: source.date || "", accessed: today(),
      });
    }
    if (data.sources?.length) {
      invalidateReview();
      if (!current.scopes.includes("web")) current.scopes.push("web");
      persist();
      render();
    }

    /* Los fallos se nombran: saber que pagina no se pudo leer es parte de la
       trazabilidad, no un detalle que convenga esconder. */
    const failures = data.failures || [];
    if (!data.sources?.length) toast(`Ninguna se pudo leer. ${failures[0]?.reason || ""}`.trim());
    else if (failures.length) toast(`${data.sources.length} leídas, ${failures.length} fallidas: ${failures[0].reason}`);
    else toast(`${data.sources.length} leídas en ${(data.elapsed_ms / 1000).toFixed(1)} s. Organízalas para comparar su independencia.`);
  } catch (error) {
    toast(error.name === "TimeoutError" ? "Las páginas tardaron demasiado." : error.message);
  } finally {
    if (button) { button.disabled = false; button.textContent = label; }
  }
}

function addSource(event) {
  event.preventDefault();
  const current = active();
  const fields = new FormData(event.currentTarget);
  const scope = fields.get("scope");
  const title = String(fields.get("title")).trim();
  const url = String(fields.get("url")).trim();
  const text = String(fields.get("text")).trim();

  if (!title || !url || !text) { toast("Completa título, referencia y fragmento."); return; }
  if (scope === "web") {
    try { if (!["http:", "https:"].includes(new URL(url).protocol)) throw new Error(); }
    catch { toast("Para una fuente web, escribe una URL http o https válida."); return; }
  }
  if (current.sources.some(source => source.url === url)) { toast("Esa referencia ya existe en el expediente."); return; }
  if (current.sources.length >= TOPE_FUENTES) { toast(`Este expediente admite hasta ${TOPE_FUENTES} fuentes.`); return; }
  if (current.demo) { toast("Crea una investigación nueva para añadir fuentes reales."); return; }

  const sequence = Math.max(0, ...current.sources.map(source => Number(source.id.slice(1)) || 0)) + 1;
  current.sources.push({
    id: `C${sequence}`, title, url, text, scope,
    date: fields.get("date") || "", accessed: today(),
  });
  invalidateReview();
  if (!current.scopes.includes(scope)) current.scopes.push(scope);
  persist();
  render();
  $("#source-dialog").close();
  toast("Fuente añadida. Organízala para comparar su independencia.");
}

function saveReview() {
  const current = active();
  const verdict = $("#verdict").value;
  const notes = $("#review-notes").value.trim();
  if (verdict !== "pending" && !notes) {
    toast("Un veredicto sin razón no es evidencia: explica qué lo sostiene.");
    return;
  }
  current.review = {
    verdict, notes, replacement: $("#replacement").value.trim(), savedAt: today(),
  };
  persist();
  render();
  toast("Revisión guardada en este navegador.");
}

/* ---------- exportar ---------- */

function dossierMarkdown() {
  const current = active();
  const groups = current.groups;
  const lines = [
    "---",
    "tipo: investigacion",
    `estado: ${current.review.savedAt ? "cerrado" : "abierto"}`,
    `certeza: ${current.review.savedAt ? "hecho" : "hipotesis"}`,
    `fecha_corte: ${today()}`,
    `actualizado: ${today()}`,
    "---",
    "",
    `# ${current.query || "Investigación sin pregunta"}`,
    "",
    `**Veredicto:** ${verdicts[current.review.verdict]}`,
    `**Fecha de corte:** ${today()} · **Salida:** extractiva, con referencia`,
    "",
  ];

  if (current.review.notes) lines.push("## Razón y evidencia", "", current.review.notes, "");
  if (current.review.replacement) lines.push("## Reemplazo o corrección", "", current.review.replacement, "");

  if (groups?.length) {
    const total = groups.reduce((sum, group) => sum + groupSize(group), 0);
    lines.push("## Independencia de las fuentes", "",
      `${total} documentos → **${groups.length} fuentes**.`, "",
      "| Grupo | Origen | Copias | Ecos | Motivos |", "|---|---|---|---|---|");
    groups.forEach((group, index) => {
      lines.push(`| ${pad(index + 1)} | ${group.representative} | ${(group.duplicates || []).join(", ") || "—"} | ${(group.derivatives || []).join(", ") || "—"} | ${(group.reasons || []).join("; ") || "—"} |`);
    });
    lines.push("");
  }

  lines.push("## Fuentes", "");
  for (const source of current.sources) {
    const relation = relationFor(source.id);
    lines.push(`### [${source.id}] ${source.title}`, "",
      `- **Referencia:** ${source.url}`,
      `- **Tipo:** ${labels[source.scope]} · **Relación:** ${relation.label}`,
      `- **Consultada:** ${source.accessed}${source.date ? ` · **Publicada:** ${source.date}` : ""}`,
      "", `> ${source.text.replace(/\n+/g, "\n> ")}`, "");
  }

  lines.push("---", "",
    "Generado por el investigador local. Cada fragmento conserva su referencia y su fecha de consulta.",
    "Para regenerar esta foto, vuelve a leer las URLs listadas arriba.");
  return lines.join("\n");
}

function downloadDossier() {
  const current = active();
  const blob = new Blob([dossierMarkdown()], { type: "text/markdown;charset=utf-8" });
  const link = node("a");
  const href = URL.createObjectURL(blob);
  link.href = href;
  link.download = `investigacion-${today()}-${current.id.slice(0, 6)}.md`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
  toast("Expediente descargado en Markdown.");
}

/* ---------- servicios ---------- */

async function checkServices() {
  const dot = $("#searx-status");
  dot.className = "dot";
  try {
    const response = await fetch("/api/estado", { signal: AbortSignal.timeout(12000) });
    serviceState = await response.json();
  } catch {
    serviceState = {
      server: true,
      ollama: { ok: false, detail: "Sin respuesta" },
      searxng: { ok: false, detail: "Sin respuesta" },
    };
  }
  dot.className = `dot ${serviceState.searxng?.ok ? "green" : "amber"}`;
  dot.title = serviceState.searxng?.ok ? "SearXNG responde" : "SearXNG no responde";
  renderServices();
}

function renderServices() {
  const container = $("#service-details");
  container.replaceChildren();
  if (!serviceState) { container.append(node("p", "muted", "Comprobando…")); return; }
  const rows = [
    ["Servidor local", { ok: true, detail: "Sirviendo esta interfaz" }],
    ["SearXNG", serviceState.searxng],
    ["Ollama", serviceState.ollama],
  ];
  for (const [name, state] of rows) {
    const row = node("div", "service-line");
    row.append(node("i", `dot ${state?.ok ? "green" : "red"}`));
    const body = node("div");
    body.append(node("b", "", name));
    body.append(node("code", "", state?.detail || (state?.ok ? "Disponible" : "No disponible")));
    row.append(body, node("span", `pill ${state?.ok ? "green" : "amber"}`,
      state?.ok ? "Conectado" : "Sin conexión"));
    container.append(row);
  }
}

/* ---------- navegacion ---------- */

function showTab(name) {
  for (const button of $$("[data-tab]")) {
    const on = button.dataset.tab === name;
    button.classList.toggle("on", on);
    button.setAttribute("aria-selected", String(on));
  }
  $("#view-evidence").hidden = name !== "evidence";
  $("#view-independence").hidden = name !== "independence";
  $("#view-pipeline").hidden = name !== "pipeline";
}

function showMain(name) {
  for (const button of $$("[data-main]")) button.classList.toggle("on", button.dataset.main === name);
  $("#workspace").hidden = name !== "workspace";
  $("#cases-view").hidden = name !== "cases";
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("#theme-toggle").setAttribute("aria-label",
    theme === "dark" ? "Cambiar a tema claro" : "Cambiar a tema oscuro");
  try { localStorage.setItem(THEME_KEY, theme); } catch { /* sin almacenamiento el tema no persiste */ }
}

/* ---------- arranque ---------- */

function start() {
  load();
  let theme = "dark";
  try { theme = localStorage.getItem(THEME_KEY) || "dark"; } catch { theme = "dark"; }
  applyTheme(theme);

  $("#query-form").addEventListener("submit", organize);
  $("#query").addEventListener("input", () => {
    active().query = $("#query").value;
    renderHistory();
    persist();
  });

  $("#new-research").addEventListener("click", () => {
    const dossier = newDossier();
    dossiers.unshift(dossier);
    activeId = dossier.id;
    filter = "all";
    persist();
    render();
    showTab("evidence");
    $("#query").focus();
    toast("Nuevo expediente creado para tus fuentes reales.");
  });

  $("#add-source").addEventListener("click", () => {
    if (active().demo) { toast("Crea una investigación nueva para añadir fuentes reales."); return; }
    $("#source-form").reset();
    $("#source-dialog").showModal();
  });
  $("#source-form").addEventListener("submit", addSource);
  $("#fetch-urls").addEventListener("click", openUrlsDialog);
  $("#urls-form").addEventListener("submit", fetchUrls);
  $("#search-btn").addEventListener("click", runSearch);
  $("#rank-btn").addEventListener("click", runRank);
  $("#search-add").addEventListener("click", addSelectedResults);
  $("#save-review").addEventListener("click", saveReview);
  $("#export-top").addEventListener("click", downloadDossier);
  $("#download-md").addEventListener("click", downloadDossier);

  $$(".scopes input").forEach(input => input.addEventListener("change", () => {
    active().scopes = $$(".scopes input:checked").map(box => box.value);
    invalidateReview();
    persist();
    render();
  }));
  $$("[data-filter]").forEach(button => button.addEventListener("click", () => {
    filter = button.dataset.filter;
    for (const other of $$("[data-filter]")) {
      other.classList.toggle("on", other === button);
      other.setAttribute("aria-pressed", String(other === button));
    }
    renderSources();
  }));
  $("#source-search").addEventListener("input", renderSources);

  $$("[data-tab]").forEach(button => button.addEventListener("click", () => showTab(button.dataset.tab)));
  $(".content-tabs").addEventListener("keydown", event => {
    if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(event.key)) return;
    const tabs = $$("[data-tab]");
    const index = tabs.indexOf(document.activeElement);
    if (index < 0) return;
    event.preventDefault();
    const next = event.key === "Home" ? 0
      : event.key === "End" ? tabs.length - 1
      : (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    showTab(tabs[next].dataset.tab);
    tabs[next].focus();
  });
  $$("[data-main]").forEach(button => button.addEventListener("click", () => showMain(button.dataset.main)));

  $$("[data-close]").forEach(button => button.addEventListener("click", () => $(`#${button.dataset.close}`).close()));
  $$("dialog").forEach(dialog => dialog.addEventListener("click", event => {
    if (event.target !== dialog) return;
    const bounds = dialog.getBoundingClientRect();
    if (event.clientX < bounds.left || event.clientX > bounds.right
      || event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
  }));

  ["#settings-open", "#connections-open"].forEach(selector => $(selector).addEventListener("click", () => {
    $("#settings-dialog").showModal();
    if (!serviceState) checkServices();
  }));
  $("#refresh-services").addEventListener("click", checkServices);
  $("#theme-toggle").addEventListener("click", () => {
    applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  });

  renderCases();
  showTab("evidence");
  showMain("workspace");
  render();
  checkServices();
}

start();
