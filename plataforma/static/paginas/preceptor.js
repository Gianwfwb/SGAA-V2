// Pantallas del preceptor: inicio, cursos (fijados y otros), carga de planillas de notas y registro de cambios.
import { boton, conCarga, descargar, etiquetaPlanilla, fechaCorta, get, h, icono, pestanas, plural, porAnio, put, seccion, tabla, tarjeta, toast, vacio } from '../base.js';
import { cabeceraPagina, kpi, migas } from './piezas.js';
import { cargadorPlanilla, panelPlanillas, periodosCargables } from './planillas.js';
import { matrizEstados, tablaAdeudadas } from './academico.js';

// «Mis cursos» son los que el preceptor fijó; «Otros cursos» son todos los demás, agrupados por año. Fijar es una preferencia: no limita permisos.
export const menu = async () => {
  const cursos = await get('/api/cursos');
  const enlace = (c) => ({ ruta: `/curso/${c.id}`, texto: c.nombre });
  const fijados = cursos.filter((c) => c.fijado).map(enlace);
  const otros = porAnio(cursos.filter((c) => !c.fijado)).map((g) => ({ texto: g.titulo, hijos: g.cursos.map(enlace) }));
  const hijos = !cursos.length
    ? [{ nota: 'La escuela todavía no tiene cursos. La dirección los crea en «Cursos y divisiones».' }]
    : [...(fijados.length ? fijados : [{ nota: 'Todavía no fijaste ningún curso. Entrá a uno y tocá «Fijar este curso».' }]),
      ...(otros.length ? [{ texto: 'Otros cursos', hijos: otros }] : [])];
  return [
    { ruta: '/inicio', texto: 'Inicio', icono: 'inicio' },
    { texto: 'Mis cursos', icono: 'curso', abierto: true, hijos },
    { ruta: '/planillas', texto: 'Planillas de notas', icono: 'planilla' },
    { ruta: '/cambios', texto: 'Registro de cambios', icono: 'registro' },
    { ruta: '/notificaciones', texto: 'Notificaciones', icono: 'campana' },
    { ruta: '/perfil', texto: 'Mi perfil', icono: 'perfil' }
  ];
};

export const rutas = [
  { patron: '/inicio', titulo: 'Inicio', vista: (c) => vistaInicio(c) },
  { patron: '/curso/:id', titulo: 'Curso', vista: (c) => vistaCurso(c) },
  { patron: '/planillas', titulo: 'Planillas de notas', vista: (c) => vistaPlanillas(c) }
];

// ---------- Inicio ----------
async function vistaInicio(ctx) {
  const inst = ctx.yo.inst;
  const periodos = periodosCargables(inst);
  const [cursos, adeudadas, avisos, ...paneles] = await Promise.all([
    get('/api/cursos'), get('/api/adeudadas'), get('/api/avisos'),
    ...periodos.map(([p]) => get(`/api/planillas/panel?periodo=${encodeURIComponent(p)}`))]);
  const mios = cursos.filter((c) => c.fijado);
  const seguidos = mios.length ? mios : cursos;
  const ids = new Set(seguidos.map((c) => c.id));
  const etiquetas = Object.fromEntries(periodos);
  // Solo lo que requiere atención: vencidas, incompletas y las que tienen fecha límite y todavía no se cargaron.
  const orden = { vencida: 0, incompleta: 1, pendiente: 2 };
  const porCargar = paneles.flatMap((filas, i) => filas.map((f) => ({ ...f, periodo: periodos[i][0] })))
    .filter((f) => ids.has(f.curso_id) && (f.estado === 'vencida' || f.estado === 'incompleta' || (f.estado === 'pendiente' && f.limite)))
    .sort((a, b) => orden[a.estado] - orden[b.estado] || String(a.limite).localeCompare(String(b.limite)));
  const deuda = new Set(adeudadas.filter((a) => ids.has(a.curso_id)).map((a) => a.alumno_id));
  return [
    h('div', { class: 'cuadricula' },
      kpi(seguidos.length, mios.length ? 'Cursos fijados' : 'Cursos de la escuela', 'marca-azul'),
      kpi(porCargar.filter((f) => f.estado === 'vencida').length, 'Planillas vencidas'),
      kpi(porCargar.filter((f) => f.estado === 'incompleta').length, 'Planillas incompletas'),
      kpi(deuda.size, 'Alumnos con materias adeudadas')),
    h('div', { class: 'acciones', style: 'margin-bottom:18px' }, h('a', { class: 'boton', href: '#/planillas' }, icono('planilla', 'chico'), 'Cargar una planilla de notas')),
    tarjeta(h('h2', {}, 'Planillas por cargar'),
      mios.length ? null : h('p', { class: 'suave' }, 'Todavía no fijaste cursos, así que se muestran los de toda la escuela. Fijá los tuyos desde la página de cada curso.'),
      porCargar.length ? tabla([
        { t: 'Curso', c: (f) => h('a', { href: `#/curso/${f.curso_id}` }, f.curso) },
        { t: 'Período', c: (f) => etiquetas[f.periodo] || f.periodo },
        { t: 'Estado', c: (f) => etiquetaPlanilla(f.estado) },
        { t: 'Fecha límite', c: (f) => f.limite ? fechaCorta(f.limite) : '—' },
        { t: '', acc: true, c: (f) => h('a', { class: 'boton borde chico', href: `#/planillas?curso=${f.curso_id}&periodo=${encodeURIComponent(f.periodo)}` }, 'Cargar') }
      ], porCargar) : vacio('No hay planillas vencidas ni incompletas', 'Cuando la dirección fije fechas límite, las que se acerquen o se pasen aparecen acá.')),
    tarjeta(h('h2', {}, 'Novedades'),
      avisos.length ? [h('ul', { class: 'lista-simple' }, avisos.slice(0, 6).map((a) => h('li', {}, h('small', { class: 'suave' }, fechaCorta(a.fecha) + ' · '), a.texto))),
        h('a', { href: '#/notificaciones' }, 'Ver todas las notificaciones')] : h('p', { class: 'suave' }, 'No tenés novedades sin leer.'))
  ];
}

// ---------- Curso ----------
async function vistaCurso(ctx) {
  const id = Number(ctx.params.id);
  const [datos, cursos] = await Promise.all([get(`/api/cursos/${id}/alumnos`), get('/api/cursos')]);
  const nombre = datos.curso.nombre;
  ctx.titulo(`Curso ${nombre}`);
  let fijado = !!cursos.find((c) => c.id === id)?.fijado;
  const botonFijar = h('button', { type: 'button', class: 'boton borde' });
  const pintarBoton = () => botonFijar.replaceChildren(icono('estrella', 'chico'), fijado ? 'Quitar de mis cursos' : 'Fijar este curso');
  pintarBoton();
  botonFijar.addEventListener('click', conCarga(botonFijar, async () => {
    const r = await put(`/api/cursos/${id}/fijar`);
    fijado = r.fijado;
    pintarBoton();
    toast(fijado ? `Fijaste ${nombre}. Lo ves arriba en «Mis cursos».` : `Quitaste ${nombre} de «Mis cursos».`);
    await ctx.recargarMenu();
  }));

  const actuales = new Set(datos.alumnos.map((a) => a.id));
  const todas = await get('/api/adeudadas');
  const deMisAlumnos = todas.filter((a) => actuales.has(a.alumno_id));
  return [
    migas({ texto: 'Inicio', href: '#/inicio' }, { texto: nombre }),
    cabeceraPagina(`${plural(datos.alumnos.length, 'alumno', 'alumnos')} · ${plural(datos.materias.length, 'materia', 'materias')}`, botonFijar),
    h('div', { class: 'cuadricula' },
      kpi(datos.alumnos.length, 'Alumnos', 'marca-azul'), kpi(datos.materias.length, 'Materias'),
      kpi(new Set(deMisAlumnos.map((a) => a.alumno_id)).size, 'Alumnos con materias adeudadas'),
      kpi(datos.alumnos.filter((a) => a.sin_activar).length, 'Alumnos que todavía no crearon su cuenta')),
    pestanas([
      { titulo: 'Alumnos', cuenta: datos.alumnos.length, contenido: () => matrizEstados(datos, { mostrarDni: true }) },
      { titulo: 'Materias adeudadas', cuenta: deMisAlumnos.length || null, contenido: () => adeudadasDeAlumnos(ctx, actuales) },
      { titulo: 'Planillas de notas', contenido: () => planillasDelCurso(ctx, id, nombre) }
    ])
  ];
}

// Materias que adeudan los alumnos que hoy están en el curso (incluye las previas de años anteriores).
async function adeudadasDeAlumnos(ctx, actuales) {
  const zona = h('div', {});
  async function pintar() {
    const filas = (await get('/api/adeudadas')).filter((a) => actuales.has(a.alumno_id));
    zona.replaceChildren(
      h('p', { class: 'suave' }, 'Incluye las materias previas de años anteriores. Cuando un alumno rinde, cargá la nota del examen y su estado se actualiza solo.'),
      tablaAdeudadas(ctx, filas, { alCargar: pintar, vacioTexto: 'Ningún alumno de este curso adeuda materias por ahora.' }));
  }
  await pintar();
  return zona;
}

async function planillasDelCurso(ctx, id, nombre) {
  const periodos = periodosCargables(ctx.yo.inst);
  const paneles = await Promise.all(periodos.map(([p]) => get(`/api/planillas/panel?periodo=${encodeURIComponent(p)}`)));
  const filas = periodos.map(([p, etiqueta], i) => ({ p, etiqueta, ...(paneles[i].find((f) => f.curso_id === id) || { estado: 'pendiente' }) }));
  return [
    tabla([
      { t: 'Período', c: (f) => f.etiqueta },
      { t: 'Estado', c: (f) => etiquetaPlanilla(f.estado) },
      { t: 'Fecha límite', c: (f) => f.limite ? fechaCorta(f.limite) : 'Sin plazo' },
      { t: 'Cargada el', c: (f) => f.cargada_el ? fechaCorta(f.cargada_el) : '—' },
      { t: '', acc: true, c: (f) => h('a', { class: 'boton borde chico', href: `#/planillas?curso=${id}&periodo=${encodeURIComponent(f.p)}` }, f.estado === 'cargada' ? 'Volver a cargar' : 'Cargar') }
    ], filas),
    h('div', { class: 'acciones', style: 'margin-top:12px' }, boton('Descargar la planilla vacía de este curso', async () => {
      const r = await get(`/api/planillas/modelo/${id}`);
      descargar(`planilla_${nombre.replace(/[^\p{L}\p{N}]+/gu, '_')}.csv`, '﻿' + r.csv);
    }, 'borde'))
  ];
}

// ---------- Planillas de notas ----------
async function vistaPlanillas(ctx) {
  const cursos = await get('/api/cursos');
  const periodo = ctx.q.get('periodo') || '';
  const zonaPanel = h('div', {});
  let panel = null;
  const abrir = async () => {
    panel = await panelPlanillas(ctx, {
      elegir: true, periodo, soloMios: true,
      accion: (f, p) => h('a', { class: 'boton borde chico', href: `#/planillas?curso=${f.curso_id}&periodo=${encodeURIComponent(p)}` }, f.estado === 'cargada' ? 'Volver a cargar' : 'Cargar')
    });
    zonaPanel.replaceChildren(panel);
  };
  await abrir();
  const cargador = cargadorPlanilla(ctx, cursos, { curso: ctx.q.get('curso') || '', periodo, alGuardar: (r, p) => panel.recargar(p) });
  return [
    seccion('Cargar una planilla de notas', [cargador.nodo], { abierta: true, nota: 'Excel, CSV, foto o PDF' }),
    h('h2', {}, 'Estado de las planillas'),
    zonaPanel
  ];
}
