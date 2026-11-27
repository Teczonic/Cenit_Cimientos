// chat.js — conversación con CENIT: bienvenida, burbujas, streaming, opciones, diario y Log por secciones.
import { $, acciones, api, botonCopiar, cajaDeTexto, despiezar, el, estado, guardar, md } from './core.js';

let ocupado = false;
const bajar = () => { const m = $('#mensajes'); m.scrollTop = m.scrollHeight; };

function pintarBienvenida() {
  const h = new Date().getHours();
  const saludo = h < 12 ? 'Buenos días' : h < 19 ? 'Buenas tardes' : 'Buenas noches';
  const sugerida = h < 12 ? ['hoy', 'Planear el día'] : h >= 19 ? ['log', 'Escribir el diario'] : ['hoy', 'Ver opciones'];
  $('#mensajes').innerHTML = `<div class="bienv"><h1>${saludo}, Moshe</h1>
    <p>Soy CENIT. Conozco tu vault, tus 4 pilares y tus procedimientos. ¿Cómo está tu energía?</p>
    <div class="tarjetas">
      <button data-m="${sugerida[0]}"><b>${sugerida[1]}</b><span>Te propongo algo según la hora</span></button>
      <button data-m="act"><b>Estoy trabado</b><span>Plantilla ACT, paso a paso</span></button>
      <button data-m="¿Qué decidí sobre Cenit y por qué?"><b>Preguntar al vault</b><span>Con la nota de origen</span></button>
      <button data-m="riesgo"><b>Tengo una idea nueva</b><span>Evaluador de riesgo de ruta</span></button>
    </div></div>`;
  $('#mensajes').querySelectorAll('[data-m]').forEach(b => b.onclick = () => enviar(b.dataset.m));
}

function burbujaUsuario(t) {
  const d = el('div', 'msg u'); const b = el('div', 'burbuja', t); d.appendChild(b);
  $('#mensajes').appendChild(d); return d;
}
function burbujaAgente() {
  const d = el('div', 'msg a');
  d.innerHTML = '<div class="av"></div><div class="burbuja"><div class="md"></div><div class="extras"></div></div>';
  $('#mensajes').appendChild(d); return d;
}

// Log asistido: cada frase con su sección propuesta y su %. Confirmar guarda los ejemplos (entrenan
// al clasificador) y aplica al diario como siempre.
async function logPorSecciones(card, texto) {
  const pre = card.querySelector('pre'), acc = card.querySelector('.acc');
  acc.querySelectorAll('button').forEach(b => b.disabled = true);
  pre.textContent = 'Clasificando frases…';
  let r;
  try { r = await api('/analisis/log', { body: { texto } }); }
  catch (e) { pre.textContent = '⚠ ' + e.message; acc.querySelectorAll('button').forEach(b => b.disabled = false); return; }
  const lista = el('div', 'logsec');
  if (r.aviso) lista.appendChild(el('div', 'lnota', r.aviso));
  const filas = r.frases.map(f => {
    const d = el('div', 'logfila'), sel = document.createElement('select');
    r.secciones.forEach(s => { const o = el('option', '', `${s} · ${Math.round((f.probs[s] || 0) * 100)} %`); o.value = s; sel.appendChild(o); });
    sel.value = f.seccion;
    d.append(sel, el('span', '', f.frase)); lista.appendChild(d);
    return { f, sel };
  });
  const pie = el('div', 'acc'), conf = el('button', 'btn ok', '✓ Confirmar y aplicar'), msg = el('span', 'lnota');
  pie.append(conf, msg); lista.appendChild(pie);
  pre.replaceWith(lista); acc.remove();
  conf.onclick = async () => {
    conf.disabled = true; msg.textContent = 'Guardando…';
    try {
      const j = await api('/analisis/log/confirmar', { body: { motor: r.motor, filas: filas.map(({ f, sel }) => ({ frase: f.frase, propuesta: f.seccion, seccion: sel.value, p: f.p })) } });
      const k = await api('/diario', { body: { texto: j.texto } });
      msg.textContent = `✓ Guardado en ${k.ruta} · ${j.guardados} ejemplos (${j.corregidas} corregidos) para entrenar`;
      filas.forEach(({ sel }) => sel.disabled = true);
    } catch (e) { conf.disabled = false; msg.textContent = '⚠ ' + e.message; }
  };
}

function rematar(nodo, texto, fuentes, interactivo) {
  const { cuerpo, opciones, diario } = despiezar(texto);
  nodo.querySelector('.md').innerHTML = md(cuerpo);
  const ex = nodo.querySelector('.extras'); ex.innerHTML = '';
  if (texto.trim()) { const barra = el('div', 'msg-acciones'); barra.appendChild(botonCopiar(() => texto)); ex.appendChild(barra); }
  if (diario) {
    const c = el('div', 'diario');
    c.innerHTML = `<header><b>Propuesta para el diario de hoy</b><div class="acc">
      <button class="btn ok">Aplicar al diario</button><button class="btn">Descartar</button><button class="btn" title="CENIT propone la sección de cada frase; tú confirmas o corriges (cada corrección entrena al clasificador)">🗂 Por secciones</button></div></header><pre></pre>`;
    c.querySelector('pre').textContent = diario;
    const [ok, no, sec] = c.querySelectorAll('button');
    sec.onclick = () => logPorSecciones(c, diario);
    ok.onclick = async () => {
      ok.disabled = no.disabled = true; ok.textContent = 'Guardando…';
      try { const j = await api('/diario', { body: { texto: diario } }); ok.textContent = '✓ Guardado en ' + j.ruta; no.remove(); }
      catch (e) { ok.disabled = no.disabled = false; ok.textContent = 'Reintentar'; }
    };
    no.onclick = () => c.remove();
    ex.appendChild(c);
  }
  if (fuentes && fuentes.length) {
    const f = el('div', 'fuentes');
    fuentes.forEach(x => { const s = el('span', 'chip', x.nombre); s.title = x.ruta; f.appendChild(s); });
    ex.appendChild(f);
  }
  if (opciones.length && interactivo) {
    const o = el('div', 'opciones');
    opciones.forEach(op => { const b = document.createElement('button'); b.innerHTML = '<i>' + op.n + '</i>'; b.append(op.t); b.onclick = () => enviar(op.n + ') ' + op.t); o.appendChild(b); });
    ex.appendChild(o);
  }
}

export function pintarHistoria() {
  if (!estado.historia.length) { pintarBienvenida(); return; }
  $('#mensajes').innerHTML = '';
  estado.historia.forEach((m, k) => {
    if (m.role === 'user') burbujaUsuario(m.content);
    else rematar(burbujaAgente(), m.content, m.fuentes, k === estado.historia.length - 1);
  });
  bajar();
}

export async function enviar(texto, aceptado) {
  texto = (texto || '').trim(); if (!texto || ocupado) return;
  // 📊 Modo análisis: Enter no envía, abre la Lupa. Solo «Aceptar prompt» llega aquí con `aceptado`.
  if (acciones.analisisChat && acciones.analisisChat() && !aceptado) { acciones.abrirLupa(texto, 'chat'); return; }
  ocupado = true; $('#enviar').disabled = true;
  if (!estado.historia.length) $('#mensajes').innerHTML = '';
  document.querySelectorAll('.opciones').forEach(o => o.remove());
  estado.historia.push({ role: 'user', content: texto }); burbujaUsuario(texto);
  const nodo = burbujaAgente(), mdn = nodo.querySelector('.md'), t0 = Date.now();
  mdn.innerHTML = '<div class="pensando"><i></i><i></i><i></i><span>CENIT está pensando…</span></div>';
  const reloj = setInterval(() => { const s = nodo.querySelector('.pensando span'); if (s) s.textContent = `CENIT está pensando… ${Math.round((Date.now() - t0) / 1000)} s`; }, 1000);
  bajar();
  let acumulado = '', fuentes = [];
  try {
    // La API acepta 40 mensajes de hasta 12 000 caracteres (el modelo usa los últimos 12): una
    // conversación larga retomada del Historial se manda recortada, nunca entera.
    const mensajes = estado.historia.slice(-40).map(({ role, content }) => ({ role, content: content.slice(0, 12000) }));
    const cuerpo = Object.assign({ mensajes, energia: estado.energia, xertify: estado.xertify, hilo: estado.conversacion }, aceptado || {});
    const r = await api('/chat', { body: cuerpo, crudo: true });
    try { fuentes = JSON.parse(r.headers.get('X-Cenit-Fuentes') || '[]'); } catch (e) {}
    const hilo = r.headers.get('X-Cenit-Conversacion');
    if (hilo) { estado.conversacion = hilo; guardar('conversacion', hilo); }
    const lector = r.body.getReader(), dec = new TextDecoder(); let ultimo = 0;
    while (true) {
      const { value, done } = await lector.read(); if (done) break;
      acumulado += dec.decode(value, { stream: true });
      if (Date.now() - ultimo > 120) { mdn.innerHTML = md(acumulado); bajar(); ultimo = Date.now(); }
    }
  } catch (e) {
    acumulado += (acumulado ? '\n\n' : '') + '_No pude conectar con CENIT (' + e.message + '). ¿Sigue abierta la ventana de iniciar.cmd?_\n\n1) Reintentar\n2) Ver el tablero';
  }
  clearInterval(reloj);
  estado.historia.push({ role: 'assistant', content: acumulado, fuentes });
  guardar('historia', estado.historia.slice(-40));
  acciones.historialCambio && acciones.historialCambio();
  rematar(nodo, acumulado, fuentes, true); bajar();
  $('#fuentesN').textContent = fuentes.length ? `${fuentes.length} nota(s) del vault usadas` : '';
  ocupado = false; $('#enviar').disabled = false; $('#texto').focus();
}

function nuevaConversacion() {
  estado.historia = []; estado.conversacion = null;
  guardar('historia', []); guardar('conversacion', null); pintarBienvenida();
}

// Retomar una conversación guardada (desde el Historial): se carga entera y el próximo mensaje la continúa.
export function abrirConversacion(conv) {
  if (ocupado) return;
  estado.historia = conv.mensajes.map(m => ({ role: m.rol, content: m.contenido, fuentes: m.fuentes }));
  estado.conversacion = conv.id;
  guardar('historia', estado.historia.slice(-40)); guardar('conversacion', conv.id);
  pintarHistoria(); acciones.verModo('vCenit'); $('#texto').focus();
}

// Una sola vez: el chat que vivía solo en este navegador pasa al servidor para no perderlo.
async function migrarHistoriaLocal() {
  if (estado.conversacion || !estado.historia.length) return;
  try {
    const r = await api('/conversaciones', { body: { tipo: 'chat', mensajes: estado.historia.filter(m => (m.content || '').trim())
      .map(m => ({ rol: m.role, contenido: m.content, fuentes: (m.fuentes || []).map(f => ({ nombre: f.nombre, ruta: f.ruta })) })) } });
    estado.conversacion = r.id; guardar('conversacion', r.id);
  } catch (e) {}
}

export function iniciarChat() {
  acciones.enviar = enviar;
  acciones.pintarHistoria = pintarHistoria;
  acciones.abrirConversacion = abrirConversacion;
  acciones.nuevaConversacion = nuevaConversacion;
  const pintarEnergia = () => document.querySelectorAll('#energia button').forEach(b => b.classList.toggle('on', b.dataset.e === estado.energia));
  document.querySelectorAll('#energia button').forEach(b => b.onclick = () => { estado.energia = estado.energia === b.dataset.e ? '' : b.dataset.e; guardar('energia', estado.energia); pintarEnergia(); });
  $('#nuevo').onclick = () => { if (ocupado) return; nuevaConversacion(); acciones.verModo('vCenit'); $('#texto').focus(); };
  cajaDeTexto($('#texto'), enviar);
  $('#enviar').onclick = () => { const ta = $('#texto'), v = ta.value; ta.value = ''; ta.style.height = 'auto'; enviar(v); };
  pintarEnergia(); pintarHistoria(); migrarHistoriaLocal();
}
