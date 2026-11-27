// main.js — punto de entrada: inicia cada módulo y maneja las vistas del panel central.
import { acciones, guardar, leer, $ } from './core.js';
import { iniciarAgenda } from './agenda.js';
import { iniciarAnalisis } from './analisis.js';
import { iniciarChat } from './chat.js';
import { iniciarConsola } from './consola.js';
import { iniciarEstudio } from './estudio.js';
import { iniciarHistorial } from './historial.js';
import { iniciarNotebook } from './notebook.js';
import { iniciarPaneles } from './paneles.js';

const FOCO = { vCenit: '#texto', vConsole: '#ctexto', vNotebook: '#nbq', vEstudio: '#bIniciar', vAgenda: '#agTitulo', vHistorial: '#hBuscar' };

function verModo(id) {
  if (!document.getElementById(id)) id = 'vCenit';
  document.querySelectorAll('.vista').forEach(v => v.classList.toggle('on', v.id === id));
  document.querySelectorAll('#modos button').forEach(b => b.classList.toggle('on', b.dataset.v === id));
  guardar('modo', id);
  if (FOCO[id]) $(FOCO[id]).focus();
  if (id === 'vEstudio') acciones.cargarEstudio();
  if (id === 'vAgenda') acciones.cargarAgenda();
  if (id === 'vHistorial') acciones.cargarHistorial();
}

acciones.verModo = verModo;
iniciarPaneles();
iniciarChat();
iniciarAnalisis();
iniciarConsola();
iniciarEstudio();
iniciarNotebook();
iniciarAgenda();
iniciarHistorial();
document.querySelectorAll('#modos button').forEach(b => b.onclick = () => verModo(b.dataset.v));
verModo(leer('modo', 'vCenit'));
