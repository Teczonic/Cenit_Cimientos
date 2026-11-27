// analisis.js — Lupa (📊 Modo análisis): peso por párrafo → línea → palabra en 10 grupos, ✕ para
// quitar, clic derecho para corregir (calibración), Recalcular y Aceptar prompt. Sirve al chat y a la Console.
import { $, acciones, api, el, estado, guardar, leer } from './core.js';

let lp = null;   // {prompt, texto, destino, arbol, items, fuera:Set, desbloq:Set, abiertos:Set, palabras:Set, motor, calibrado}
let ultimoTexto = '';
const modo = { chat: leer('analisis', false), consola: leer('analisisC', false) };
const grupoDe = p => Math.min(10, Math.floor(Math.max(0, p) * 10) + 1);
const colorG = g => `rgba(124,156,255,${(0.05 + g * 0.065).toFixed(3)})`;
const bordeG = g => g <= 3 ? '#f87171' : g <= 6 ? 'var(--warn)' : 'var(--ok)';
const estadoLupa = t => { $('#lmotor').textContent = t; };
const lpTokens = a => { if (a) $('#ltok').textContent = `≈ ${a.antes.toLocaleString('es')} → ${a.despues.toLocaleString('es')} tokens` + (a.antes ? ` (−${Math.round((1 - a.despues / a.antes) * 100)} %)` : ''); };
const caja = destino => destino === 'consola' ? $('#ctexto') : $('#texto');

async function llamar(ruta, cuerpo) {
  // Mientras Laya arranca o analiza, muestra su estado real.
  const sondeo = setInterval(async () => { try { const e = await api('/analisis/laya'); if (e.instalado) estadoLupa('Laya: ' + e.estado); } catch (_) {} }, 1000);
  try { return await api(ruta, { body: cuerpo }); } finally { clearInterval(sondeo); }
}

export async function abrirLupa(texto, destino = 'chat') {
  const vista = destino === 'consola' ? $('#vConsole') : $('#vCenit');
  vista.insertBefore($('#lupa'), vista.querySelector('.entrada'));
  $('#lupa').classList.add('on'); $('#lq').textContent = '«' + texto + '»' + (destino === 'consola' ? ' · Console → Antigravity' : '');
  $('#lcuerpo').innerHTML = '<div class="lnota">Armando el prompt…</div>'; $('#lcalidad').innerHTML = ''; estadoLupa('armando…');
  try {
    const a = destino === 'consola'
      ? await llamar('/analisis/prompt/armar-consola', acciones.cuerpoConsola(texto))
      : await llamar('/analisis/prompt/armar', { mensajes: [...estado.historia.map(({ role, content }) => ({ role, content })), { role: 'user', content: texto }], energia: estado.energia, xertify: estado.xertify });
    lp = { prompt: a.prompt, texto, destino, arbol: a.arbol, items: {}, fuera: new Set(), desbloq: new Set(), abiertos: new Set(), palabras: new Set(), motor: '', calibrado: false };
    lpTokens({ antes: a.tokens, despues: a.tokens });
    pintarCalidad(a.calidad);
    await analizarNivel('parrafo');
  } catch (e) { $('#lcuerpo').innerHTML = ''; $('#lcuerpo').appendChild(el('div', 'cl-err', '⚠ ' + e.message)); estadoLupa('error'); }
}

// Calidad del mensaje según spec-prompt: ✓/✗ por criterio y «✎ Completar» con plantillas de lo que falta.
function pintarCalidad(q) {
  const c = $('#lcalidad'); c.innerHTML = ''; if (!q) return;
  c.appendChild(el('b', '', `Tu mensaje: ${q.porcentaje} % de spec-prompt`));
  q.checks.forEach(k => { const s = el('span', 'q ' + (k.ok ? 'si' : 'no'), (k.ok ? '✓ ' : '✗ ') + k.nombre); s.title = k.ok ? 'Presente' : k.plantilla; c.appendChild(s); });
  const faltan = q.checks.filter(k => !k.ok);
  if (!faltan.length) return;
  const b = el('button', 'btn mini', `✎ Completar (${faltan.length})`);
  b.title = 'Vuelve a la caja de texto con plantillas de lo que falta.';
  b.onclick = () => {
    if (!lp) return;
    const destino = lp.destino, texto = lp.texto + '\n' + faltan.map(k => k.plantilla).join('\n');
    cerrar(); const t = caja(destino); t.value = texto; t.dispatchEvent(new Event('input')); t.focus();
    t.setSelectionRange(ultimoTexto.length + 1, texto.length);
  };
  c.appendChild(b);
}

function cerrar() { $('#lupa').classList.remove('on'); cerrarMenu(); ultimoTexto = lp ? lp.texto : ''; lp = null; }

async function analizarNivel(nivel, padre) {
  estadoLupa({ parrafo: 'analizando párrafos…', linea: 'analizando líneas…', palabra: 'analizando palabras…' }[nivel]);
  const r = await llamar('/analisis/prompt/analizar', { prompt: lp.prompt, nivel, padre: padre || null, excluir: [...lp.fuera] });
  r.items.forEach(it => lp.items[it.id] = it);
  lp.motor = r.motor; if (nivel === 'parrafo') lp.calibrado = r.calibrado;
  estadoLupa(`motor: ${r.motor}${r.decisor.instalado ? ' · Laya ' + r.decisor.estado : ''}`);
  $('#lcal').textContent = lp.calibrado ? `calibrado ✓ · ${r.correcciones} correcciones` : `sin calibrar · ${r.correcciones}/${r.min_calibrar} correcciones (clic derecho para corregir)`;
  lpTokens(r.ahorro); pintar();
}

function fila(frag, nivel, candado) {
  const it = lp.items[frag.id] || { p: 0, grupo: 1 };
  const d = el('div', 'lf'); d.dataset.id = frag.id;
  const fuera = lp.fuera.has(frag.id);
  d.classList.toggle('fuera', fuera); d.classList.toggle('cand', it.p < 0.30 && !fuera);
  d.classList.toggle('abierto', lp.abiertos.has(frag.id) || lp.palabras.has(frag.id));
  d.style.background = colorG(it.grupo); d.style.borderLeftColor = bordeG(it.grupo);
  const x = el('button', 'lx', fuera ? '↺' : '✕'); x.title = fuera ? 'Restaurar' : 'Quitar del prompt';
  x.onclick = ev => { ev.stopPropagation(); alternarFuera(frag.id, candado); };
  d.append(el('span', 'lg', `G${it.grupo} · ${Math.round(it.p * 100)} %`), el('span', 'lt', frag.texto),
    el('span', 'lmark', (candado && !lp.desbloq.has(frag.id) ? '🔒' : '') + (it.corregido ? ' ✎' : '')), x);
  d.onclick = () => {
    const [abiertos, siguiente] = nivel === 'parrafo' ? [lp.abiertos, 'linea'] : [lp.palabras, 'palabra'];
    if (nivel === 'palabra') return;
    if (abiertos.has(frag.id)) { abiertos.delete(frag.id); pintar(); }
    else { abiertos.add(frag.id); analizarNivel(siguiente, frag.id).catch(e => estadoLupa('⚠ ' + e.message)); }
  };
  d.oncontextmenu = ev => { ev.preventDefault(); menu(ev, frag, candado); };
  return d;
}

function pintar() {
  const c = $('#lcuerpo'), y = c.scrollTop; c.innerHTML = '';
  lp.arbol.forEach(b => {
    c.appendChild(el('h5', '', b.nombre));
    b.parrafos.forEach(p => {
      c.appendChild(fila(p, 'parrafo', p.candado));
      if (!(lp.abiertos.has(p.id) && p.lineas.some(l => lp.items[l.id]))) return;
      const cl = el('div', 'llineas');
      p.lineas.forEach(l => {
        cl.appendChild(fila(l, 'linea', p.candado));
        if (!lp.palabras.has(l.id)) return;
        const w = el('div', 'lpal');
        Object.values(lp.items).filter(it => it.id.startsWith(l.id + '.') && it.id.split('.').length === 4)
          .sort((a, z) => +a.id.split('.')[3] - +z.id.split('.')[3])
          .forEach(it => { const s = el('span', '', it.texto); s.title = `G${it.grupo} · ${Math.round(it.p * 100)} %`; s.style.background = colorG(it.grupo); w.appendChild(s); });
        cl.appendChild(w);
      });
      c.appendChild(cl);
    });
  });
  c.scrollTop = y;
}

function alternarFuera(id, candado) {
  if (lp.fuera.has(id)) lp.fuera.delete(id);
  else {
    if (candado && !lp.desbloq.has(id.split('.').slice(0, 2).join('.'))) { estadoLupa('🔒 Tiene reglas de seguridad: clic derecho → Desbloquear'); return; }
    lp.fuera.add(id);
  }
  api('/analisis/prompt/analizar', { body: { prompt: lp.prompt, nivel: 'parrafo', excluir: [...lp.fuera] } }).then(j => lpTokens(j.ahorro)).catch(() => {});
  pintar();
}

function menu(ev, frag, candado) {
  const m = $('#lmenu'), it = lp.items[frag.id] || { p: 0 };
  m.innerHTML = '';
  const gr = el('div', 'gr');
  for (let g = 1; g <= 10; g++) { const b = el('button', '', 'G' + g); b.style.background = colorG(g); b.onclick = () => corregir(frag, (g - 0.5) / 10); gr.appendChild(b); }
  const f = el('div', 'fila'), inp = document.createElement('input'), ok = el('button', 'btn mini', 'Guardar %');
  inp.type = 'number'; inp.min = 0; inp.max = 100; inp.placeholder = '%';
  ok.onclick = () => { const v = Number(inp.value); if (inp.value !== '' && v >= 0 && v <= 100) corregir(frag, v / 100); };
  inp.onkeydown = e => { if (e.key === 'Enter') ok.click(); };
  f.append(inp, ok);
  m.append(el('div', 'lnota', `Peso según ${lp.motor}: ${Math.round(it.p * 100)} % (G${grupoDe(it.p)}). ¿Cuál es el real para ti?`), gr, f);
  const alt = (txt, fn) => { const b = el('button', 'alt', txt); b.onclick = () => { cerrarMenu(); fn(); }; m.appendChild(b); };
  alt(lp.fuera.has(frag.id) ? '↺ Restaurar en el prompt' : '✕ Quitar del prompt', () => alternarFuera(frag.id, candado));
  const pid = frag.id.split('.').slice(0, 2).join('.');
  if (candado && !lp.desbloq.has(pid)) alt('🔓 Desbloquear (reglas de seguridad)', () => { lp.desbloq.add(pid); pintar(); });
  m.style.display = 'block';
  m.style.left = Math.min(ev.clientX, innerWidth - 250) + 'px'; m.style.top = Math.min(ev.clientY, innerHeight - m.offsetHeight - 10) + 'px';
  inp.focus();
}
const cerrarMenu = () => { $('#lmenu').style.display = 'none'; };

async function corregir(frag, p) {
  cerrarMenu();
  const it = lp.items[frag.id] || { crudo: 0 };
  try {
    const j = await llamar('/analisis/prompt/corregir', { prompt: lp.prompt, id: frag.id, motor: lp.motor || 'reglas', crudo: it.crudo || 0, p });
    lp.items[frag.id] = Object.assign({}, it, { p, grupo: grupoDe(p), corregido: true });
    $('#lcal').textContent = j.faltan_para_calibrar ? `sin calibrar · ${j.correcciones}/${j.correcciones + j.faltan_para_calibrar} correcciones` : `calibrado ✓ · ${j.correcciones} correcciones`;
    pintar();
  } catch (e) { estadoLupa('⚠ ' + e.message); }
}

function boton(id, clave, destino) {
  const pintarB = () => { const b = $(id); b.classList.toggle('on', modo[destino]); b.textContent = '📊 Modo análisis: ' + (modo[destino] ? 'encendido' : 'apagado'); };
  $(id).onclick = () => { modo[destino] = !modo[destino]; guardar(clave, modo[destino]); pintarB(); caja(destino).focus(); };
  pintarB();
}

// Selector de motor (auto | Reglas | Laya). La elección se guarda en este navegador y se reaplica al abrir.
async function cambiarMotor(motor, recalcular) {
  try {
    const e = await api('/analisis/motor', { method: 'PUT', body: { motor } });
    guardar('decisor', motor); $('#lmotorSel').value = motor;
    estadoLupa(`motor: ${e.relevancia}` + (e.relevancia === 'laya' ? ' · se enciende al analizar (~22 s la primera vez)' : ''));
    if (recalcular && lp) $('#lrecalc').click();
  } catch (e) { estadoLupa('⚠ ' + e.message); $('#lmotorSel').value = leer('decisor', 'auto'); }
}

export function iniciarAnalisis() {
  acciones.abrirLupa = abrirLupa;
  $('#lmotorSel').value = leer('decisor', 'auto');
  $('#lmotorSel').onchange = () => cambiarMotor($('#lmotorSel').value, true);
  if (leer('decisor', 'auto') !== 'auto') cambiarMotor(leer('decisor', 'auto'), false);
  acciones.analisisChat = () => modo.chat;
  acciones.analisisConsola = () => modo.consola;
  boton('#bAnalisis', 'analisis', 'chat');
  boton('#cAnalisis', 'analisisC', 'consola');
  $('#lescala').innerHTML = Array.from({ length: 10 }, (_, i) => `<span style="background:${colorG(i + 1)}">G${i + 1}</span>`).join('');
  document.addEventListener('click', e => { if (!e.target.closest('#lmenu')) cerrarMenu(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') cerrarMenu(); });
  $('#lrecalc').onclick = async () => {
    if (!lp) return;
    const abiertos = [...lp.abiertos], palabras = [...lp.palabras];
    try {
      await analizarNivel('parrafo');
      for (const id of abiertos) await analizarNivel('linea', id);
      for (const id of palabras) await analizarNivel('palabra', id);
    } catch (e) { estadoLupa('⚠ ' + e.message); }
  };
  $('#lcancel').onclick = () => {
    if (!lp) return;
    const t = caja(lp.destino), texto = lp.texto;
    cerrar(); t.value = texto; t.dispatchEvent(new Event('input')); t.focus();
  };
  $('#lacept').onclick = () => {
    if (!lp) return;
    const aceptado = { prompt: lp.prompt, excluir: [...lp.fuera], desbloquear: [...lp.desbloq] }, texto = lp.texto, destino = lp.destino;
    cerrar();
    (destino === 'consola' ? acciones.cEnviar : acciones.enviar)(texto, aceptado);
  };
}
