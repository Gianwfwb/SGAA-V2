// Ayudas comunes de la interfaz: construir elementos, llamar al servidor, diálogos, tablas y fechas.
const NS_SVG = 'http://www.w3.org/2000/svg';

// Quita lo que no se puede mostrar (null, undefined, false) y aplana listas, para que nunca aparezca la palabra «null» en pantalla.
export const limpiar = (nodos) => [nodos].flat(Infinity).filter((n) => n !== null && n !== undefined && n !== false);
for (const metodo of ['replaceChildren', 'append', 'prepend']) {
  const original = Element.prototype[metodo];
  Element.prototype[metodo] = function (...nodos) { return original.apply(this, limpiar(nodos)); };
}

export function h(tag, props, ...hijos) {
  const el = document.createElement(tag);
  let valor;
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else if (k === 'value') valor = v;
    else if (['checked', 'selected', 'disabled', 'hidden', 'open', 'multiple', 'required', 'readOnly'].includes(k)) el[k] = v;
    else if (k === 'for') el.htmlFor = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of hijos.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c.nodeType ? c : document.createTextNode(String(c)));
  }
  if (valor !== undefined) el.value = valor;
  return el;
}

const ICONOS = {
  inicio: ['M3 11 12 3l9 8', 'M5 10v10h14V10', 'M10 20v-6h4v6'],
  panel: ['M4 4h7v7H4z', 'M13 4h7v7h-7z', 'M4 13h7v7H4z', 'M13 13h7v7h-7z'],
  escuela: ['M3 21h18', 'M5 21V9l7-5 7 5v12', 'M10 21v-6h4v6'],
  usuarios: ['M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M3 20a6 6 0 0 1 12 0', 'M16 5a3 3 0 0 1 0 6', 'M18 14a6 6 0 0 1 3 6'],
  libro: ['M5 4h10a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z', 'M5 17a3 3 0 0 1 3-3h10'],
  calendario: ['M4 6h16v14H4z', 'M4 10h16', 'M8 3v4', 'M16 3v4'],
  campana: ['M6 17h12l-1.5-2V10a4.5 4.5 0 0 0-9 0v5z', 'M10 20a2 2 0 0 0 4 0'],
  perfil: ['M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', 'M4 21a8 8 0 0 1 16 0'],
  grafico: ['M4 20V10', 'M10 20V4', 'M16 20v-8', 'M22 20H2'],
  planilla: ['M6 3h9l4 4v14H6z', 'M14 3v5h5', 'M9 13h7', 'M9 17h7'],
  registro: ['M12 8v5l3 2', 'M3 12a9 9 0 1 0 3-6.7', 'M3 4v4h4'],
  ajustes: ['M4 7h10', 'M18 7h2', 'M4 17h2', 'M10 17h10', 'M16 5v4', 'M8 15v4'],
  plug: ['M9 3v5', 'M15 3v5', 'M6 8h12v3a6 6 0 0 1-12 0z', 'M12 17v4'],
  salir: ['M10 4H5v16h5', 'M15 8l4 4-4 4', 'M9 12h10'],
  escudo: ['M12 3l8 3v6c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V6z'],
  chat: ['M4 5h16v11H9l-5 4z'],
  estrella: ['M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z'],
  mas: ['M12 5v14', 'M5 12h14'],
  menu: ['M4 7h16', 'M4 12h16', 'M4 17h16'],
  materias: ['M4 5h16v4H4z', 'M4 11h16v4H4z', 'M4 17h16v3H4z'],
  curso: ['M3 9l9-5 9 5-9 5z', 'M7 11.5V16c0 1.5 2.2 3 5 3s5-1.5 5-3v-4.5'],
  tarjeta: ['M3 6h18v12H3z', 'M3 10h18', 'M7 15h4'],
  tilde: ['M5 12.5l4.5 4.5L19 7.5'],
  punto: ['M12 12h.01']
};

export function icono(nombre, clase = '') {
  const svg = document.createElementNS(NS_SVG, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', ('ico ' + clase).trim());
  svg.setAttribute('aria-hidden', 'true');
  for (const d of ICONOS[nombre] || ICONOS.punto) {
    const p = document.createElementNS(NS_SVG, 'path');
    p.setAttribute('d', d);
    svg.append(p);
  }
  return svg;
}

// ---------- Servidor ----------
export class ErrorApi extends Error {
  constructor(mensaje, estado) { super(mensaje); this.estado = estado; }
}

export async function api(ruta, { metodo = 'GET', cuerpo, crudo = false, sinSesion = false } = {}) {
  let r;
  try {
    r = await fetch(ruta, {
      method: metodo, credentials: 'same-origin',
      headers: cuerpo !== undefined ? { 'Content-Type': 'application/json' } : {},
      body: cuerpo !== undefined ? JSON.stringify(cuerpo) : undefined
    });
  } catch {
    throw new ErrorApi('No se pudo conectar con el servidor. Revisá tu conexión e intentá de nuevo.', 0);
  }
  if (crudo && r.ok) return r;
  const datos = (r.headers.get('content-type') || '').includes('json') ? await r.json().catch(() => null) : null;
  if (!r.ok) {
    if (r.status === 401 && !sinSesion) document.dispatchEvent(new CustomEvent('sesion-vencida'));
    const d = datos && datos.detail;
    throw new ErrorApi(typeof d === 'string' ? d : 'No se pudo completar la acción. Intentá de nuevo.', r.status);
  }
  return datos;
}
export const get = (ruta) => api(ruta);
export const post = (ruta, cuerpo = {}, opc = {}) => api(ruta, { metodo: 'POST', cuerpo, ...opc });
export const put = (ruta, cuerpo = {}) => api(ruta, { metodo: 'PUT', cuerpo });
export const borrar = (ruta) => api(ruta, { metodo: 'DELETE' });
export const consulta = (ruta, params = {}) => {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== '' && v !== null && v !== undefined) q.set(k, v);
  const s = q.toString();
  return get(s ? `${ruta}?${s}` : ruta);
};

// Trae todas las páginas de una lista paginada (por ejemplo, todos los profesores, que son más de 50).
export async function todos(ruta, params = {}) {
  let filas = [];
  for (let pagina = 0; ; pagina++) {
    const r = await consulta(ruta, { ...params, pagina });
    filas = filas.concat(r.filas);
    if (filas.length >= r.total || !r.filas.length) return filas;
  }
}

// ---------- Avisos y diálogos ----------
export function toast(mensaje, tipo = 'info') {
  const t = h('div', { class: 'toast ' + (tipo === 'error' ? 'error' : '') }, mensaje);
  document.getElementById('toasts').append(t);
  setTimeout(() => t.remove(), tipo === 'error' ? 8000 : 4500);
}

export function dialogo({ titulo, cuerpo, acciones = [], ancho = false }) {
  return new Promise((resolver) => {
    const error = h('div', { class: 'error', hidden: true, role: 'alert' });
    const d = h('dialog', { class: ancho ? 'ancho' : '' },
      h('div', { class: 'dialogo-cabeza' }, h('h2', {}, titulo)),
      h('div', { class: 'dialogo-cuerpo' }, error, cuerpo),
      h('div', { class: 'dialogo-pie' }, acciones.map((a) => h('button', {
        type: 'button', class: 'boton ' + (a.clase || ''),
        onclick: async (e) => {
          const b = e.currentTarget;
          if (a.accion) {
            b.disabled = true; error.hidden = true;
            try { if ((await a.accion()) === false) { b.disabled = false; return; } }
            catch (err) { error.textContent = err.message; error.hidden = false; b.disabled = false; return; }
          }
          resolver(a.valor === undefined ? true : a.valor);
          d.close();
        }
      }, a.texto))));
    d.addEventListener('close', () => { resolver(null); d.remove(); });
    document.body.append(d);
    d.showModal();
  });
}

export async function confirmar(mensaje, { titulo = 'Confirmar', texto = 'Aceptar', peligro = false } = {}) {
  const r = await dialogo({
    titulo, cuerpo: h('p', {}, mensaje),
    acciones: [{ texto: 'Cancelar', clase: 'borde', valor: false }, { texto, clase: peligro ? 'peligro solido' : '', valor: true }]
  });
  return r === true;
}

// ---------- Estructura ----------
export function seccion(titulo, cuerpo, { abierta = false, nota = '', clase = '' } = {}) {
  const contenedor = h('div', { class: 'cuerpo' });
  const d = h('details', { class: 'sec ' + clase, open: abierta }, h('summary', {}, titulo, nota ? h('small', {}, nota) : null), contenedor);
  let hecho = false;
  const llenar = () => {
    if (hecho) return;
    hecho = true;
    if (typeof cuerpo !== 'function') { contenedor.append(...[].concat(cuerpo)); return; }
    contenedor.append(h('p', { class: 'suave' }, 'Cargando…'));
    Promise.resolve(cuerpo()).then((n) => contenedor.replaceChildren(...[].concat(n)))
      .catch((e) => contenedor.replaceChildren(h('div', { class: 'error' }, e.message)));
  };
  d.addEventListener('toggle', () => { if (d.open) llenar(); });
  if (abierta) llenar();
  return d;
}

export const tarjeta = (...hijos) => h('div', { class: 'tarjeta' }, ...hijos);
export const vacio = (titulo, texto = '') => h('div', { class: 'vacio' }, h('b', {}, titulo), texto);
export const cargando = () => h('p', { class: 'vacio' }, 'Cargando…');
export const aviso = (tipo, ...hijos) => h('div', { class: 'aviso ' + tipo, role: tipo === 'alerta' ? 'alert' : null }, ...hijos);
export const etiqueta = (texto, clase = 'neutra') => h('span', { class: 'etiqueta e-' + clase }, texto);

export function tabla(columnas, filas, { vacio: textoVacio = 'No hay nada para mostrar.', clase = '' } = {}) {
  if (!filas.length) return vacio(textoVacio);
  return h('div', { class: 'tabla-wrap' }, h('table', { class: clase },
    h('thead', {}, h('tr', {}, columnas.map((c) => h('th', { class: c.num ? 'num' : '' }, c.t)))),
    h('tbody', {}, filas.map((f) => h('tr', {}, columnas.map((c) => h('td', { class: (c.num ? 'num ' : '') + (c.acc ? 'acc' : '') }, c.c(f))))))));
}

export function pestanas(definicion, { inicial = 0, alCambiar } = {}) {
  const barra = h('div', { class: 'pestanas', role: 'tablist' });
  const panel = h('div', { class: 'panel-pestana' });
  const botones = definicion.map((d, i) => {
    const b = h('button', { type: 'button', role: 'tab', 'aria-selected': 'false' }, d.titulo, d.cuenta ? h('span', { class: 'cuenta' }, d.cuenta) : null);
    b.addEventListener('click', () => elegir(i));
    barra.append(b);
    return b;
  });
  async function elegir(i) {
    botones.forEach((b, j) => b.setAttribute('aria-selected', String(i === j)));
    panel.replaceChildren(cargando());
    try { panel.replaceChildren(...[].concat(await definicion[i].contenido())); }
    catch (e) { panel.replaceChildren(h('div', { class: 'error' }, e.message)); }
    if (alCambiar) alCambiar(i);
  }
  elegir(inicial);
  return h('div', {}, barra, panel);
}

export function pagina(info, alCambiar) {
  const desde = info.total ? info.pagina * info.por_pagina + 1 : 0;
  const hasta = Math.min(info.total, (info.pagina + 1) * info.por_pagina);
  return h('div', { class: 'pager' },
    h('span', { class: 'suave' }, `Mostrando ${desde}–${hasta} de ${info.total}`),
    h('button', { class: 'boton borde chico', type: 'button', disabled: info.pagina === 0, onclick: () => alCambiar(info.pagina - 1) }, 'Anterior'),
    h('button', { class: 'boton borde chico', type: 'button', disabled: hasta >= info.total, onclick: () => alCambiar(info.pagina + 1) }, 'Siguiente'));
}

export function barra(valor, total, negra = false) {
  return h('div', { class: 'barra' + (negra ? ' negra' : '') }, h('i', { style: `width:${total ? Math.round((valor / total) * 100) : 0}%` }));
}

// ---------- Formularios ----------
export function campo(rotulo, control, ayuda = '') {
  return h('label', { class: 'campo' }, h('span', {}, rotulo), control, ayuda ? h('small', {}, ayuda) : null);
}

export function entrada(nombre, props = {}) {
  return h('input', { type: 'text', name: nombre, autocomplete: 'off', ...props });
}

export function opciones(lista, valor) {
  // lista: [valor, texto] o { grupo, items }
  return lista.map((o) => Array.isArray(o)
    ? h('option', { value: o[0], selected: String(o[0]) === String(valor) }, o[1])
    : h('optgroup', { label: o.grupo }, o.items.map((i) => h('option', { value: i[0], selected: String(i[0]) === String(valor) }, i[1]))));
}

export function seleccion(nombre, lista, valor = '', props = {}) {
  return h('select', { name: nombre, ...props }, opciones(lista, valor));
}

export function forma(alEnviar, ...hijos) {
  const error = h('div', { class: 'error', hidden: true, role: 'alert' });
  const f = h('form', {}, error, ...hijos);
  f.addEventListener('submit', async (e) => {
    e.preventDefault();
    const boton = f.querySelector('[type=submit]');
    error.hidden = true;
    if (boton) boton.disabled = true;
    try { await alEnviar(Object.fromEntries(new FormData(f)), f); }
    catch (err) { error.textContent = err.message; error.hidden = false; error.scrollIntoView({ block: 'nearest' }); }
    finally { if (boton) boton.disabled = false; }
  });
  return f;
}

// Lee los valores de todos los campos con nombre que hay dentro de un contenedor (para los diálogos, que no son un <form>).
export function valores(contenedor) {
  const r = {};
  for (const el of contenedor.querySelectorAll('input[name],select[name],textarea[name]')) {
    if (el.type === 'radio') { if (el.checked) r[el.name] = el.value; }
    else if (el.type === 'checkbox') r[el.name] = el.checked;
    else r[el.name] = el.value;
  }
  return r;
}

export function conCarga(boton, fn) {
  return async (e) => {
    if (boton.disabled) return;
    boton.disabled = true;
    try { await fn(e); } catch (err) { toast(err.message, 'error'); } finally { boton.disabled = false; }
  };
}

export function boton(texto, fn, clase = '', props = {}) {
  const b = h('button', { type: 'button', class: 'boton ' + clase, ...props }, texto);
  if (fn) b.addEventListener('click', conCarga(b, fn));
  return b;
}

// ---------- Fechas, archivos y textos ----------
// El servidor guarda las marcas de tiempo en hora universal («2026-12-13 02:09:00» o con «Z»); las fechas sin hora («2026-12-12») ya son
// del día de Argentina. Todo lo que tiene hora se pasa a la hora de Argentina antes de mostrarse (de noche el día universal ya es otro).
const ZONA = 'America/Argentina/Buenos_Aires';
const enUTC = (s) => { const t = String(s); return /(Z|[+-]\d\d:?\d\d)$/i.test(t) ? t : t.replace(' ', 'T') + 'Z'; };
export const fechaCorta = (iso) => {
  const s = String(iso);
  if (s.length <= 10) { const [a, m, d] = s.split('-'); return `${d}/${m}/${a}`; }
  return new Intl.DateTimeFormat('es-AR', { timeZone: ZONA, day: '2-digit', month: '2-digit', year: 'numeric' }).format(new Date(enUTC(s)));
};
export const fechaHora = (iso) => new Intl.DateTimeFormat('es-AR', {
  timeZone: ZONA, day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
}).format(new Date(enUTC(iso))).replace(',', '');
export const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
export const MESES_CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
export const hoyISO = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Argentina/Buenos_Aires' }).format(new Date());

export function leerBase64(archivo) {
  return new Promise((ok, mal) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result).split(',')[1]);
    r.onerror = () => mal(new Error('No se pudo leer el archivo'));
    r.readAsDataURL(archivo);
  });
}

export async function leerTexto(archivo) {
  const b = await archivo.arrayBuffer();
  try { return new TextDecoder('utf-8', { fatal: true }).decode(b); } catch { return new TextDecoder('windows-1252').decode(b); }
}

export function descargar(nombre, contenido, tipo = 'text/csv;charset=utf-8') {
  const url = URL.createObjectURL(contenido instanceof Blob ? contenido : new Blob([contenido], { type: tipo }));
  const a = h('a', { href: url, download: nombre });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export async function copiar(texto) {
  try { await navigator.clipboard.writeText(texto); toast('Copiado.'); } catch { toast('No se pudo copiar. Seleccionalo y copialo a mano.', 'error'); }
}

export const debounce = (fn, ms = 300) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
export const natural = (a, b) => String(a).localeCompare(String(b), 'es', { numeric: true });
export const ROLES = { owner: 'Owner', admin: 'Director', profesor: 'Profesor', preceptor: 'Preceptor', alumno: 'Alumno' };
export const ESTADOS = { aprobada: 'Aprobada', pendiente: 'Pendiente', previa: 'Previa', sin_datos: 'Sin datos' };
export const etiquetaEstado = (e) => etiqueta((e === 'aprobada' ? '✓ ' : '') + (ESTADOS[e] || e), e);
export const ESTADOS_PLANILLA = { cargada: 'Cargada', incompleta: 'Incompleta', vencida: 'Vencida', pendiente: 'Sin cargar' };
export const etiquetaPlanilla = (e) => etiqueta(ESTADOS_PLANILLA[e] || e, e === 'pendiente' ? 'sin_datos' : e);
export const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;

// Agrupa cursos [{id,nombre,anio}] por año para mostrarlos ordenados.
export function porAnio(cursos) {
  const g = new Map();
  for (const c of cursos) { const k = c.anio ?? 0; if (!g.has(k)) g.set(k, []); g.get(k).push(c); }
  return [...g.entries()].sort((a, b) => (a[0] || 99) - (b[0] || 99)).map(([anio, lista]) => ({ anio, titulo: anio ? `${anio}.º año` : 'Sin año', cursos: lista }));
}
export const opcionesCursos = (cursos, inicial = []) => [...inicial, ...porAnio(cursos).map((g) => ({ grupo: g.titulo, items: g.cursos.map((c) => [c.id, c.nombre]) }))];
