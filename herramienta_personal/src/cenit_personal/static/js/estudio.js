// estudio.js — reloj de foco con alarma, sesiones avanzar/consumir, listas de cursos y tareas.
// Todo lo guarda la API en SQLite y se sincroniza con plan-estudio.md y el diario.
import { $, acciones, api, desbloquearAudio, el, fmtMin, guardar, leer, pedirPermisoNotificaciones, sonar } from './core.js';

let est = { cursos: [], tareas: [], hoy: { min: 0, avanzar: 0, consumir: 0, sesiones: [] }, por_curso: {} };
const reloj = leer('reloj', { dur: 25, acum: 0, desde: null, curso: '', tarea: '', tipo: 'avanzar' });
let alarmaOn = leer('alarma', true);
let finTimer = null;
const fmt = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;
  return (h ? h + ':' + String(m).padStart(2, '0') : String(m).padStart(2, '0')) + ':' + String(x).padStart(2, '0'); };
const transcurrido = () => reloj.acum + (reloj.desde ? Date.now() - reloj.desde : 0);
const aviso = t => { $('#estAviso').textContent = t; };

function pintarReloj() {
  const ms = transcurrido(), total = reloj.dur * 60000, d = $('#digitos');
  if (reloj.dur) { const resta = total - ms; d.textContent = fmt(resta / 1000); $('#barra').style.width = Math.min(100, ms / total * 100) + '%'; d.classList.toggle('fin', resta <= 0); }
  else { d.textContent = fmt(ms / 1000); $('#barra').style.width = '0'; d.classList.remove('fin'); }
  $('#bIniciar').textContent = reloj.desde ? '⏸ Pausar' : (ms > 0 ? '▶ Reanudar' : '▶ Iniciar');
  document.querySelectorAll('#presets button').forEach(b => b.classList.toggle('on', +b.dataset.m === reloj.dur));
  document.querySelectorAll('#tipoSes button').forEach(b => b.classList.toggle('on', b.dataset.t === reloj.tipo));
  document.title = reloj.desde ? d.textContent + ' · CENIT' : 'CENIT';
}

// Un solo setTimeout hasta el final (no una cadena): Chrome no lo frena en segundo plano.
function programarAlarma() {
  clearTimeout(finTimer); finTimer = null;
  if (!(reloj.desde && reloj.dur)) return;
  const resta = reloj.dur * 60000 - transcurrido();
  if (resta > 0) finTimer = setTimeout(() => {
    const msg = `Sesión terminada: ${reloj.dur} min${reloj.curso ? ' de ' + reloj.curso : ''}`;
    aviso('✓ ' + msg + '. Pulsa «Terminar y guardar» para registrarla.');
    if (alarmaOn) sonar(msg);
  }, resta);
}

function pintarEstudio() {
  const sc = $('#selCurso'), st = $('#selTarea');
  sc.innerHTML = '';
  [...est.cursos.filter(c => !c.hecho), ...est.cursos.filter(c => c.hecho)].forEach(c => { const o = el('option', '', c.texto); o.value = c.texto; sc.appendChild(o); });
  const o0 = el('option', '', 'Sin curso'); o0.value = ''; sc.appendChild(o0);
  if (reloj.curso && [...sc.options].some(o => o.value === reloj.curso)) sc.value = reloj.curso;
  st.innerHTML = '<option value="">Sin tarea concreta</option>';
  est.tareas.filter(t => !t.hecho).forEach(t => { const o = el('option', '', t.texto); o.value = t.texto; st.appendChild(o); });
  if ([...st.options].some(o => o.value === reloj.tarea)) st.value = reloj.tarea;
  const lista = (ul, items, nombre) => {
    ul.innerHTML = '';
    items.forEach(it => {
      const li = el('li', it.hecho ? 'hecho' : ''), cb = document.createElement('input');
      cb.type = 'checkbox'; cb.checked = it.hecho;
      cb.onchange = () => cambiar(() => api(`/estudio/${nombre}/${it.i}`, { method: 'PATCH', body: { hecho: cb.checked } }));
      li.append(cb, el('span', '', it.texto));
      if (nombre === 'cursos') {
        const m = est.por_curso[it.texto] || 0;
        if (m) li.appendChild(el('small', '', fmtMin(m)));
        const b1 = el('button', 'mini', 'Estudiar'), b2 = el('button', 'mini', '✦ Profundizar');
        b1.onclick = () => { if (reloj.desde) return; sc.value = it.texto; reloj.curso = it.texto; guardar('reloj', reloj); $('#bIniciar').focus(); };
        b2.onclick = () => acciones.profundizar(it.texto);
        li.append(b1, b2);
      }
      ul.appendChild(li);
    });
    if (!items.length) ul.innerHTML = '<li class="sub">Vacío</li>';
  };
  lista($('#lTareas'), est.tareas, 'tareas'); lista($('#lCursos'), est.cursos, 'cursos');
  const h = est.hoy;
  $('#hoyEst').innerHTML = h.min
    ? `<b>Hoy: ${fmtMin(h.min)}</b> · avanzar ${fmtMin(h.avanzar)} · consumir ${fmtMin(h.consumir)}` +
      (h.consumir > h.avanzar ? '<br><span class="sub">Hoy hubo más consumo que práctica: ¿una tarea práctica corta?</span>' : '')
    : '<span class="sub">Hoy aún no hay sesiones registradas.</span>';
  if (est.conflictos && est.conflictos.length) aviso('⚠ Hay cambios en conflicto entre Obsidian y CENIT: revísalos en el aviso de arriba.');
}

async function cambiar(fn) {
  try { est = await fn(); pintarEstudio(); }
  catch (e) { aviso('No se pudo actualizar: ' + e.message); cargarEstudio(); }
}
export async function cargarEstudio() { try { est = await api('/estudio'); pintarEstudio(); } catch (e) {} }

export function iniciarEstudio() {
  acciones.cargarEstudio = cargarEstudio;
  $('#bIniciar').onclick = () => {
    desbloquearAudio();
    if (alarmaOn) pedirPermisoNotificaciones();
    if (reloj.desde) { reloj.acum = transcurrido(); reloj.desde = null; } else { reloj.desde = Date.now(); aviso(''); }
    reloj.curso = $('#selCurso').value; reloj.tarea = $('#selTarea').value;
    guardar('reloj', reloj); programarAlarma(); pintarReloj();
  };
  $('#bReiniciar').onclick = () => {
    if (transcurrido() > 60000 && !confirm('¿Descartar esta sesión sin guardarla?')) return;
    reloj.acum = 0; reloj.desde = null; guardar('reloj', reloj); programarAlarma(); pintarReloj(); aviso('');
  };
  $('#bTerminar').onclick = async () => {
    const min = Math.round(transcurrido() / 60000);
    if (min < 1) { aviso('Menos de 1 minuto: no se registra.'); return; }
    reloj.curso = $('#selCurso').value; reloj.tarea = $('#selTarea').value;
    try {
      const j = await api('/estudio/sesiones/nueva', { body: { minutos: min, curso: reloj.curso, tarea: reloj.tarea, tipo: reloj.tipo } });
      est = j; reloj.acum = 0; reloj.desde = null; guardar('reloj', reloj); programarAlarma();
      aviso(`✓ ${min} min (${reloj.tipo}) guardados en ${j.ruta}`); pintarEstudio(); pintarReloj();
    } catch (e) { aviso('No se pudo guardar: ' + e.message); }
  };
  document.querySelectorAll('#presets button').forEach(b => b.onclick = () => { if (reloj.desde) return; reloj.dur = +b.dataset.m; guardar('reloj', reloj); pintarReloj(); });
  document.querySelectorAll('#tipoSes button').forEach(b => b.onclick = () => { reloj.tipo = b.dataset.t; guardar('reloj', reloj); pintarReloj(); });
  $('#chkAlarma').checked = alarmaOn;
  $('#chkAlarma').onchange = () => { alarmaOn = $('#chkAlarma').checked; guardar('alarma', alarmaOn); if (alarmaOn) pedirPermisoNotificaciones(); };
  $('#horaRec').value = leer('horaRec', '');
  $('#horaRec').onchange = () => guardar('horaRec', $('#horaRec').value);
  setInterval(() => {  // recordatorio diario: suena una vez al día a la hora elegida
    const h = $('#horaRec').value; if (!h) return;
    const ahora = new Date(), hoy = ahora.toLocaleDateString('sv');
    if (ahora.toTimeString().slice(0, 5) === h && leer('recHecho', '') !== hoy) { guardar('recHecho', hoy); if (alarmaOn) sonar('Hora de estudiar: ' + ($('#selCurso').value || 'tu plan de estudio')); }
  }, 20000);
  const agregar = (input, lista) => { const v = input.value.trim(); if (!v) return; input.value = ''; cambiar(() => api(`/estudio/${lista}`, { body: { texto: v } })); };
  $('#aTarea').onclick = () => agregar($('#nTarea'), 'tareas');
  $('#aCurso').onclick = () => agregar($('#nCurso'), 'cursos');
  $('#nTarea').onkeydown = e => { if (e.key === 'Enter') agregar($('#nTarea'), 'tareas'); };
  $('#nCurso').onkeydown = e => { if (e.key === 'Enter') agregar($('#nCurso'), 'cursos'); };
  setInterval(pintarReloj, 1000);
  pintarReloj(); programarAlarma(); cargarEstudio();
}
