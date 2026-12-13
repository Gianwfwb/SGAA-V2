// Pantallas del alumno: inicio, mis materias (pendientes y previas), asistente de estudio, calendario.
import { aviso, boton, campo, etiqueta, etiquetaEstado, fechaCorta, get, h, MESES, pestanas, plural, post, seccion, seleccion, tabla, tarjeta, vacio } from '../base.js';
import { burbuja, consultasDe, fmtNota, listaEvaluaciones, materialesDe, ordenCodigos, textoAula } from './academico.js';
import { kpi, migas } from './piezas.js';

export const menu = async () => {
  const materias = await get('/api/mis-materias');
  const deuda = materias.filter((m) => m.estado === 'pendiente' || m.estado === 'previa').length;
  return [
    { ruta: '/inicio', texto: 'Inicio', icono: 'inicio' },
    { ruta: '/materias', texto: 'Mis materias', icono: 'libro', cuenta: deuda || null },
    { ruta: '/asistente', texto: 'Asistente IA', icono: 'chat' },
    { ruta: '/calendario', texto: 'Calendario', icono: 'calendario' },
    { ruta: '/notificaciones', texto: 'Notificaciones', icono: 'campana' },
    { ruta: '/perfil', texto: 'Mi perfil', icono: 'perfil' }
  ];
};

export const rutas = [
  { patron: '/inicio', titulo: 'Inicio', vista: (c) => vistaInicio(c) },
  { patron: '/materias', titulo: 'Mis materias', vista: (c) => vistaMaterias(c) },
  { patron: '/materias/:id', titulo: 'Materia', vista: (c) => vistaMateria(c) },
  { patron: '/asistente', titulo: 'Asistente IA', vista: (c) => vistaAsistente(c) },
  { patron: '/calendario', titulo: 'Calendario', vista: (c) => vistaCalendario(c) }
];

const debe = (m) => m.estado === 'pendiente' || m.estado === 'previa';
const periodos = (inst, lista) => lista.map((p) => inst.etiquetas[p] || p).join(', ');
// «diciembre y febrero/marzo» (o solo «febrero/marzo»), según las instancias que tenga la escuela.
const instanciasEnTexto = (inst) => {
  const nombres = inst.instancias.map((c) => (inst.etiquetas[c] || c).toLowerCase());
  return nombres.length > 1 ? `${nombres.slice(0, -1).join(', ')} y ${nombres[nombres.length - 1]}` : nombres[0] || 'mesa de previas';
};

// Tarjeta de una materia que se adeuda.
function tarjetaMateria(inst, m) {
  return tarjeta(h('div', { class: 'tarjeta-curso' },
    h('div', { class: 'fila-estado' }, etiquetaEstado(m.estado)),
    h('h3', {}, m.materia),
    h('div', { class: 'suave' }, `Curso original: ${m.curso}` + (m.profesor ? ` · Profesor: ${m.profesor}` : '')),
    m.adeudados.length ? h('div', {}, h('b', {}, 'Adeudás: '), periodos(inst, m.adeudados)) : null,
    m.proxima ? h('div', {}, h('b', {}, 'Próxima evaluación: '), `${fechaCorta(m.proxima.fecha)} a las ${m.proxima.hora} h` + (m.proxima.aula ? ` · ${textoAula(m.proxima.aula)}` : '')) : h('div', { class: 'suave' }, 'Todavía no hay una evaluación programada.'),
    h('a', { class: 'boton borde chico', style: 'align-self:flex-start', href: `#/materias/${m.materia_id}` }, 'Abrir la materia')));
}

// ---------- Inicio ----------
async function vistaInicio(ctx) {
  const inst = ctx.yo.inst;
  const [materias, evaluaciones, avisos] = await Promise.all([get('/api/mis-materias'), get('/api/calendario'), get('/api/avisos?todos=1')]);
  const pendientes = materias.filter((m) => m.estado === 'pendiente');
  const previas = materias.filter((m) => m.estado === 'previa');
  const sinLeer = avisos.filter((a) => !a.leido).length;
  const lista = (items, texto) => items.length ? h('div', { class: 'cuadricula ancha' }, items.map((m) => tarjetaMateria(inst, m))) : h('p', { class: 'suave' }, texto);
  return [
    h('div', { class: 'cuadricula' }, kpi(pendientes.length, 'Materias pendientes de recuperación', 'marca-azul'), kpi(previas.length, 'Materias previas'),
      kpi(evaluaciones.length, 'Próximas evaluaciones'), kpi(sinLeer, 'Notificaciones sin leer')),
    !pendientes.length && !previas.length ? aviso('exito', h('b', {}, 'No adeudás ninguna materia.'), ' Cuando haya novedades sobre tus notas las vas a ver acá.') : null,
    pendientes.length ? [h('h2', {}, 'Materias pendientes de recuperación'), lista(pendientes, '')] : null,
    previas.length ? [h('h2', {}, 'Materias previas'), lista(previas, '')] : null,
    h('div', { class: 'cuadricula ancha' },
      tarjeta(h('h3', {}, 'Próximas evaluaciones'), listaEvaluaciones(evaluaciones.slice(0, 3), { mostrarProfesor: true, vacioTitulo: 'No hay evaluaciones programadas', vacioTexto: 'Cuando tu profesor programe una, la vas a ver acá.' }),
        h('a', { href: '#/calendario' }, 'Ver el calendario completo')),
      tarjeta(h('h3', {}, 'Novedades y cambios recientes'), avisos.length
        ? [h('ul', { class: 'lista-simple' }, avisos.slice(0, 6).map((a) => h('li', {}, h('small', { class: 'suave' }, fechaCorta(a.fecha) + ' · '), a.leido ? a.texto : h('b', {}, a.texto)))),
          h('a', { href: '#/notificaciones' }, 'Ver todas las notificaciones')]
        : h('p', { class: 'suave' }, 'Todavía no tenés novedades.')))
  ];
}

// ---------- Mis materias ----------
async function vistaMaterias(ctx) {
  const inst = ctx.yo.inst;
  const materias = await get('/api/mis-materias');
  const pendientes = materias.filter((m) => m.estado === 'pendiente');
  const previas = materias.filter((m) => m.estado === 'previa');
  const otras = materias.filter((m) => !debe(m));
  const grupo = (titulo, items, vacioTexto, ayuda) => [h('h2', {}, titulo), h('p', { class: 'suave' }, ayuda),
    items.length ? h('div', { class: 'cuadricula ancha' }, items.map((m) => tarjetaMateria(inst, m))) : vacio(vacioTexto)];
  return [
    grupo('Materias pendientes de recuperación', pendientes, 'No tenés materias pendientes de recuperación.', `Todavía tenés instancias para recuperarlas: ${instanciasEnTexto(inst)}.`),
    grupo('Materias previas', previas, 'No tenés materias previas.', 'Ya pasaron las instancias de recuperación: se rinden en mesa de examen de previas.'),
    otras.length ? seccion('Otras materias', [tabla([
      { t: 'Materia', c: (m) => h('a', { href: `#/materias/${m.materia_id}` }, m.materia) },
      { t: 'Curso', c: (m) => m.curso },
      { t: 'Estado', c: (m) => etiquetaEstado(m.estado) },
      { t: 'Qué falta', c: (m) => m.sin_nota.length ? `Todavía no llegó la nota de: ${periodos(inst, m.sin_nota)}` : '—' }
    ], otras)], { nota: `${plural(otras.length, 'materia', 'materias')} aprobadas o con notas por llegar` }) : null
  ];
}

// ---------- Una materia ----------
async function vistaMateria(ctx) {
  const inst = ctx.yo.inst;
  const id = Number(ctx.params.id);
  const m = (await get('/api/mis-materias')).find((x) => x.materia_id === id);
  if (!m) throw new Error('Esa materia no figura entre las tuyas.');
  ctx.titulo(m.materia);
  const [anio, division] = [m.anio, m.division];
  const adeuda = debe(m);
  const dato = (rotulo, valor) => h('div', { class: 'campo' }, h('span', {}, rotulo), h('div', {}, valor));
  const codigos = ordenCodigos(inst).filter((c) => c in m.notas);

  const resumen = () => [
    tarjeta(h('div', { class: 'fila-campos' },
      dato('Materia', m.materia), dato('Profesor', m.profesor || 'Todavía sin asignar'),
      dato('Año original', anio ? `${anio}.º año` : '—'), dato('División original', division ? (/^\d+$/.test(division) ? `${division}.ª` : division) : '—'),
      dato('Estado', etiquetaEstado(m.estado)))),
    m.estado === 'aprobada' ? aviso('exito', h('b', {}, '¡Aprobaste esta materia!'), ' No tenés que rendir nada más.') : null,
    adeuda ? tarjeta(h('h3', {}, 'Períodos que adeudás'),
      m.adeudados.length ? h('div', { class: 'fila-estado' }, m.adeudados.map((p) => etiqueta(inst.etiquetas[p] || p, 'pendiente'))) : h('p', { class: 'suave' }, 'Ningún período en particular.'),
      h('p', { class: 'suave', style: 'margin-top:10px' }, h('b', {}, 'Cómo se recupera esta materia: '), m.modo_ayuda)) : null,
    m.sin_nota.length ? aviso('', h('b', {}, 'Todavía faltan notas: '), `${periodos(inst, m.sin_nota)}. Una nota que falta no cuenta como desaprobada: se va a completar cuando llegue la planilla del curso.`) : null,
    tarjeta(h('h3', {}, 'Mis notas'), tabla([
      { t: 'Período o instancia', c: (c) => inst.etiquetas[c] || c },
      { t: 'Nota', num: true, c: (c) => fmtNota(m.notas[c]) },
      { t: 'Resultado', c: (c) => {
        const minima = inst.periodos.includes(c) ? inst.minima : inst.minima_rec;
        return etiqueta(m.notas[c] >= minima ? 'Aprobado' : 'Desaprobado', m.notas[c] >= minima ? 'aprobada' : 'previa');
      } }
    ], codigos, { vacio: 'Todavía no hay notas cargadas.' })),
    adeuda ? tarjeta(h('h3', {}, 'Próxima evaluación'), m.proxima ? [
      h('p', {}, h('b', {}, `${fechaCorta(m.proxima.fecha)} a las ${m.proxima.hora} h`), m.proxima.aula ? ` · ${textoAula(m.proxima.aula)}` : ''),
      h('p', {}, h('b', {}, 'Temas que tenés que estudiar: '), m.proxima.temas),
      m.proxima.indicaciones ? h('p', {}, h('b', {}, 'Indicaciones: '), m.proxima.indicaciones) : null,
      h('p', { class: 'suave' }, 'Los materiales de estudio están en la solapa «Materiales».')]
      : h('p', { class: 'suave' }, 'Todavía no hay una evaluación programada. Cuando tu profesor la programe te vamos a avisar.')) : null
  ];

  const evaluaciones = async () => {
    const filas = (await get('/api/calendario')).filter((e) => e.materia_id === id);
    return listaEvaluaciones(filas, { vacioTitulo: 'No hay evaluaciones programadas', vacioTexto: 'Cuando tu profesor programe una, la vas a ver acá con la fecha, el aula y las indicaciones.' });
  };

  return [
    migas({ texto: 'Mis materias', href: '#/materias' }, { texto: m.materia }),
    pestanas([
      { titulo: 'Resumen', contenido: resumen },
      { titulo: 'Materiales', contenido: () => materialesDe(id) },
      ...(adeuda ? [
        { titulo: 'Evaluaciones', contenido: evaluaciones },
        { titulo: 'Consultas', contenido: () => consultasDe(ctx, id) },
        { titulo: 'Asistente IA', contenido: () => asistenteDe(id, m.materia) }] : [])
    ])
  ];
}

// ---------- Asistente de estudio ----------
function asistenteDe(mid, nombreMateria) {
  const historial = [];
  const chat = h('div', { class: 'chat', 'aria-live': 'polite' },
    burbuja(`Hola, soy tu asistente de estudio de ${nombreMateria}. Me baso primero en los materiales que cargó tu profesor. Preguntame lo que no entiendas o pedime ejercicios para practicar.`, false, 'Asistente'));
  const texto = h('textarea', { rows: 3, maxlength: 2000, placeholder: 'Escribí tu pregunta…', 'aria-label': 'Tu pregunta para el asistente' });
  const aBajo = () => requestAnimationFrame(() => { chat.scrollTop = chat.scrollHeight; });
  const enviar = boton('Preguntar', async () => {
    const pregunta = texto.value.trim();
    if (!pregunta) throw new Error('Escribí tu pregunta antes de enviarla.');
    chat.append(burbuja(pregunta, true, 'Vos'));
    texto.value = '';
    const espera = h('div', { class: 'mensaje otro' }, 'Pensando…');
    chat.append(espera);
    aBajo();
    try {
      const r = await post(`/api/materias/${mid}/asistente`, { pregunta, historial: historial.slice(-10) });
      espera.replaceWith(burbuja(r.respuesta, false, 'Asistente'));
      historial.push({ rol: 'alumno', texto: pregunta.slice(0, 19000) }, { rol: 'tutor', texto: r.respuesta.slice(0, 19000) });
    } catch (err) {
      espera.replaceWith(h('div', { class: 'error', role: 'alert' }, err.estado === 503
        ? 'El asistente todavía no está activado en tu escuela. Mientras tanto podés escribirle a tu profesor en la solapa «Consultas».' : err.message));
      texto.value = pregunta;
    }
    aBajo();
  });
  return [
    aviso('', 'El asistente puede equivocarse: contrastá sus respuestas con tus apuntes y con los materiales de tu profesor. No se guardan tus preguntas. Si algo te preocupa de verdad, hablá con un adulto de confianza.'),
    chat, campo('Tu pregunta', texto), h('div', { class: 'acciones' }, enviar)
  ];
}

async function vistaAsistente(ctx) {
  const materias = (await get('/api/mis-materias')).filter(debe);
  if (!materias.length) return vacio('Todavía no hay nada para estudiar con el asistente', 'Cuando tengas una materia pendiente de recuperación o previa, vas a poder estudiarla acá con ayuda.');
  const selector = seleccion('materia', materias.map((m) => [m.materia_id, `${m.materia} (${m.curso})`]), materias[0].materia_id);
  const zona = h('div', {});
  const pintar = () => { const m = materias.find((x) => x.materia_id === Number(selector.value)); zona.replaceChildren(...asistenteDe(m.materia_id, m.materia)); };
  selector.addEventListener('change', pintar);
  pintar();
  return tarjeta(h('div', { class: 'filtros' }, campo('Materia que querés estudiar', selector)), zona);
}

// ---------- Calendario ----------
async function vistaCalendario(ctx) {
  const filas = await get('/api/calendario');
  if (!filas.length) return vacio('No hay evaluaciones programadas', 'Cuando tus profesores programen evaluaciones de las materias que adeudás, las vas a ver acá con la fecha, el aula y las indicaciones.');
  const porMes = new Map();
  for (const e of filas) { const k = e.fecha.slice(0, 7); if (!porMes.has(k)) porMes.set(k, []); porMes.get(k).push(e); }
  return [...porMes.entries()].map(([k, lista]) => {
    const [a, mes] = k.split('-').map(Number);
    return tarjeta(h('h3', {}, `${MESES[mes - 1].charAt(0).toUpperCase()}${MESES[mes - 1].slice(1)} de ${a}`), listaEvaluaciones(lista, { mostrarProfesor: true }));
  });
}
