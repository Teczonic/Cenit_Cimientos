// paneles.js — panel de pilares, tablero (WIP, en espera), herramientas del vault, motor conectado
// y el aviso de conflictos de sincronización (Obsidian ⇄ CENIT).
import { $, acciones, api, el, esc, estado, guardar } from './core.js';

const COLOR = { creacion: 'var(--creacion)', vitalidad: 'var(--vitalidad)', conexion: 'var(--conexion)', sabiduria: 'var(--sabiduria)' };
const PROC = [
  ['hoy', 'Hoy', 'opciones del día'], ['log', 'Log', 'escribir el diario'],
  ['sabado', 'Sábado', 'revisión semanal'], ['riesgo', 'Riesgo', 'antes de algo nuevo'],
  ['act', 'ACT', 'Juez · Estratega · Yo'], ['cierre', 'Cierre', 'destilar una sesión'],
];

export function verPanel(id) {
  document.querySelectorAll('main>.panel').forEach(p => p.classList.toggle('vis', p.id === id));
  document.querySelectorAll('#tabs button').forEach(b => b.classList.toggle('on', b.dataset.p === id));
}

function pintarPilares(t) {
  const c = $('#pilares'); c.innerHTML = '';
  t.pilares.forEach(p => {
    const d = el('div', 'pilar'); d.style.setProperty('--c', COLOR[p.id]);
    const n = p.activos.length;
    d.innerHTML = `<h4>${esc(p.nombre)} <span>${n ? n + ' activo' + (n > 1 ? 's' : '') : 'libre'}</span></h4><div class="chips"></div><p></p><button class="mini">Ayúdame con esto →</button>`;
    const ch = d.querySelector('.chips');
    p.activos.forEach(a => ch.appendChild(el('span', 'chip', a.nombre)));
    if (!n) ch.remove();
    d.querySelector('p').textContent = p.opcion;
    d.querySelector('.mini').onclick = () => { verPanel('centro'); acciones.enviar(`Ayúdame con esta opción del pilar ${p.nombre}: ${p.opcion}`); };
    c.appendChild(d);
  });
  c.appendChild(el('div', 'sec', 'Procedimientos'));
  const g = el('div', 'proc');
  PROC.forEach(([m, t1, t2]) => { const b = document.createElement('button'); b.innerHTML = `<b>${t1}</b><span>${t2}</span>`; b.onclick = () => { verPanel('centro'); acciones.verModo('vCenit'); acciones.enviar(m); }; g.appendChild(b); });
  c.appendChild(g);
  const tg = el('label', 'toggle'); tg.innerHTML = '<input type="checkbox"> Incluir notas de Xertify en las respuestas';
  const cb = tg.querySelector('input'); cb.checked = estado.xertify;
  cb.onchange = () => { estado.xertify = cb.checked; guardar('xertify', estado.xertify); };
  c.appendChild(tg);
}

function pintarTablero(t) {
  $('#wip').innerHTML = Array.from({ length: Math.max(t.limite, t.wip) }, (_, k) => `<i class="${k < t.wip ? 'on' : ''}"></i>`).join('');
  $('#wipTxt').textContent = `${t.wip} de ${t.limite} proyectos personales activos` + (t.wip > t.limite ? ' · por encima del límite: elige cuál pasa a espera' : '');
  $('#espera').innerHTML = t.en_espera.map(e => '<li>' + esc(e) + '</li>').join('') || '<li>ninguno</li>';
  $('#gen').textContent = new Date().toLocaleTimeString('es', { hour: '2-digit', minute: '2-digit' });
}

// Conflictos: el mismo dato cambió en Obsidian y en CENIT. Nunca se sobrescribe en silencio: Moshe elige.
async function pintarConflictos(n) {
  const caja = $('#sync');
  if (!n) { caja.hidden = true; return; }
  let lista = [];
  try { lista = await api('/sync/conflictos'); } catch (e) { return; }
  caja.hidden = !lista.length; caja.innerHTML = '';
  caja.appendChild(el('b', '', `⚠ ${lista.length} cambio(s) en conflicto entre Obsidian y CENIT`));
  lista.forEach(c => {
    const f = el('div', 'sync-fila');
    const resumen = r => r ? (r.texto || r.titulo || r.siguiente_accion || JSON.stringify(r)) + (r.hecho !== undefined ? (r.hecho ? ' ☑' : ' ☐') : '') : '(borrado)';
    const bMd = el('button', 'btn mini', 'Obsidian: ' + resumen(c.md)), bDb = el('button', 'btn mini', 'CENIT: ' + resumen(c.db));
    const resolver = async ganador => { try { await api(`/sync/conflictos/${c.id}`, { body: { ganador } }); cargarEstado(); acciones.cargarEstudio && acciones.cargarEstudio(); } catch (e) { f.append(el('span', 'sub', ' ⚠ ' + e.message)); } };
    bMd.onclick = () => resolver('md'); bDb.onclick = () => resolver('db');
    f.append(el('span', 'sub', `${c.entidad} · ${c.clave} — quedarse con:`), bMd, bDb);
    caja.appendChild(f);
  });
}

export async function cargarEstado() {
  try {
    const e = await api('/estado');
    $('#motor').textContent = e.motor; $('#dot').classList.toggle('on', e.listo);
    pintarPilares(e.tablero); pintarTablero(e.tablero); pintarConflictos(e.conflictos);
  } catch (err) { $('#motor').textContent = 'servidor apagado'; }
}

async function cargarHerramientas() {
  try {
    const lista = await api('/herramientas'), h = $('#herr'); h.innerHTML = '';
    lista.forEach(c => { const b = document.createElement('button'); b.append(el('b', '', c.titulo), el('span', '', c.descripcion)); b.onclick = () => correr(c.id, c.titulo, b); h.appendChild(b); });
  } catch (e) {}
}

async function correr(id, titulo, boton) {
  const s = $('#salida'); s.style.display = 'block'; s.textContent = `▶ ${titulo}…`; boton.disabled = true;
  try {
    const r = await api('/herramientas/ejecutar', { body: { id } });
    s.textContent = `▶ ${r.titulo} (${r.segundos.toFixed(1)} s)${r.fallo ? ' · ' + r.fallo : ''}\n\n${r.salida || '(sin salida)'}`;
    if (id === 'inicio') cargarEstado();
  } catch (e) { s.textContent = 'No se pudo ejecutar: ' + e.message; }
  boton.disabled = false;
}

export function iniciarPaneles() {
  acciones.cargarEstado = cargarEstado;
  acciones.verPanel = verPanel;
  document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => verPanel(b.dataset.p));
  cargarEstado(); cargarHerramientas();
  setInterval(cargarEstado, 60000);
}
