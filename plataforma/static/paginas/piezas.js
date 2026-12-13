// Piezas de pantalla que usan varias páginas: cabeceras, indicadores, selector de cursos y tarjetas con códigos.
import { barra, campo, descargar, fechaCorta, h, porAnio, seleccion, tarjeta } from '../base.js';

export const cabeceraPagina = (titulo, ...acciones) => h('div', { class: 'barra-pagina' }, h('h2', {}, titulo), h('div', { class: 'acciones' }, ...acciones));

export const kpi = (valor, texto, clase = '') => h('div', { class: 'tarjeta kpi ' + clase }, h('b', {}, String(valor)), h('span', {}, texto));

export const migas = (...partes) => h('nav', { class: 'migas', 'aria-label': 'Ubicación' },
  partes.flatMap((p, i) => [i ? ' › ' : '', p.href ? h('a', { href: p.href }, p.texto) : p.texto]));

// Cursos agrupados por año con una casilla para elegir todo el año. Devuelve { nodo, elegidos(), poner(ids), alCambiar(fn) }.
export function selectorCursos(cursos, { elegidos = [], vacio = 'Todavía no hay cursos. Creá los cursos en «Cursos y divisiones».' } = {}) {
  const oyentes = [];
  const cajas = [];
  const avisar = () => oyentes.forEach((f) => f());
  const grupos = porAnio(cursos).map((g) => {
    const propias = g.cursos.map((c) => {
      const i = h('input', { type: 'checkbox', value: String(c.id), checked: elegidos.includes(c.id) });
      i.addEventListener('change', () => { actualizarAnio(); avisar(); });
      cajas.push(i);
      return h('label', {}, i, c.nombre);
    });
    const todo = h('input', { type: 'checkbox', 'aria-label': `Elegir todo ${g.titulo}` });
    const actualizarAnio = () => {
      const ci = propias.map((l) => l.querySelector('input'));
      todo.checked = ci.every((x) => x.checked);
      todo.indeterminate = !todo.checked && ci.some((x) => x.checked);
    };
    todo.addEventListener('change', () => { propias.forEach((l) => { l.querySelector('input').checked = todo.checked; }); avisar(); });
    actualizarAnio();
    return h('div', { class: 'grupo-anio' }, h('h4', {}, h('label', { class: 'casilla', style: 'margin:0' }, todo, g.titulo)), h('div', { class: 'seleccion-cursos' }, propias));
  });
  const nodo = h('div', {}, cursos.length ? grupos : h('p', { class: 'vacio' }, vacio));
  return {
    nodo,
    elegidos: () => cajas.filter((c) => c.checked).map((c) => Number(c.value)),
    poner: (ids) => { cajas.forEach((c) => { c.checked = ids.includes(Number(c.value)); c.dispatchEvent(new Event('change')); }); },
    alCambiar: (f) => oyentes.push(f)
  };
}

const escapar = (t) => String(t ?? '');

// Tarjetas imprimibles: una por persona, con su DNI y su código. El texto se arma con nodos, nunca con HTML.
export function imprimirTarjetas(filas, institucion) {
  const zona = document.getElementById('impresion');
  zona.replaceChildren(...filas.map(([dni, apellido, nombre, codigo, curso]) => h('div', { class: 'tarjeta-codigo' },
    h('h3', {}, institucion || 'Materias Pendientes'),
    h('div', {}, `${escapar(apellido)} ${escapar(nombre)}`.trim()),
    curso ? h('div', {}, 'Curso: ' + escapar(curso)) : null,
    h('div', {}, 'DNI: ' + escapar(dni)),
    h('div', { style: 'margin-top:6px' }, 'Tu código para registrarte:'),
    h('div', { class: 'mono' }, escapar(codigo)),
    h('div', { style: 'margin-top:6px;font-size:10pt' }, 'Entrá a la plataforma, tocá «Registrarme» y escribí tu DNI y este código. Es de un solo uso.'))));
  setTimeout(() => window.print(), 50);
}

export function descargarCodigos(filas) {
  const celda = (t) => `"${String(t ?? '').replace(/"/g, '""')}"`;
  const lineas = [['DNI', 'Apellido', 'Nombre', 'Código', 'Curso'].map(celda).join(';'), ...filas.map((f) => f.map(celda).join(';'))];
  descargar('codigos_de_activacion.csv', '﻿' + lineas.join('\r\n'));
}

export const aviso_ = (a) => h('li', {}, h('small', {}, fechaCorta(a.fecha), ' · '), a.texto);

// Opciones con título y explicación (régimen de períodos, criterio de recuperación…). lista: [{clave, titulo, ayuda}]
export function opcionesRadio(nombre, lista, valor) {
  return h('div', { class: 'opciones' }, lista.map((o) => h('label', { class: 'opcion' },
    h('input', { type: 'radio', name: nombre, value: o.clave, checked: o.clave === valor }),
    h('div', {}, h('b', {}, o.titulo), o.ayuda ? h('small', {}, o.ayuda) : null))));
}

export function filaBarra(texto, valor, total, detalle) {
  return h('div', { class: 'fila-barra' }, h('span', {}, texto), barra(valor, total), h('b', {}, detalle ?? String(valor)));
}

const INSTANCIAS = { DIC: 'Diciembre', FEB: 'Febrero/marzo' };

// Resumen de estadísticas de una institución (lo usan el director y el Owner).
export function resumenEstadisticas(r) {
  const barras = (items, vacioTexto) => items.length
    ? items.map((i) => filaBarra(i.nombre, i.alumnos, Math.max(...items.map((x) => x.alumnos)))) : [h('p', { class: 'suave' }, vacioTexto)];
  const rec = Object.entries(r.recuperaciones || {});
  return h('div', {},
    h('div', { class: 'cuadricula' }, kpi(r.alumnos, 'Alumnos'), kpi(r.con_pendientes, 'Con materias pendientes'), kpi(r.con_previas, 'Con materias previas'), kpi(r.adeudadas, 'Materias adeudadas')),
    h('div', { class: 'cuadricula ancha' },
      tarjeta(h('h3', {}, 'Alumnos que adeudan, por año'), ...barras(r.por_anio, 'Nadie adeuda materias con estos filtros.')),
      tarjeta(h('h3', {}, 'Alumnos que adeudan, por curso'), ...barras(r.por_curso, 'Nadie adeuda materias con estos filtros.')),
      tarjeta(h('h3', {}, 'Materias con más alumnos que adeudan'), ...barras(r.por_materia, 'No hay materias adeudadas con estos filtros.')),
      tarjeta(h('h3', {}, 'Recuperaciones'), ...(rec.some(([, v]) => v.rindieron)
        ? [h('p', { class: 'suave' }, 'Aprobaron sobre los que rindieron.'), ...rec.map(([k, v]) => filaBarra(INSTANCIAS[k] || k, v.aprobaron, v.rindieron, `${v.aprobaron}/${v.rindieron}`))]
        : [h('p', { class: 'suave' }, 'Todavía no se cargaron notas de recuperación.')])),
      tarjeta(h('h3', {}, 'Planillas de notas cargadas'), ...(r.planillas.length
        ? r.planillas.map((p) => filaBarra(p.etiqueta, p.cargadas, p.total, `${p.cargadas}/${p.total}`)) : [h('p', { class: 'suave' }, 'No hay cursos creados.')]))));
}


export const PROVINCIAS = ['Ciudad Autónoma de Buenos Aires', 'Buenos Aires', 'Catamarca', 'Chaco', 'Chubut', 'Córdoba', 'Corrientes', 'Entre Ríos', 'Formosa', 'Jujuy',
  'La Pampa', 'La Rioja', 'Mendoza', 'Misiones', 'Neuquén', 'Río Negro', 'Salta', 'San Juan', 'San Luis', 'Santa Cruz', 'Santa Fe', 'Santiago del Estero',
  'Tierra del Fuego', 'Tucumán'];

// Datos generales de una institución (los usan el alta del Owner, su edición y la configuración del director).
export function camposDatos(v = {}) {
  return h('div', { class: 'fila-campos' },
    campo('Localidad', h('input', { type: 'text', name: 'localidad', value: v.localidad || '', autocomplete: 'off' })),
    campo('Provincia', seleccion('provincia', [['', 'Elegí una provincia'], ...PROVINCIAS.map((p) => [p, p])], v.provincia || '')),
    campo('Modalidad', h('input', { type: 'text', name: 'modalidad', value: v.modalidad || '', placeholder: 'Por ejemplo: Común, Técnica, Artística', autocomplete: 'off' })),
    campo('Contacto de la institución', h('input', { type: 'text', name: 'contacto', value: v.contacto || '', placeholder: 'Un correo o un teléfono', autocomplete: 'off' })));
}

export const radiosRegimen = (opciones, valor) => opcionesRadio('regimen', opciones.regimenes.map((r) => ({ clave: r.clave, titulo: r.titulo, ayuda: r.ayuda })), valor);
export const radiosModo = (opciones, valor) => opcionesRadio('modo', opciones.modos, valor);
export const radiosInstancias = (opciones, valor) => opcionesRadio('instancias', opciones.instancias, valor);

export function camposNotas(v = {}) {
  return h('div', { class: 'fila-campos' },
    campo('Nota mínima para aprobar', h('input', { type: 'number', name: 'minima', min: 1, max: 10, step: '0.5', value: v.minima ?? 6, required: true }), 'De 1 a 10.'),
    campo('Nota mínima en recuperaciones (opcional)', h('input', { type: 'number', name: 'minima_rec', min: 0, max: 10, step: '0.5', value: v.minima_rec ?? '', placeholder: 'Igual que la mínima' }),
      'Dejala vacía si en las recuperaciones se aprueba con la misma nota.'));
}

export function camposDominio(v = {}) {
  return [campo('Dominio de correo de la escuela (opcional)', h('input', { type: 'text', name: 'dominio', value: v.dominio || '', placeholder: 'escuela.edu.ar', autocomplete: 'off' }),
      'Sirve para reconocer los correos de la escuela. No es un dato secreto.'),
    h('label', { class: 'casilla' }, h('input', { type: 'checkbox', name: 'exigir_dominio', checked: !!v.exigir_dominio }),
      h('span', {}, 'Exigir ese dominio al registrarse', h('br'), h('small', {}, 'Solo se aceptan correos que terminen en ese dominio. Puede dejar afuera a quienes usan un correo personal.')))];
}
