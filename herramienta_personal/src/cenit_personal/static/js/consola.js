// consola.js — Console de Antigravity: modos (Solo leer / Puede editar / Autorización total con
// checklist), sesión, eventos NDJSON y lista de cambios del turno (marcado = conservar).
import { $, acciones, api, botonCopiar, cajaDeTexto, el, guardar, leer, leerNdjson, md } from './core.js';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
let cmodo = leer('cmodo', 'plan');
let csesion = leer('csesion', null);
let hilo = leer('chilo', null);      // conversación guardada en CENIT (Historial)
let ocupado = false;
if (csesion && !UUID.test(csesion)) csesion = null;
if (!['plan', 'accept-edits', 'total'].includes(cmodo)) cmodo = 'plan';
// Checklist de la Autorización total. Por defecto: editar y crear sí; lo irreversible, no.
const cpermisos = Object.assign({ editar: true, crear: true, borrar: false, comandos: false, xertify: false, descargas: false }, leer('cpermisos', {}));

function pintarModo() {
  document.querySelectorAll('#cmodo button').forEach(b => b.classList.toggle('on', b.dataset.m === cmodo));
  $('#csesion').textContent = csesion ? 'sesión ' + csesion.slice(0, 8) + '…' : 'sesión nueva';
  $('#cpermisos').classList.toggle('on', cmodo === 'total');
  document.querySelectorAll('#cpermisos input').forEach(c => c.checked = !!cpermisos[c.dataset.p]);
  $('#cpista').textContent = cmodo === 'total'
    ? `Autorización total · ${Object.values(cpermisos).filter(Boolean).length}/6 permisos · al final eliges qué cambios conservar`
    : 'Comandos de terminal: se niegan solos (modo seguro) · Editar archivos: solo con «Puede editar» o «Autorización total»';
}

// Lista de verificación de cambios del turno: marcado = conservar; desmarcado = revertir.
function pintarCambios(ev, antesDe) {
  const c = el('div', 'ccambios');
  c.appendChild(el('h4', '', ev.lista.length ? `Cambios de este turno (${ev.lista.length}) · marcado = conservar` : 'Sin cambios en archivos del vault'));
  ev.revertidos.forEach(r => c.appendChild(el('div', 'rev', `↺ revertido solo: ${r.ruta} — ${r.motivo}`)));
  const filas = [];
  ev.lista.forEach(x => {
    const f = el('div', 'fila'), chk = document.createElement('input'), pre = el('pre', '', x.diff), ver = el('button', 'btn', 'ver');
    chk.type = 'checkbox'; chk.checked = true; pre.style.display = 'none';
    ver.onclick = () => { pre.style.display = pre.style.display === 'none' ? 'block' : 'none'; };
    f.append(chk, el('span', 'cest ' + x.estado, x.estado), el('code', '', x.ruta + (x.xertify ? '  · Xertify' : '')), el('span', 'num', `+${x.mas} −${x.menos}`), ver);
    c.append(f, pre); filas.push({ x, chk, f });
  });
  if (filas.length) {
    const acc = el('div', 'acciones'), bRev = el('button', 'btn', '↺ Revertir desmarcados'), bOk = el('button', 'btn', '✓ Conservar todo'), msg = el('span', 'num');
    const fin = t => { filas.forEach(y => y.chk.disabled = true); bRev.disabled = bOk.disabled = true; msg.textContent = t; };
    bOk.onclick = () => fin('✓ conservado');
    bRev.onclick = async () => {
      const rutas = filas.filter(y => !y.chk.checked).map(y => y.x.ruta);
      if (!rutas.length) { msg.textContent = 'Desmarca primero lo que quieras deshacer.'; return; }
      try {
        const j = await api('/consola/revertir', { body: { punto: ev.punto, rutas } });
        filas.forEach(y => { if (j.revertidos.includes(y.x.ruta)) y.f.classList.add('hecho'); });
        fin(`↺ ${j.revertidos.length} revertido(s) · el resto se conserva`);
      } catch (e) { msg.textContent = '⚠ ' + e.message; }
    };
    acc.append(bRev, bOk, msg); c.appendChild(acc);
  }
  $('#clog').insertBefore(c, antesDe);
}

const linea = (cls, txt) => { const d = el('div', cls, txt); $('#clog').appendChild(d); return d; };
const bajar = () => { const c = $('#clog'); c.scrollTop = c.scrollHeight; };
export const cuerpoConsola = texto => ({ texto, modo: cmodo, permisos: cmodo === 'total' ? cpermisos : {} });

export async function cEnviar(texto, aceptado) {
  texto = (texto || '').trim(); if (!texto || ocupado) return;
  if (acciones.analisisConsola() && !aceptado) { acciones.abrirLupa(texto, 'consola'); return; }
  ocupado = true; $('#cenviar').disabled = true;
  linea('cl-user', texto + ({ 'accept-edits': '   [puede editar]', total: '   [autorización total]' }[cmodo] || '')
    + (aceptado ? `   [📊 prompt analizado${aceptado.excluir.length ? ', ' + aceptado.excluir.length + ' fragmento(s) quitados' : ''}]` : ''));
  const espera = linea('cl-tool', '⟳ Antigravity trabajando…'), t0 = Date.now();
  const reloj = setInterval(() => { espera.textContent = `⟳ Antigravity trabajando… ${Math.round((Date.now() - t0) / 1000)} s`; }, 1000);
  let bloque = null, acc = ''; const herr = {}, turno = [];
  const insertar = n => $('#clog').insertBefore(n, espera);
  const procesar = ev => {
    if (ev.tipo === 'texto') {
      if (!bloque) { bloque = el('div', 'cl-text md'); insertar(bloque); turno.push(bloque); }
      acc += ev.t; bloque.innerHTML = md(acc);
    } else if (ev.tipo === 'herramienta') {
      const k = ev.nombre + '|' + ev.detalle;
      if (!herr[k]) { herr[k] = el('div', 'cl-tool'); insertar(herr[k]); bloque = null; acc = ''; }
      const hecho = ev.estado === 'DONE', fallo = ev.estado === 'ERROR';
      herr[k].className = fallo ? 'cl-err' : 'cl-tool' + (hecho ? ' ok' : '');
      herr[k].textContent = `${hecho ? '✓' : fallo ? '✗' : '⟳'} ${ev.nombre} ${ev.detalle || ''}${hecho && ev.seg ? ' · ' + Number(ev.seg).toFixed(1) + ' s' : ''}`;
    } else if (ev.tipo === 'error') {
      insertar(el('div', 'cl-err', '⚠ ' + ev.t));
    } else if (ev.tipo === 'fin') {
      // La respuesta final completa manda: reemplaza los bloques pintados por fragmentos.
      const final = (ev.respuesta && ev.respuesta.trim()) ? ev.respuesta : acc;
      if (ev.respuesta && ev.respuesta.trim()) { turno.forEach(b => b.remove()); turno.length = 0; const f = el('div', 'cl-text md'); f.innerHTML = md(ev.respuesta); insertar(f); }
      if (final.trim()) { const barra = el('div', 'msg-acciones'); barra.appendChild(botonCopiar(() => final)); insertar(barra); }
      if (ev.conversacion && UUID.test(ev.conversacion)) { csesion = ev.conversacion; guardar('csesion', csesion); }
      $('#ctok').textContent = ev.tokens ? ev.tokens.toLocaleString('es') + ' tokens' : '';
      insertar(el('div', 'cl-fin', `${ev.estado === 'SUCCESS' ? '✓ listo' : '✗ ' + ev.estado} · ${Math.round((Date.now() - t0) / 1000)} s`));
    } else if (ev.tipo === 'hilo') {
      hilo = ev.id; guardar('chilo', hilo); acciones.historialCambio && acciones.historialCambio();
    } else if (ev.tipo === 'cambios') {
      pintarCambios(ev, espera);
    }
    bajar();
  };
  try {
    const r = await api('/consola', { body: Object.assign({ ...cuerpoConsola(texto), conversacion: csesion, hilo }, aceptado || {}), crudo: true });
    await leerNdjson(r, procesar);
  } catch (e) { procesar({ tipo: 'error', t: 'No pude hablar con Antigravity (' + e.message + ').' }); }
  clearInterval(reloj); espera.remove(); pintarModo();
  ocupado = false; $('#cenviar').disabled = false; $('#ctexto').focus();
}

// Retomar un hilo guardado: se muestra lo conversado y el próximo mensaje lo continúa en el Historial.
// (La memoria propia de Antigravity es su sesión; si ya caducó, empieza una nueva con este contexto a la vista.)
function abrirHiloConsola(conv) {
  if (ocupado) return;
  hilo = conv.id; guardar('chilo', hilo); $('#clog').innerHTML = '';
  conv.mensajes.forEach(m => {
    if (m.rol === 'user') linea('cl-user', m.contenido);
    else { const d = el('div', 'cl-text md'); d.innerHTML = md(m.contenido); $('#clog').appendChild(d);
      const barra = el('div', 'msg-acciones'); barra.appendChild(botonCopiar(() => m.contenido)); $('#clog').appendChild(barra); }
  });
  acciones.verModo('vConsole'); bajar(); $('#ctexto').focus();
}

export function iniciarConsola() {
  acciones.cEnviar = cEnviar;
  acciones.abrirHiloConsola = abrirHiloConsola;
  acciones.cuerpoConsola = cuerpoConsola;
  document.querySelectorAll('#cmodo button').forEach(b => b.onclick = () => {
    if (b.dataset.m === 'total' && cmodo !== 'total' && !confirm('Autorización total: Antigravity actuará sin preguntar en cada paso, dentro del checklist. Habrá un punto de restauración antes de cada turno. ¿Activar?')) return;
    cmodo = b.dataset.m; guardar('cmodo', cmodo); pintarModo();
  });
  document.querySelectorAll('#cpermisos input').forEach(c => c.onchange = () => { cpermisos[c.dataset.p] = c.checked; guardar('cpermisos', cpermisos); pintarModo(); });
  $('#cnueva').onclick = () => { if (ocupado) return; csesion = null; hilo = null; guardar('csesion', null); guardar('chilo', null); $('#clog').innerHTML = ''; pintarModo(); $('#ctexto').focus(); };
  cajaDeTexto($('#ctexto'), cEnviar);
  $('#cenviar').onclick = () => { const t = $('#ctexto'), v = t.value; t.value = ''; t.style.height = 'auto'; cEnviar(v); };
  pintarModo();
}
