// notebook.js — puente asistido con Gemini Notebook (sin API para cuentas personales):
// copiar la pregunta → pegar la respuesta → guardarla como nota de estudio o traerla al chat.
import { $, acciones, api, estado, guardar, leer } from './core.js';

const aviso = t => { $('#nbaviso').textContent = t; };

function profundizar(curso) {
  $('#nbq').value = `Estoy estudiando «${curso}». Con base en las fuentes: 1) explícame los 5 conceptos clave, con un ejemplo corto en Python cada uno; 2) 3 errores comunes; 3) cómo lo aplicaría en un proyecto FastAPI pequeño; 4) 5 preguntas de repaso, sin respuesta.`;
  $('#nbtitulo').value = curso.replace(/\s*\([^)]*\)\s*$/, '') + ' — conceptos clave';
  $('#nbcurso').value = curso; aviso(''); acciones.verModo('vNotebook');
}

export function iniciarNotebook() {
  acciones.profundizar = profundizar;
  $('#nburl').value = leer('nburl', '');
  $('#nbcopiar').onclick = async () => {
    const q = $('#nbq').value.trim(), url = $('#nburl').value.trim();
    if (!q) { aviso('Escribe primero la pregunta.'); return; }
    const texto = q + '\n\nResponde en español, cita las fuentes y termina con 2 a 4 opciones numeradas, una por línea, con el formato "1) texto".';
    try { await navigator.clipboard.writeText(texto); aviso('✓ Pregunta copiada. Pégala en Notebook (Ctrl+V) y trae la respuesta.'); }
    catch (e) { aviso('No pude copiar automáticamente: selecciona la pregunta y cópiala tú.'); }
    if (/^https:\/\/[^\s]+$/.test(url)) { guardar('nburl', url); window.open(url, '_blank', 'noopener'); }
    else if (url) $('#nbaviso').textContent += ' (La URL debe empezar con https://)';
  };
  $('#nbtraer').onclick = () => {
    const q = $('#nbq').value.trim(), r = $('#nbr').value.trim();
    if (!r) { aviso('Pega primero la respuesta de Notebook.'); return; }
    estado.historia.push({ role: 'user', content: '[Notebook] ' + (q || 'pregunta') });
    estado.historia.push({ role: 'assistant', content: r, fuentes: [{ nombre: 'Gemini Notebook', ruta: 'puente manual' }] });
    guardar('historia', estado.historia.slice(-40));
    $('#nbq').value = ''; $('#nbr').value = ''; aviso('');
    acciones.pintarHistoria(); acciones.verModo('vCenit');
  };
  $('#nbguardar').onclick = async () => {
    const contenido = $('#nbr').value.trim(), titulo = $('#nbtitulo').value.trim(), curso = $('#nbcurso').value.trim();
    if (!contenido) { aviso('Pega primero la respuesta de Notebook.'); return; }
    if (!titulo) { aviso('Ponle un título a la nota.'); $('#nbtitulo').focus(); return; }
    try {
      const j = await api('/estudio/notas/nueva', { body: { titulo, curso, contenido } });
      aviso('✓ Guardada en ' + j.ruta + ' y enlazada desde plan-estudio.'); $('#nbr').value = ''; acciones.cargarEstudio();
    } catch (e) { aviso('No se pudo guardar: ' + e.message); }
  };
}
