// historial.js — conversaciones guardadas (chat y Console): buscar, revisar, copiar, continuar y borrar.
import { $, acciones, api, botonCopiar, el, estado, md } from './core.js';

let seleccion = null;
let espera = null;
let turno = 0;   // cada búsqueda lleva su número: una respuesta vieja que llega tarde no pisa a la nueva
const fecha = iso => new Date(iso).toLocaleString('es', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
const aviso = t => { $('#hAviso').textContent = t; };

async function cargarLista() {
  const q = $('#hBuscar').value.trim(), tipo = $('#hTipo').value;
  const params = new URLSearchParams(); if (q) params.set('q', q); if (tipo) params.set('tipo', tipo);
  const mio = ++turno;
  let lista = [];
  try { lista = await api('/conversaciones?' + params.toString()); } catch (e) { aviso('⚠ ' + e.message); return; }
  if (mio !== turno) return;
  const ul = $('#hLista'); ul.innerHTML = '';
  if (!lista.length) { ul.innerHTML = `<li class="sub">${q ? 'Nada coincide con «' + q.replace(/</g, '&lt;') + '».' : 'Aún no hay conversaciones guardadas.'}</li>`; return; }
  lista.forEach(c => {
    const li = el('li', c.id === seleccion ? 'on' : ''); li.dataset.id = c.id;
    const actual = c.id === estado.conversacion ? ' · en curso' : '';
    li.append(el('b', '', c.titulo), el('small', 'sub', `${c.tipo === 'consola' ? '>_ Console' : '◎ Chat'} · ${c.n} mensajes · ${fecha(c.actualizada)}${actual}`));
    li.onclick = () => abrir(c.id);
    ul.appendChild(li);
  });
}

async function abrir(id) {
  seleccion = id;
  let conv;
  try { conv = await api('/conversaciones/' + id); } catch (e) { aviso('⚠ ' + e.message); return; }
  document.querySelectorAll('#hLista li').forEach(li => li.classList.toggle('on', li.dataset.id === id));
  const d = $('#hDetalle'); d.innerHTML = '';
  const cab = el('div', 'h-cab');
  const seguir = el('button', 'btn ok', conv.tipo === 'consola' ? '>_ Continuar en la Console' : '◎ Continuar en el chat');
  seguir.onclick = () => conv.tipo === 'consola' ? acciones.abrirHiloConsola(conv) : acciones.abrirConversacion(conv);
  const todo = botonCopiar(() => conv.mensajes.map(m => `${m.rol === 'user' ? 'Moshe' : 'CENIT'}:\n${m.contenido}`).join('\n\n---\n\n'), '📋 Copiar todo');
  const borrar = el('button', 'btn', '🗑 Borrar');
  borrar.onclick = async () => {
    if (!confirm(`¿Borrar «${conv.titulo}»? No se puede deshacer.`)) return;
    try {
      await api('/conversaciones/' + conv.id, { method: 'DELETE' });
      if (estado.conversacion === conv.id) acciones.nuevaConversacion();
      seleccion = null; d.innerHTML = '<p class="sub">Conversación borrada.</p>'; cargarLista();
    } catch (e) { aviso('⚠ ' + e.message); }
  };
  cab.append(el('h4', '', conv.titulo), el('div', 'sp'), seguir, todo, borrar);
  d.appendChild(cab);
  d.appendChild(el('small', 'sub', `Creada ${fecha(conv.creada)} · última actividad ${fecha(conv.actualizada)}`));
  conv.mensajes.forEach(m => {
    const b = el('div', 'h-msg ' + (m.rol === 'user' ? 'u' : 'a'));
    const cuerpo = el('div', 'md'); cuerpo.innerHTML = md(m.contenido);
    b.append(el('small', 'sub', (m.rol === 'user' ? 'Moshe' : 'CENIT') + ' · ' + fecha(m.creado)), cuerpo);
    if (m.rol === 'assistant') { const barra = el('div', 'msg-acciones'); barra.appendChild(botonCopiar(() => m.contenido)); b.appendChild(barra); }
    d.appendChild(b);
  });
}

export function iniciarHistorial() {
  acciones.cargarHistorial = cargarLista;
  acciones.historialCambio = () => { if (document.getElementById('vHistorial').classList.contains('on')) cargarLista(); };
  $('#hBuscar').oninput = () => { clearTimeout(espera); espera = setTimeout(cargarLista, 250); };
  $('#hTipo').onchange = cargarLista;
}
