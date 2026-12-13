// Pantallas del profesor: inicio, una página independiente por materia y curso, materiales de estudio, revisión de notas y calendario.
import { aviso, boton, campo, confirmar, dialogo, etiqueta, etiquetaEstado, fechaCorta, forma, get, h, pestanas, plural, porAnio, put, seccion, seleccion, tabla, tarjeta, toast } from '../base.js';
import { kpi, migas, opcionesRadio } from './piezas.js';
import { consultasDe, dialogoExamen, fmtNota, listaEvaluaciones, materialesDe, ordenCodigos, panelEvaluaciones, sinMateriasAviso } from './academico.js';

const nota = fmtNota;
const FUENTES = { planilla: 'Planilla del preceptor', profesor: 'Cargada por el profesor', examen: 'Examen de recuperación' };

// Una entrada por cada materia que dicta, con el curso: «Matemática — 4.º 9.ª».
const materiasDe = (cursos) => cursos.flatMap((k) => k.materias.map((m) => ({ ...m, curso: k.nombre, curso_id: k.id, anio: k.anio })));

export const menu = async () => {
  const entradas = materiasDe(await get('/api/mis-cursos')).map((m) => ({ ruta: `/materia/${m.id}`, texto: `${m.nombre} — ${m.curso}`, anio: m.anio }));
  const hijos = entradas.length <= 8 ? entradas : porAnio(entradas.map((e) => ({ ...e, id: e.ruta }))).map((g) => ({ texto: g.titulo, hijos: g.cursos }));
  return [
    { ruta: '/inicio', texto: 'Inicio', icono: 'inicio' },
    { texto: 'Mis cursos', icono: 'curso', abierto: true, hijos, vacio: 'Todavía no tenés materias asignadas. La dirección te las asigna.' },
    { ruta: '/materiales', texto: 'Materiales de estudio', icono: 'libro' },
    { ruta: '/revision', texto: 'Revisión de notas', icono: 'planilla' },
    { ruta: '/calendario', texto: 'Calendario', icono: 'calendario' },
    { ruta: '/perfil', texto: 'Mi perfil', icono: 'perfil' }
  ];
};

export const rutas = [
  { patron: '/inicio', titulo: 'Inicio', vista: (c) => vistaInicio(c) },
  { patron: '/materia/:id', titulo: 'Materia', vista: (c) => vistaMateria(c) },
  { patron: '/materiales', titulo: 'Materiales de estudio', vista: (c) => vistaMateriales(c) },
  { patron: '/revision', titulo: 'Revisión de notas', vista: (c) => vistaRevision(c) },
  { patron: '/calendario', titulo: 'Calendario', vista: (c) => vistaCalendario(c) }
];

// ---------- Inicio ----------
async function vistaInicio(ctx) {
  const [cursos, evaluaciones, avisos] = await Promise.all([get('/api/mis-cursos'), get('/api/calendario'), get('/api/avisos')]);
  const materias = materiasDe(cursos);
  if (!materias.length) return sinMateriasAviso();
  const suma = (campoNombre) => materias.reduce((n, m) => n + m[campoNombre], 0);
  return [
    h('div', { class: 'cuadricula' },
      kpi(materias.length, 'Materias que dictás', 'marca-azul'), kpi(suma('pendientes'), 'Alumnos pendientes de recuperación'),
      kpi(suma('previas'), 'Alumnos con la materia previa'), kpi(evaluaciones.length, 'Próximas evaluaciones')),
    h('h2', {}, 'Mis cursos'),
    h('div', { class: 'cuadricula ancha' }, materias.map((m) => tarjeta(
      h('div', { class: 'tarjeta-curso' }, h('h3', {}, m.nombre), h('div', { class: 'suave' }, `Curso ${m.curso}`),
        h('div', { class: 'fila-estado' }, etiqueta(plural(m.pendientes, 'pendiente', 'pendientes'), m.pendientes ? 'pendiente' : 'neutra'),
          etiqueta(plural(m.previas, 'previa', 'previas'), m.previas ? 'previa' : 'neutra'), m.sin_datos ? etiqueta(`${m.sin_datos} sin datos`, 'sin_datos') : null),
        h('a', { class: 'boton borde chico', style: 'align-self:flex-start', href: `#/materia/${m.id}` }, 'Abrir la materia'))))),
    h('div', { class: 'cuadricula ancha' },
      tarjeta(h('h3', {}, 'Próximas evaluaciones'), listaEvaluaciones(evaluaciones.slice(0, 3), { vacioTitulo: 'No programaste evaluaciones', vacioTexto: 'Podés hacerlo desde el calendario.' }),
        h('a', { href: '#/calendario' }, 'Ir al calendario')),
      tarjeta(h('h3', {}, 'Novedades'), avisos.length ? [h('ul', { class: 'lista-simple' }, avisos.slice(0, 6).map((a) => h('li', {}, h('small', { class: 'suave' }, fechaCorta(a.fecha) + ' · '), a.texto))),
        h('a', { href: '#/notificaciones' }, 'Ver todas las notificaciones')] : h('p', { class: 'suave' }, 'No tenés novedades sin leer.')))
  ];
}

// ---------- Una materia de un curso ----------
async function vistaMateria(ctx) {
  const mid = Number(ctx.params.id);
  const inst = ctx.yo.inst;
  const cursos = await get('/api/mis-cursos');
  const m = materiasDe(cursos).find((x) => x.id === mid);
  if (!m) throw new Error('Esa materia no figura entre las que dictás.');
  ctx.titulo(`${m.nombre} — ${m.curso}`);
  const cargarAlumnos = async () => (await get(`/api/materias/${mid}/alumnos`)).filter((a) => a.activo);
  const kpis = h('div', { class: 'cuadricula' });
  async function actualizarKpis() {
    const a = await cargarAlumnos();
    const n = (e) => a.filter((x) => x.estado === e).length;
    kpis.replaceChildren(kpi(a.filter((x) => x.actual).length, 'Alumnos en el curso', 'marca-azul'), kpi(n('pendiente'), 'Pendientes de recuperación'), kpi(n('previa'), 'Con la materia previa'), kpi(n('sin_datos'), 'Sin datos todavía'));
  }
  await actualizarKpis();

  return [
    migas({ texto: 'Inicio', href: '#/inicio' }, { texto: `${m.nombre} — ${m.curso}` }),
    kpis,
    pestanas([
      { titulo: 'Alumnos', contenido: () => pestanaAlumnos(ctx, cargarAlumnos) },
      { titulo: 'Alumnos pendientes', contenido: () => pestanaPendientes(ctx, m, cargarAlumnos, actualizarKpis) },
      { titulo: 'Materias y períodos adeudados', contenido: () => pestanaPeriodos(ctx, cargarAlumnos) },
      { titulo: 'Materiales', contenido: () => materialesDe(mid, { editable: true }) },
      { titulo: 'Consultas', contenido: () => consultasDe(ctx, mid, { comoProfesor: true }) },
      { titulo: 'Evaluaciones', contenido: () => panelEvaluaciones(ctx, [{ id: mid, nombre: m.nombre, curso: m.curso }], { materiaId: mid }) },
      { titulo: 'Información académica', contenido: () => pestanaInformacion(ctx, m, cargarAlumnos, actualizarKpis) }
    ])
  ];
}

async function dialogoHistorial(ctx, a) {
  const inst = ctx.yo.inst;
  const codigos = ordenCodigos(inst).filter((c) => c in a.notas);
  await dialogo({
    titulo: `Historial de ${a.nombre}`, ancho: true,
    cuerpo: h('div', {},
      h('p', {}, 'Estado actual: ', etiquetaEstado(a.estado), a.adeudados.length ? ` · Adeuda: ${a.adeudados.map((p) => inst.etiquetas[p] || p).join(', ')}` : '',
        a.sin_nota.length ? ` · Sin nota: ${a.sin_nota.map((p) => inst.etiquetas[p] || p).join(', ')}` : ''),
      tabla([
        { t: 'Período o instancia', c: (c) => inst.etiquetas[c] || c },
        { t: 'Nota', num: true, c: (c) => nota(a.notas[c]) },
        { t: 'Cargada por', c: (c) => FUENTES[a.fuentes[c]] || a.fuentes[c] || '—' }
      ], codigos, { vacio: 'Todavía no hay notas cargadas para este alumno.' })),
    acciones: [{ texto: 'Cerrar', clase: 'borde', valor: true }]
  });
}

async function pestanaAlumnos(ctx, cargarAlumnos) {
  const filas = (await cargarAlumnos()).filter((a) => a.actual);
  const zona = h('div', {});
  const buscador = h('input', { type: 'search', placeholder: 'Buscar por nombre', 'aria-label': 'Buscar un alumno' });
  const pintar = () => {
    const q = buscador.value.trim().toLowerCase();
    const vistas = filas.filter((a) => a.nombre.toLowerCase().includes(q));
    zona.replaceChildren(tabla([
      { t: 'Alumno', c: (a) => a.nombre },
      { t: 'Estado', c: (a) => etiquetaEstado(a.estado) },
      { t: 'Promedio', num: true, c: (a) => a.promedio === null ? '—' : nota(Math.round(a.promedio * 100) / 100) },
      { t: '', acc: true, c: (a) => boton('Ver historial', () => dialogoHistorial(ctx, a), 'borde chico') }
    ], vistas, { vacio: filas.length ? 'Ningún alumno coincide con la búsqueda.' : 'Este curso todavía no tiene alumnos.' }));
  };
  buscador.addEventListener('input', pintar);
  pintar();
  return [h('div', { class: 'filtros' }, campo('Buscar', buscador)), zona];
}

async function pestanaPendientes(ctx, m, cargarAlumnos, alCambiar) {
  const inst = ctx.yo.inst;
  const zona = h('div', {});
  async function pintar() {
    const filas = (await cargarAlumnos()).filter((a) => a.estado === 'pendiente' || a.estado === 'previa');
    zona.replaceChildren(
      h('p', { class: 'suave' }, 'Alumnos que adeudan tu materia, incluso los que ya pasaron de curso. Cuando rinden, cargá la nota del examen y su estado se actualiza solo.'),
      tabla([
        { t: 'Alumno', c: (a) => h('span', {}, a.nombre, a.actual ? null : h('small', { class: 'bloque' }, 'Ya no está en este curso')) },
        { t: 'Estado', c: (a) => etiquetaEstado(a.estado) },
        { t: 'Adeuda', c: (a) => a.adeudados.map((p) => inst.etiquetas[p] || p).join(', ') || '—' },
        { t: 'Recuperaciones', c: (a) => ordenCodigos(inst).filter((c) => c in a.notas && !inst.periodos.includes(c)).map((c) => `${inst.etiquetas[c] || c}: ${nota(a.notas[c])}`).join(' · ') || 'Todavía no rindió' },
        { t: '', acc: true, c: (a) => boton('Cargar nota de examen', async () => {
          if (await dialogoExamen(inst, { alumno_id: a.alumno_id, alumno: a.nombre, materia_id: m.id, materia: `${m.nombre} (${m.curso})` })) { await pintar(); await alCambiar(); }
        }, 'borde chico') }
      ], filas, { vacio: 'Ningún alumno adeuda tu materia por ahora.' }));
  }
  await pintar();
  return zona;
}

async function pestanaPeriodos(ctx, cargarAlumnos) {
  const inst = ctx.yo.inst;
  const todos = await cargarAlumnos();
  const casilla = h('input', { type: 'checkbox' });
  const zona = h('div', {});
  const celda = (a, p) => {
    if (!(p in a.notas)) return h('span', { class: 'suave' }, 'Sin nota');
    const baja = a.notas[p] < inst.minima;
    return h('span', { class: baja ? 'nota-baja' : '' }, nota(a.notas[p]), 'R' + p in a.notas ? h('small', { class: 'bloque' }, `Recuperó: ${nota(a.notas['R' + p])}`) : null);
  };
  const pintar = () => {
    const filas = todos.filter((a) => !casilla.checked || a.estado === 'pendiente' || a.estado === 'previa');
    zona.replaceChildren(tabla([
      { t: 'Alumno', c: (a) => h('span', {}, a.nombre, a.actual ? null : h('small', { class: 'bloque' }, 'Ya no está en este curso')) },
      ...inst.periodos.map((p) => ({ t: inst.etiquetas[p] || p, num: true, c: (a) => celda(a, p) })),
      { t: 'Períodos que adeuda', c: (a) => a.adeudados.map((p) => inst.etiquetas[p] || p).join(', ') || '—' },
      { t: 'Estado', c: (a) => etiquetaEstado(a.estado) }
    ], filas, { vacio: casilla.checked ? 'Nadie adeuda períodos de tu materia.' : 'Todavía no hay alumnos con notas.' }));
  };
  casilla.addEventListener('change', pintar);
  pintar();
  return [
    h('p', { class: 'suave' }, `Notas por período. En rojo, las menores a ${nota(inst.minima)}. Una nota que falta no cuenta como desaprobada: el alumno queda «sin datos» hasta que llegue.`),
    h('label', { class: 'casilla' }, casilla, h('span', {}, 'Mostrar solo a quienes adeudan')), zona
  ];
}

async function pestanaInformacion(ctx, m, cargarAlumnos, alCambiar) {
  const inst = ctx.yo.inst;
  const opc = await get('/api/opciones');
  const zona = h('div', {});
  const dato = (rotulo, valor) => h('div', { class: 'campo' }, h('span', {}, rotulo), h('div', {}, valor));
  const lista = [{ clave: '', titulo: 'Usar el criterio de la escuela', ayuda: `Hoy es: ${inst.modo_titulo}.` }, ...opc.modos];

  async function pintar() {
    const [cursos, alumnos] = await Promise.all([get('/api/mis-cursos'), cargarAlumnos()]);
    const propio = materiasDe(cursos).find((x) => x.id === m.id)?.modo_propio || '';
    const n = (e) => alumnos.filter((a) => a.actual && a.estado === e).length;
    zona.replaceChildren(
      tarjeta(h('h3', {}, 'Reglas de la escuela'), h('div', { class: 'fila-campos' },
        dato('Períodos del año', inst.periodos.map((p) => inst.etiquetas[p] || p).join(', ')),
        dato('Nota mínima para aprobar', nota(inst.minima)),
        dato('Nota mínima en recuperaciones', nota(inst.minima_rec)),
        dato('Instancias de recuperación', inst.instancias.map((p) => inst.etiquetas[p] || p).join(', ') + ' y mesa de previa'),
        dato('Criterio de la escuela', inst.modo_titulo)), h('p', { class: 'suave' }, inst.modo_ayuda)),
      tarjeta(h('h3', {}, 'Situación del curso en tu materia'), h('div', { class: 'fila-estado' },
        etiqueta(plural(n('aprobada'), 'aprobada', 'aprobadas'), 'aprobada'), etiqueta(plural(n('pendiente'), 'pendiente', 'pendientes'), 'pendiente'),
        etiqueta(plural(n('previa'), 'previa', 'previas'), 'previa'), etiqueta(`${n('sin_datos')} sin datos`, 'sin_datos'))),
      seccion('Criterio de recuperación de tu materia', [forma(async (d) => {
        if (!(await confirmar('Cambiar el criterio recalcula quién adeuda tu materia. Las notas cargadas no se tocan, pero algunos alumnos pueden pasar a pendiente, a previa o a aprobada.', { titulo: 'Cambiar el criterio', texto: 'Cambiarlo' }))) return;
        await put(`/api/materias/${m.id}/regla`, { modo: d.modo || null });
        toast('Criterio guardado. Se recalculó el estado de los alumnos.');
        await alCambiar();
        await pintar();
      }, h('p', { class: 'suave' }, 'Podés elegir un criterio propio para tu materia. Si no elegís ninguno, rige el de la escuela.'),
      opcionesRadio('modo', lista, propio), h('button', { class: 'boton', type: 'submit' }, 'Guardar el criterio'))], { abierta: false, nota: propio ? 'Criterio propio' : 'Criterio de la escuela' }));
  }
  await pintar();
  return zona;
}

// ---------- Materiales de estudio: año → división → materia → temas → materiales ----------
async function vistaMateriales(ctx) {
  const cursos = await get('/api/mis-cursos');
  const materias = materiasDe(cursos);
  if (!materias.length) return sinMateriasAviso();
  const anios = porAnio(cursos);
  const unica = materias.length === 1;
  return [
    h('p', { class: 'suave' }, 'Elegí el año, la división y la materia para ver y cargar sus temas y materiales. Los alumnos que adeudan la materia los ven dentro de ella y reciben un aviso cuando agregás uno nuevo.'),
    anios.map((g) => seccion(g.titulo, g.cursos.map((k) => seccion(k.nombre, k.materias.map((x) => seccion(x.nombre, () => materialesDe(x.id, { editable: true }), { abierta: unica, nota: 'Temas y materiales' })),
      { abierta: anios.length === 1 && g.cursos.length === 1 })), { abierta: anios.length === 1, nota: plural(g.cursos.length, 'curso', 'cursos') }))
  ];
}

// ---------- Revisión de notas ----------
async function vistaRevision(ctx) {
  const inst = ctx.yo.inst;
  const materias = materiasDe(await get('/api/mis-cursos'));
  if (!materias.length) return sinMateriasAviso();
  const inicial = materias.find((m) => m.id === Number(ctx.q.get('materia'))) ? Number(ctx.q.get('materia')) : materias[0].id;
  const selector = seleccion('materia', materias.map((m) => [m.id, `${m.nombre} — ${m.curso}`]), inicial);
  const zona = h('div', {});

  async function pintar() {
    const mid = Number(selector.value);
    const [alumnos, planillas] = await Promise.all([get(`/api/materias/${mid}/alumnos`), get(`/api/materias/${mid}/planillas`)]);
    const filas = alumnos.filter((a) => a.activo && a.actual);
    const entradas = [];   // casillas que escribió el profesor: { alumno_id, periodo, input }
    const celda = (a, p) => {
      if (p in a.notas) return h('span', {}, nota(a.notas[p]), h('small', { class: 'bloque' }, FUENTES[a.fuentes[p]] || ''));
      if (planillas[p]) return h('span', { class: 'suave', title: 'La planilla de este período ya llegó completa' }, 'Sin nota');
      const i = h('input', { type: 'number', min: 1, max: 10, step: '0.5', class: 'celda', placeholder: 'Falta', 'aria-label': `${a.nombre}, ${inst.etiquetas[p] || p}` });
      entradas.push({ alumno_id: a.alumno_id, periodo: p, input: i });
      return i;
    };
    // La tabla se arma primero: al armarla se van creando las casillas, y el botón de guardar depende de cuántas haya.
    const tablaNotas = tabla([
      { t: 'Alumno', c: (a) => a.nombre },
      ...inst.periodos.map((p) => ({ t: h('span', {}, inst.etiquetas[p] || p, h('small', { class: 'bloque' }, planillas[p] ? 'Planilla recibida' : 'Planilla pendiente')), c: (a) => celda(a, p) })),
      { t: 'Estado', c: (a) => etiquetaEstado(a.estado) }
    ], filas, { vacio: 'Este curso todavía no tiene alumnos.' });
    const guardar = boton('Guardar las notas que escribí', async () => {
      const porPeriodo = {};
      for (const { alumno_id, periodo, input } of entradas) {
        const v = input.value.trim().replace(',', '.');
        if (!v) continue;
        const x = Number(v);
        if (!x || x < 1 || x > 10) throw new Error('Las notas van de 1 a 10. Revisá las casillas.');
        (porPeriodo[periodo] ||= {})[alumno_id] = x;
      }
      const periodos = Object.keys(porPeriodo);
      if (!periodos.length) throw new Error('Todavía no escribiste ninguna nota.');
      let guardadas = 0; const fallas = [];
      for (const p of periodos) {
        try { guardadas += (await put(`/api/materias/${mid}/notas`, { periodo: p, notas: porPeriodo[p] })).guardadas; } catch (err) { fallas.push(`${inst.etiquetas[p] || p}: ${err.message}`); }
      }
      if (guardadas) toast(guardadas === 1 ? 'Se guardó 1 nota.' : `Se guardaron ${guardadas} notas.`);
      if (fallas.length) toast(fallas.join(' '), 'error');
      await pintar();
    }, '', { disabled: !entradas.length });
    zona.replaceChildren(
      aviso('', h('p', {}, 'Acá ves las notas de tu materia que ya llegaron, y de dónde salió cada una. Si falta una y la planilla de ese período todavía no llegó completa, la podés escribir vos. Las notas ya cargadas no se pueden pisar: si ves un error, avisale al preceptor.')),
      tablaNotas,
      entradas.length ? h('div', { class: 'acciones', style: 'margin-top:12px' }, guardar) : filas.length ? h('p', { class: 'suave' }, 'No falta ninguna nota que puedas cargar.') : null);
  }
  selector.addEventListener('change', () => pintar().catch((e) => zona.replaceChildren(h('div', { class: 'error' }, e.message))));
  await pintar();
  return [h('div', { class: 'tarjeta' }, h('div', { class: 'filtros' }, campo('Materia', selector)), zona)];
}

// ---------- Calendario ----------
async function vistaCalendario(ctx) {
  const materias = materiasDe(await get('/api/mis-cursos'));
  if (!materias.length) return sinMateriasAviso();
  return [h('div', { class: 'tarjeta' }, await panelEvaluaciones(ctx, materias.map((m) => ({ id: m.id, nombre: m.nombre, curso: m.curso }))))];
}
