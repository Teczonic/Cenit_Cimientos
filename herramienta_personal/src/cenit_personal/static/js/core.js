// core.js — utilidades compartidas, cliente de la API v1, estado común y mediador entre módulos.
// Sin dependencias ni compilación. Los módulos no se importan entre sí: se llaman por `acciones`
// (patrón Mediator), así no hay importaciones circulares.

export const $ = s => document.querySelector(s);
export const $$ = s => [...document.querySelectorAll(s)];
export const V1 = '/api/v1';

// ---------- almacenamiento local: solo comodidades de este navegador (todo funciona sin él) ----------
export const guardar = (k, v) => { try { localStorage.setItem('cenit.' + k, JSON.stringify(v)); } catch (e) {} };
export const leer = (k, d) => { try { const v = localStorage.getItem('cenit.' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } };

// Estado compartido por chat, Lupa, paneles y Notebook.
export const estado = {
  historia: leer('historia', []),          // caché local; la fuente es la conversación guardada en el servidor
  conversacion: leer('conversacion', null), // id de la conversación del chat en curso (null = nueva)
  energia: leer('energia', ''),
  xertify: leer('xertify', false),
};

// Botón «📋 Copiar»: pone el texto exacto (Markdown) en el portapapeles. Si el navegador no deja,
// usa un textarea temporal (navegadores sin permiso de portapapeles).
export function botonCopiar(obtenerTexto, etiqueta = '📋 Copiar') {
  const b = el('button', 'btn mini copiar', etiqueta);
  b.title = 'Copiar la respuesta al portapapeles';
  b.onclick = async ev => {
    ev.stopPropagation();
    const texto = obtenerTexto();
    try { await navigator.clipboard.writeText(texto); }
    catch (e) {
      const t = document.createElement('textarea'); t.value = texto; t.style.position = 'fixed'; t.style.opacity = '0';
      document.body.appendChild(t); t.select(); try { document.execCommand('copy'); } catch (_) {} t.remove();
    }
    b.textContent = '✓ Copiado'; setTimeout(() => { b.textContent = etiqueta; }, 1500);
  };
  return b;
}

// Mediador: cada módulo registra lo que ofrece; los demás lo llaman sin importarlo.
export const acciones = {};

// ---------- cliente de la API: errores uniformes {error, detalle} ----------
export class ErrorApi extends Error {
  constructor(estadoHttp, cuerpo) {
    const d = cuerpo && cuerpo.detalle !== undefined ? cuerpo.detalle : cuerpo && cuerpo.detail;
    super(typeof d === 'string' ? d : d ? JSON.stringify(d) : 'HTTP ' + estadoHttp);
    this.estado = estadoHttp;
  }
}

export async function api(ruta, opciones = {}) {
  const init = { method: opciones.method || (opciones.body !== undefined ? 'POST' : 'GET'), headers: {} };
  if (opciones.body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opciones.body); }
  const r = await fetch(V1 + ruta, init);
  if (opciones.crudo) {
    if (!r.ok) { let c = null; try { c = await r.json(); } catch (e) {} throw new ErrorApi(r.status, c); }
    return r;
  }
  let cuerpo = null; try { cuerpo = await r.json(); } catch (e) {}
  if (!r.ok) throw new ErrorApi(r.status, cuerpo);
  return cuerpo;
}

// Lee una respuesta NDJSON (un evento JSON por línea) y llama a `alEvento` con cada uno.
export async function leerNdjson(respuesta, alEvento) {
  const lector = respuesta.body.getReader(), dec = new TextDecoder();
  let buf = '';
  while (true) {
    const { value, done } = await lector.read(); if (done) break;
    buf += dec.decode(value, { stream: true });
    let i; while ((i = buf.indexOf('\n')) >= 0) {
      const l = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
      if (l) { try { alEvento(JSON.parse(l)); } catch (e) {} }
    }
  }
}

// ---------- markdown mínimo y seguro: se escapa TODO antes de dar formato ----------
export const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const inline = s => s
  .replace(/`([^`]+)`/g, '<code>$1</code>')
  .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
  .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, '$1<i>$2</i>')
  .replace(/(^|\s)_([^_\n]+)_(?=$|[\s.,;:!?)])/g, '$1<i>$2</i>');  // no toca snake_case

export function md(src) {
  const L = esc(src).split('\n'); const out = []; let i = 0;
  while (i < L.length) {
    const l = L[i];
    if (/^```/.test(l)) { const b = []; i++; while (i < L.length && !/^```/.test(L[i])) b.push(L[i++]); i++; out.push('<pre><code>' + b.join('\n') + '</code></pre>'); continue; }
    if (/^\s*\|/.test(l)) {
      let rows = []; while (i < L.length && /^\s*\|/.test(L[i])) rows.push(L[i++]);
      rows = rows.filter(r => !/^\s*\|[\s:|-]+\|\s*$/.test(r)).map(r => r.trim().replace(/^\||\|$/g, '').split('|').map(c => inline(c.trim())));
      if (rows.length) out.push('<table><thead><tr>' + rows[0].map(c => '<th>' + c + '</th>').join('') + '</tr></thead><tbody>' + rows.slice(1).map(r => '<tr>' + r.map(c => '<td>' + c + '</td>').join('') + '</tr>').join('') + '</tbody></table>');
      continue;
    }
    const h = l.match(/^(#{1,3})\s+(.*)/); if (h) { out.push('<h3>' + inline(h[2]) + '</h3>'); i++; continue; }
    if (/^\s*[-*•]\s+/.test(l)) {
      const b = [];
      while (i < L.length && /^\s*[-*•]\s+/.test(L[i])) {
        const item = L[i++].replace(/^\s*[-*•]\s+/, ''), t = item.match(/^\[([ xX])\]\s+(.*)/);
        b.push(t ? '<li class="tarea">' + (t[1] === ' ' ? '☐ ' : '☑ ') + inline(t[2]) + '</li>' : '<li>' + inline(item) + '</li>');
      }
      out.push('<ul>' + b.join('') + '</ul>'); continue;
    }
    if (/^\s*\d+[.)]\s+/.test(l)) { const b = []; while (i < L.length && /^\s*\d+[.)]\s+/.test(L[i])) b.push('<li>' + inline(L[i++].replace(/^\s*\d+[.)]\s+/, '')) + '</li>'); out.push('<ol>' + b.join('') + '</ol>'); continue; }
    if (!l.trim()) { i++; continue; }
    const p = []; while (i < L.length && L[i].trim() && !/^(```|\s*\||#{1,3}\s|\s*[-*•]\s|\s*\d+[.)]\s)/.test(L[i])) p.push(inline(L[i++]));
    if (p.length) out.push('<p>' + p.join('<br>') + '</p>'); else i++;
  }
  return out.join('');
}

// Separa del texto la propuesta de diario y las opciones numeradas finales.
export function despiezar(texto) {
  let diario = null;
  texto = texto.replace(/```diario\s*\n([\s\S]*?)```/, (_, d) => { diario = d.trim(); return ''; });
  const L = texto.replace(/\s+$/, '').split('\n'); const ops = [];
  let j = L.length - 1;
  while (j >= 0) {
    const m = L[j].match(/^\s*\**\s*(\d)\s*[).]\**\s+(.+?)\s*$/);
    if (m) { ops.unshift({ n: m[1], t: m[2].replace(/\*\*/g, '') }); j--; }
    else if (!L[j].trim() && ops.length) j--;
    else break;
  }
  if (ops.length >= 2) return { cuerpo: L.slice(0, j + 1).join('\n'), opciones: ops, diario };
  // Variante vista el 2026-11-26: todas las opciones en una sola línea, "**1)** X · **2)** Y".
  const ult = (L[L.length - 1] || '').replace(/\*\*/g, '');
  const partes = [...ult.matchAll(/(\d)\)\s*([^·•|]+?)(?=\s*[·•|]\s*\d\)|\s*$)/g)];
  if (partes.length >= 2) {
    const ini = ult.search(/\d\)/);
    return { cuerpo: L.slice(0, -1).concat(ini > 0 ? [ult.slice(0, ini)] : []).join('\n'), opciones: partes.map(p => ({ n: p[1], t: p[2].trim().replace(/[.`]+$/, '') })), diario };
  }
  return { cuerpo: texto, opciones: [], diario };
}

// ---------- pequeñas utilidades de interfaz ----------
export function cajaDeTexto(ta, alEnviar) {
  ta.addEventListener('input', () => { ta.style.height = 'auto'; ta.style.height = Math.min(ta.scrollHeight, 180) + 'px'; });
  ta.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); const v = ta.value; ta.value = ''; ta.style.height = 'auto'; alEnviar(v); } });
}
export const fmtMin = m => m >= 60 ? `${Math.floor(m / 60)} h ${m % 60 ? m % 60 + ' min' : ''}`.trim() : `${m} min`;
export const el = (etiqueta, clase, texto) => { const d = document.createElement(etiqueta); if (clase) d.className = clase; if (texto !== undefined) d.textContent = texto; return d; };

// Alarma compartida por Estudio y Agenda: 3 pitidos (WebAudio) + notificación del sistema.
let audio = null;
export function desbloquearAudio() { try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); if (audio.resume) audio.resume(); } catch (e) {} }
export function sonar(msg) {
  try {
    audio = audio || new (window.AudioContext || window.webkitAudioContext)();
    [0, .4, .8].forEach(t => {
      const o = audio.createOscillator(), g = audio.createGain(); o.frequency.value = 880;
      o.connect(g); g.connect(audio.destination); const t0 = audio.currentTime + t;
      g.gain.setValueAtTime(.0001, t0); g.gain.exponentialRampToValueAtTime(.3, t0 + .02); g.gain.exponentialRampToValueAtTime(.0001, t0 + .3);
      o.start(t0); o.stop(t0 + .32);
    });
  } catch (e) {}
  try { if ('Notification' in window && Notification.permission === 'granted') new Notification('CENIT', { body: msg }); } catch (e) {}
}
export function pedirPermisoNotificaciones() {
  if ('Notification' in window && Notification.permission === 'default') Notification.requestPermission();
}
