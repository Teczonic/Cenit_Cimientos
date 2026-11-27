// agenda.js — el día: bloques del ritmo (AGENTS.md §5), eventos y recordatorios (00-Meta/agenda/*.md),
// Google Calendar opcional y la línea de tiempo (diario + sesiones + eventos).
import { $, acciones, api, el, pedirPermisoNotificaciones, sonar } from './core.js';

const PILAR = { creacion: 'Creación', vitalidad: 'Vitalidad', conexion: 'Conexión', sabiduria: 'Sabiduría' };
const avisados = new Set();
const hoyIso = () => new Date().toLocaleDateString('sv');
const aviso = t => { $('#agAviso').textContent = t; };

function fechaSel() { return $('#agFecha').value || hoyIso(); }
function moverDia(n) { const d = new Date(fechaSel() + 'T12:00'); d.setDate(d.getDate() + n); $('#agFecha').value = d.toLocaleDateString('sv'); cargarAgenda(); }

function horaDe(x) { return x.inicio ? x.inicio + (x.fin ? '–' + x.fin : '') : 'todo el día'; }

function pintarDia(d) {
  const ahora = new Date().toTimeString().slice(0, 5), esHoy = d.fecha === hoyIso();
  const ub = $('#agBloques'); ub.innerHTML = '';
  d.bloques.forEach(b => {
    const li = el('li', esHoy && b.inicio && b.inicio <= ahora && (!b.fin || ahora < b.fin) ? 'ahora' : '');
    li.append(el('span', 'ag-h', horaDe(b)), el('span', '', b.titulo), el('small', 'sub', b.energia && b.energia !== '—' ? ' · ' + b.energia : ''));
    ub.appendChild(li);
  });
  if (!d.bloques.length) ub.innerHTML = '<li class="sub">Sin bloques: revisa la tabla «Ritmo y energía» de AGENTS.md.</li>';
  const ue = $('#agEventos'); ue.innerHTML = '';
  d.eventos.forEach(e => {
    const li = el('li', e.origen === 'google' ? 'google' : '');
    li.append(el('span', 'ag-h', horaDe(e)), el('span', '', e.titulo));
    if (e.pilar) li.appendChild(el('span', 'chip', PILAR[e.pilar] || e.pilar));
    if (e.recordar_min !== null && e.recordar_min !== undefined) li.appendChild(el('small', 'sub', ` ⏰ ${e.recordar_min} min antes`));
    if (e.origen === 'google') li.appendChild(el('small', 'sub', ' · Google'));
    else {
      const b = el('button', 'mini', '✕'); b.title = 'Borrar evento';
      b.onclick = async () => { if (!confirm(`¿Borrar «${e.titulo}»?`)) return; try { await api(`/agenda/eventos/${e.clave}`, { method: 'DELETE' }); cargarAgenda(); } catch (x) { aviso('⚠ ' + x.message); } };
      li.appendChild(b);
    }
    ue.appendChild(li);
  });
  if (!d.eventos.length) ue.innerHTML = '<li class="sub">Sin eventos este día.</li>';
  const g = d.google || {};
  $('#agGoogle').textContent = g.conectado ? '✓ Google Calendar conectado' : (g.motivo || '');
  $('#agConectar').hidden = g.conectado || !g.motivo || !/Conectar/.test(g.motivo);
  $('#agTraer').hidden = !g.conectado;
  $('#agGoogleChk').disabled = !g.conectado;
}

async function pintarLinea(fecha) {
  const c = $('#agLinea'); c.innerHTML = '';
  let l; try { l = await api('/agenda/linea?fecha=' + fecha); } catch (e) { c.textContent = '⚠ ' + e.message; return; }
  const items = [];
  l.eventos.forEach(e => items.push([e.inicio || '00:00', '🗓 ' + e.titulo]));
  l.sesiones.forEach(s => items.push([s.hora, `⏱ ${s.minutos} min · ${s.tipo} · ${s.curso}`]));
  items.sort((a, b) => a[0].localeCompare(b[0])).forEach(([h, t]) => { const d = el('div', 'ag-item'); d.append(el('span', 'ag-h', h === '00:00' ? '—' : h), el('span', '', t)); c.appendChild(d); });
  Object.entries(l.diario).forEach(([sec, lista]) => {
    c.appendChild(el('h5', '', sec));
    lista.forEach(x => c.appendChild(el('div', 'ag-item', '· ' + x)));
  });
  if (!c.childElementCount) c.innerHTML = '<span class="sub">Nada registrado este día.</span>';
}

export async function cargarAgenda() {
  const fecha = fechaSel();
  try { pintarDia(await api('/agenda/dia?fecha=' + fecha)); } catch (e) { aviso('⚠ ' + e.message); }
  pintarLinea(fecha);
}

async function revisarRecordatorios() {
  try {
    (await api('/agenda/proximos?minutos=1')).forEach(e => {
      const k = e.clave + e.aviso; if (avisados.has(k)) return;
      avisados.add(k); sonar(`${e.titulo} a las ${e.inicio}`);
    });
  } catch (e) {}
}

export function iniciarAgenda() {
  acciones.cargarAgenda = cargarAgenda;
  $('#agFecha').value = hoyIso();
  $('#agFecha').onchange = cargarAgenda;
  $('#agPrev').onclick = () => moverDia(-1);
  $('#agNext').onclick = () => moverDia(1);
  $('#agHoy').onclick = () => { $('#agFecha').value = hoyIso(); cargarAgenda(); };
  $('#agCrear').onclick = async () => {
    const recordar = $('#agRecordar').value;
    const cuerpo = { fecha: fechaSel(), titulo: $('#agTitulo').value.trim(), inicio: $('#agInicio').value, fin: $('#agFin').value,
      pilar: $('#agPilar').value, recordar_min: recordar === '' ? null : +recordar, en_google: $('#agGoogleChk').checked };
    if (!cuerpo.titulo) { aviso('Escribe el título.'); $('#agTitulo').focus(); return; }
    if (cuerpo.recordar_min !== null) pedirPermisoNotificaciones();
    try { pintarDia(await api('/agenda/eventos', { body: cuerpo })); $('#agTitulo').value = ''; aviso('✓ Agregado y guardado en el vault.'); pintarLinea(fechaSel()); }
    catch (e) { aviso('⚠ ' + e.message); }
  };
  $('#agTitulo').onkeydown = e => { if (e.key === 'Enter') $('#agCrear').click(); };
  $('#agConectar').onclick = async () => { aviso('Se abrirá el navegador para que autorices tu cuenta de Google…'); try { await api('/agenda/google/conectar', { body: {} }); cargarAgenda(); aviso('✓ Conectado.'); } catch (e) { aviso('⚠ ' + e.message); } };
  $('#agTraer').onclick = async () => { try { const r = await api('/agenda/google/traer', { body: {} }); aviso(`✓ ${r.traidos} evento(s) traídos de Google.`); cargarAgenda(); } catch (e) { aviso('⚠ ' + e.message); } };
  setInterval(revisarRecordatorios, 30000);
  revisarRecordatorios();
}
