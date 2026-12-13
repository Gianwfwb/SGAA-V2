// Arranque de la aplicación: sesión, menú lateral según el rol, rutas y encabezado.
import { api, cargando, get, h, icono, post, toast } from './base.js';
import { mostrarAcceso } from './sesion.js';
import * as comun from './paginas/comun.js';

const MODULOS = { owner: './paginas/owner.js', admin: './paginas/admin.js', preceptor: './paginas/preceptor.js', profesor: './paginas/profesor.js', alumno: './paginas/alumno.js' };
const INICIO = { owner: '/panel' };
const raiz = document.getElementById('app');

let yo = null;
let rutas = [];
let turno = 0;
let tituloPagina = null;
let ctx = null;
let pidiendoAcceso = false;

const rutaActual = () => {
  const [ruta, texto = ''] = location.hash.replace(/^#/, '').split('?');
  return { ruta: ruta || '/', q: new URLSearchParams(texto) };
};

function emparejar(patron, ruta) {
  const a = patron.split('/').filter(Boolean), b = ruta.split('/').filter(Boolean);
  if (a.length !== b.length) return null;
  const params = {};
  for (let i = 0; i < a.length; i++) {
    if (a[i].startsWith(':')) params[a[i].slice(1)] = decodeURIComponent(b[i]);
    else if (a[i] !== b[i]) return null;
  }
  return params;
}

// ---------- Acceso y salida ----------
async function pantallaAcceso(mensaje = '') {
  yo = null; ctx = null; turno++;
  document.title = 'Materias Pendientes';
  await mostrarAcceso(raiz, { mensaje, alIngresar: async () => { location.hash = ''; await arrancar(); } });
}

async function cerrarSesion() {
  try { await post('/api/logout', {}, { sinSesion: true }); } catch { /* si no hay conexión igual se vuelve al ingreso */ }
  history.replaceState(null, '', location.pathname);
  await pantallaAcceso('Cerraste la sesión.');
}

document.addEventListener('sesion-vencida', () => {
  if (pidiendoAcceso || !yo) return;
  pidiendoAcceso = true;
  pantallaAcceso('Tu sesión venció. Iniciá sesión de nuevo.').finally(() => { pidiendoAcceso = false; });
});

// ---------- Menú lateral ----------
function enlaceMenu(e) {
  return h('a', { href: '#' + e.ruta, dataset: { ruta: e.ruta } }, e.icono ? icono(e.icono) : null, h('span', {}, e.texto), e.cuenta ? h('span', { class: 'cuenta', style: 'margin-left:auto' }, e.cuenta) : null);
}

function construirMenu(entradas, anidado = false) {
  const nodos = [];
  for (const e of entradas) {
    if (e.titulo) nodos.push(h('div', { class: 'menu-titulo' }, e.titulo));
    else if (e.nota) nodos.push(h('div', { class: 'nada' }, e.nota));
    else if (e.hijos) {
      nodos.push(h('details', { open: !!e.abierto }, h('summary', {}, e.icono ? icono(e.icono) : null, h('span', {}, e.texto)),
        e.hijos.length ? h('div', { class: 'sub' }, construirMenu(e.hijos, true)) : h('div', { class: 'sub' }, h('div', { class: 'nada' }, e.vacio || 'Todavía no hay nada acá.'))));
    } else nodos.push(enlaceMenu(e));
  }
  return nodos;
}

function marcarActivo() {
  const { ruta } = rutaActual();
  const menu = document.querySelector('.lateral .menu');
  if (!menu) return;
  let mejor = null;
  for (const a of menu.querySelectorAll('a')) {
    a.classList.remove('activo');
    const r = a.dataset.ruta;
    if (r && (ruta === r || ruta.startsWith(r + '/')) && (!mejor || r.length > mejor.dataset.ruta.length)) mejor = a;
  }
  if (mejor) {
    mejor.classList.add('activo');
    for (let d = mejor.closest('details'); d; d = d.parentElement && d.parentElement.closest('details')) d.open = true;
  }
}

async function pintarMenu() {
  const modulo = await import(MODULOS[yo.rol]);
  const entradas = await modulo.menu(ctx);
  const menu = document.querySelector('.lateral .menu');
  if (!menu) return;
  const abiertos = new Set([...menu.querySelectorAll('details[open] > summary')].map((s) => s.textContent.trim()));
  menu.replaceChildren(...construirMenu(entradas));
  for (const d of menu.querySelectorAll('details')) if (abiertos.has(d.querySelector('summary').textContent.trim())) d.open = true;
  marcarActivo();
}

// ---------- Estructura de la página ----------
const iniciales = (nombre) => nombre.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join('');
const ROTULO = { owner: 'Owner', admin: 'Director', profesor: 'Profesor', preceptor: 'Preceptor', alumno: 'Alumno' };

function estructura() {
  const inst = yo.inst;
  const velo = h('div', { class: 'velo', onclick: () => cerrarLateral() });
  const lateral = h('aside', { class: 'lateral', id: 'lateral' },
    h('div', { class: 'marca' },
      h('img', { src: inst && inst.logo ? '/api/logo?v=' + Date.now() : '/static/icono.svg', alt: '' }),
      h('div', {}, h('strong', {}, inst ? inst.nombre : 'Materias Pendientes'), h('span', {}, ROTULO[yo.rol] + (yo.curso ? ' · ' + yo.curso : '')))),
    h('nav', { class: 'menu', 'aria-label': 'Menú principal' }),
    h('div', { class: 'pie-lateral' }, `Versión ${yo.version}`));
  lateral.addEventListener('click', (e) => { if (e.target.closest('a')) cerrarLateral(); });

  const campana = h('a', { class: 'icono-boton campana', href: '#/notificaciones', 'aria-label': 'Notificaciones', title: 'Notificaciones' }, icono('campana'), h('span', { class: 'num', hidden: true, id: 'cuenta-avisos' }));
  const desplegable = h('div', { class: 'desplegable', hidden: true },
    h('a', { href: '#/perfil' }, icono('perfil', 'chico'), 'Mi perfil'),
    h('button', { type: 'button', onclick: cerrarSesion }, icono('salir', 'chico'), 'Cerrar sesión'));
  const boton = h('button', { type: 'button', 'aria-haspopup': 'true', 'aria-expanded': 'false', onclick: () => alternarMenuUsuario() },
    h('span', { class: 'avatar' }, iniciales(yo.nombre)), h('span', { class: 'nombre' }, yo.nombre), h('span', { 'aria-hidden': 'true' }, '▾'));
  function alternarMenuUsuario(abrir) {
    const mostrar = abrir === undefined ? desplegable.hidden : abrir;
    desplegable.hidden = !mostrar;
    boton.setAttribute('aria-expanded', String(mostrar));
  }
  desplegable.addEventListener('click', () => alternarMenuUsuario(false));
  document.addEventListener('click', (e) => { if (!e.target.closest('.usuario-menu')) alternarMenuUsuario(false); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') alternarMenuUsuario(false); });

  const cabecera = h('header', { class: 'cabecera' },
    h('button', { type: 'button', class: 'icono-boton hamburguesa', 'aria-label': 'Abrir el menú', onclick: () => { lateral.classList.add('abierto'); velo.classList.add('visible'); } }, icono('menu')),
    h('h1', { id: 'titulo-pagina' }, ''), campana, h('div', { class: 'usuario-menu' }, boton, desplegable));

  const principal = h('div', { class: 'principal' },
    inst && inst.demo ? h('div', { class: 'cinta-demo' }, h('b', {}, 'ESCUELA DE DEMOSTRACIÓN'), ' · Todos los datos son ficticios, podés probar sin miedo.') : null,
    cabecera, h('main', { class: 'contenido', id: 'contenido', tabindex: '-1' }));
  const app = h('div', { class: 'app' }, lateral, velo, principal);
  if (inst && inst.color) app.style.setProperty('--marca', inst.color);
  raiz.replaceChildren(app);

  function cerrarLateral() { lateral.classList.remove('abierto'); velo.classList.remove('visible'); }
}

async function refrescarAvisos() {
  try {
    const n = (await get('/api/avisos')).length;
    const c = document.getElementById('cuenta-avisos');
    if (c) { c.textContent = n > 99 ? '99+' : String(n); c.hidden = n === 0; }
  } catch { /* el aviso es secundario */ }
}

// ---------- Rutas ----------
async function mostrar() {
  if (!yo) return;
  const { ruta, q } = rutaActual();
  let def = null, params = null;
  for (const r of rutas) { params = emparejar(r.patron, ruta); if (params) { def = r; break; } }
  if (!def) { location.replace('#' + (INICIO[yo.rol] || '/inicio')); return; }
  const mio = ++turno;
  tituloPagina = document.getElementById('titulo-pagina');
  const contenido = document.getElementById('contenido');
  const poner = (t) => { tituloPagina.textContent = t; document.title = `${t} · Materias Pendientes`; };
  poner(def.titulo);
  contenido.replaceChildren(cargando());
  contenido.removeAttribute('data-listo');
  marcarActivo();
  try {
    const nodo = await def.vista({ ...ctx, params, q, titulo: (t) => { if (mio === turno) poner(t); }, vigente: () => mio === turno });
    if (mio !== turno) return;
    contenido.replaceChildren(...[].concat(nodo));
  } catch (e) {
    if (mio !== turno) return;
    contenido.replaceChildren(h('div', { class: 'error', role: 'alert' }, e.message || 'No se pudo cargar esta pantalla.'));
  }
  contenido.dataset.listo = ruta;  // marca que la pantalla terminó de cargarse (lo usan las pruebas automáticas)
  contenido.scrollTop = 0;
  window.scrollTo(0, 0);
  refrescarAvisos();
}

window.addEventListener('hashchange', mostrar);

async function arrancar() {
  try {
    yo = (await api('/api/sesion', { sinSesion: true })).yo;
  } catch (e) {
    raiz.replaceChildren(h('div', { class: 'carga-inicial' }, h('p', {}, e.message), h('button', { class: 'boton', onclick: arrancar }, 'Reintentar')));
    return;
  }
  if (!yo) return pantallaAcceso();
  const modulo = await import(MODULOS[yo.rol]);
  rutas = [...modulo.rutas, ...comun.rutas(yo)];
  ctx = {
    yo, ir: (ruta) => { location.hash = '#' + ruta; },
    irAhora: (ruta) => { if (location.hash === '#' + ruta) return mostrar(); location.hash = '#' + ruta; },
    recargarVista: () => mostrar(),
    recargarMenu: pintarMenu, refrescarAvisos,
    recargarYo: async () => { yo = await get('/api/yo'); ctx.yo = yo; estructura(); await pintarMenu(); await mostrar(); },
    cerrarSesion
  };
  estructura();
  document.getElementById('contenido').replaceChildren(cargando());  // mientras llega el menú, la pantalla no queda en blanco
  await pintarMenu();
  const { ruta } = rutaActual();
  if (ruta === '/' || ruta === '/registro') location.replace('#' + (INICIO[yo.rol] || '/inicio'));
  else await mostrar();
}

arrancar();
