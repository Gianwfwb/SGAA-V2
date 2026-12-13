// Piezas académicas que comparten el preceptor, el profesor y el alumno:
// notas de examen, matriz de estados, materiales, consultas y evaluaciones.
import { boton, campo, confirmar, dialogo, entrada, ESTADOS, etiquetaEstado, forma, get, h, hoyISO, leerBase64, MESES_CORTOS, plural,
  post, put, borrar, seccion, seleccion, tabla, toast, valores, vacio } from '../base.js';

// ---------- Formato de notas ----------
export const fmtNota = (x) => Number(x).toLocaleString('es-AR');
// Orden en que se muestran las notas de un alumno: períodos, recuperaciones por período, instancias y mesa de previa.
export const ordenCodigos = (inst) => [...inst.periodos, ...inst.periodos.map((p) => 'R' + p), ...inst.instancias, 'PREVIA'];

// ---------- Notas de examen ----------
// Todas las instancias en las que se puede cargar una nota de examen en esta escuela.
export function instanciasDeExamen(inst) {
  const lista = [...inst.instancias, 'PREVIA', ...(inst.recupera_por_periodo ? inst.periodos.map((p) => 'R' + p) : [])];
  return lista.map((c) => [c, inst.etiquetas[c] || c]);
}

// Diálogo para cargar la nota de un examen. f = { alumno_id, alumno, materia_id, materia }. Devuelve la respuesta del servidor o null si se canceló.
export async function dialogoExamen(inst, f) {
  const instancia = seleccion('instancia', instanciasDeExamen(inst), inst.instancias[0] || 'PREVIA');
  const nota = h('input', { type: 'number', name: 'nota', min: 1, max: 10, step: '0.5', required: true, inputmode: 'decimal', 'aria-label': 'Nota' });
  let guardado = null;
  const r = await dialogo({
    titulo: 'Cargar la nota de un examen',
    cuerpo: h('div', {},
      h('p', {}, h('b', {}, f.alumno), ' · ', f.materia),
      campo('Instancia', instancia, 'Elegí en qué mesa o período rindió.'),
      campo('Nota', nota, `De 1 a 10. Se aprueba con ${inst.minima_rec} o más.`)),
    acciones: [
      { texto: 'Cancelar', clase: 'borde', valor: false },
      {
        texto: 'Guardar la nota', valor: true, accion: async () => {
          const n = Number(String(nota.value).replace(',', '.'));
          if (!n || n < 1 || n > 10) throw new Error('Escribí una nota entre 1 y 10.');
          guardado = await post('/api/examenes', { alumno_id: f.alumno_id, materia_id: f.materia_id, instancia: instancia.value, nota: n });
        }
      }]
  });
  if (r !== true) return null;
  toast(`Nota guardada. ${f.alumno}: ${ESTADOS[guardado.estado] || guardado.estado}.`);
  return guardado;
}

// Tabla de alumnos que adeudan una materia, con el botón para cargar la nota de examen.
export function tablaAdeudadas(ctx, filas, { alCargar, mostrarMateria = true, vacioTexto = 'Nadie adeuda materias por ahora.' } = {}) {
  return tabla([
    { t: 'Alumno', c: (f) => f.alumno },
    mostrarMateria ? { t: 'Materia', c: (f) => f.materia } : null,
    { t: 'Estado', c: (f) => etiquetaEstado(f.estado) },
    { t: '', acc: true, c: (f) => boton('Cargar nota de examen', async () => {
      if (await dialogoExamen(ctx.yo.inst, f)) await alCargar();
    }, 'borde chico') }
  ].filter(Boolean), filas, { vacio: vacioTexto });
}

// ---------- Alumnos de un curso con su estado en cada materia ----------
export function matrizEstados(datos, { mostrarDni = false } = {}) {
  const { materias, alumnos } = datos;
  if (!alumnos.length) return vacio('Este curso todavía no tiene alumnos', 'La dirección los carga desde «Personas › Alumnos».');
  return h('div', { class: 'tabla-wrap' }, h('table', { class: 'matriz' },
    h('thead', {}, h('tr', {}, h('th', {}, 'Alumno'), mostrarDni ? h('th', {}, 'DNI') : null,
      materias.map((m) => h('th', {}, m.nombre, m.profesor ? h('small', { class: 'bloque' }, m.profesor) : null)))),
    h('tbody', {}, alumnos.map((a) => h('tr', {},
      h('td', {}, a.nombre, a.sin_activar ? h('small', { class: 'bloque' }, 'Todavía no creó su cuenta') : null),
      mostrarDni ? h('td', { class: 'nw' }, a.dni || '—') : null,
      materias.map((m) => h('td', {}, etiquetaEstado(a.estados[m.id] || 'sin_datos'))))))));
}

// ---------- Materiales de estudio ----------
const EXTENSIONES = ['.pdf', '.png', '.jpg', '.jpeg', '.webp', '.docx', '.pptx', '.xlsx', '.txt'];
const LIMITE_ARCHIVO = 10 * 1024 * 1024;
const enlaceSeguro = (u) => /^https?:\/\//i.test(u || '');

// Temas y materiales de una materia. Con editable = true (profesor) se pueden crear, renombrar y quitar; si no, solo se leen (alumno).
export async function materialesDe(mid, { editable = false } = {}) {
  const zona = h('div', {});

  async function pintar() {
    const temas = await get(`/api/materias/${mid}/temas`);
    zona.replaceChildren(
      editable ? formularioTema() : null,
      temas.length
        ? temas.map((t) => bloqueTema(t, temas.length))
        : vacio(editable ? 'Todavía no cargaste temas' : 'El profesor todavía no cargó materiales',
          editable ? 'Creá un tema (por ejemplo, «Fracciones») y agregale archivos o enlaces.' : 'Cuando los cargue, los vas a ver acá y te vamos a avisar.'));
  }

  const formularioTema = () => forma(async (d, f) => {
    await post(`/api/materias/${mid}/temas`, { titulo: d.titulo.trim() });
    f.reset();
    toast('Tema creado.');
    await pintar();
  }, h('div', { class: 'filtros' },
    campo('Crear un tema nuevo', entrada('titulo', { required: true, maxlength: 150, placeholder: 'Por ejemplo: Fracciones' })),
    h('button', { class: 'boton', type: 'submit' }, 'Agregar el tema')));

  const itemMaterial = (m) => h('li', {},
    m.url
      ? (enlaceSeguro(m.url) ? h('a', { href: m.url, target: '_blank', rel: 'noopener noreferrer' }, m.titulo) : h('span', {}, m.titulo))
      : h('a', { href: `/api/materiales/${m.id}/archivo` }, m.titulo),
    h('small', { class: 'suave' }, m.url ? ' · Enlace' : ` · Archivo: ${m.archivo}`),
    editable ? [' ', h('button', { type: 'button', class: 'enlace peligro', onclick: async () => {
      if (!(await confirmar(`Se quita «${m.titulo}» del tema.`, { titulo: 'Quitar el material', texto: 'Quitar', peligro: true }))) return;
      try { await borrar(`/api/materiales/${m.id}`); toast('Material quitado.'); await pintar(); } catch (e) { toast(e.message, 'error'); }
    } }, 'Quitar')] : null);

  const bloqueTema = (t, cantidad) => seccion(t.titulo, [
    t.materiales.length ? h('ul', { class: 'lista-materiales' }, t.materiales.map(itemMaterial)) : h('p', { class: 'suave' }, 'Este tema todavía no tiene materiales.'),
    editable ? h('div', { class: 'acciones' },
      boton('Agregar un material', () => dialogoMaterial(t), 'borde chico'),
      boton('Cambiar el nombre', () => dialogoRenombrar(t), 'borde chico'),
      boton('Borrar el tema', async () => {
        if (!(await confirmar(`Se borra el tema «${t.titulo}».`, { titulo: 'Borrar el tema', texto: 'Borrar', peligro: true }))) return;
        await borrar(`/api/temas/${t.id}`);
        toast('Tema borrado.');
        await pintar();
      }, 'peligro chico')) : null
  ], { abierta: cantidad <= 3, nota: plural(t.materiales.length, 'material', 'materiales') });

  async function dialogoRenombrar(t) {
    const cuerpo = h('div', {}, campo('Nombre del tema', entrada('titulo', { value: t.titulo, maxlength: 150, required: true })));
    const r = await dialogo({
      titulo: 'Cambiar el nombre del tema', cuerpo,
      acciones: [{ texto: 'Cancelar', clase: 'borde', valor: false }, {
        texto: 'Guardar', valor: true, accion: async () => {
          const { titulo } = valores(cuerpo);
          if (!titulo.trim()) throw new Error('Escribí el nombre del tema.');
          await put(`/api/temas/${t.id}`, { titulo: titulo.trim() });
        }
      }]
    });
    if (r === true) { toast('Nombre cambiado.'); await pintar(); }
  }

  async function dialogoMaterial(t) {
    const archivo = h('input', { type: 'file', accept: EXTENSIONES.join(',') });
    const url = entrada('url', { placeholder: 'https://…' });
    const campoUrl = campo('Enlace', url, 'Tiene que empezar con https://');
    const campoArchivo = campo('Archivo', archivo, `PDF, imagen, Word, PowerPoint, Excel o texto. Hasta ${LIMITE_ARCHIVO / 1024 / 1024} MB.`);
    campoArchivo.hidden = true;
    const radio = (valor, texto, marcado) => h('label', { class: 'casilla' }, h('input', { type: 'radio', name: 'tipo', value: valor, checked: marcado }), h('span', {}, texto));
    const cuerpo = h('div', {},
      campo('Título del material', entrada('titulo', { maxlength: 150, required: true, placeholder: 'Por ejemplo: Guía de ejercicios 1' })),
      h('div', { class: 'campo' }, h('span', {}, '¿Qué vas a agregar?'), radio('enlace', 'Un enlace a una página o a un video', true), radio('archivo', 'Un archivo de mi computadora', false)),
      campoUrl, campoArchivo);
    cuerpo.addEventListener('change', (e) => {
      if (e.target.name !== 'tipo') return;
      campoUrl.hidden = e.target.value !== 'enlace';
      campoArchivo.hidden = e.target.value !== 'archivo';
    });
    const r = await dialogo({
      titulo: `Agregar un material a «${t.titulo}»`, cuerpo,
      acciones: [{ texto: 'Cancelar', clase: 'borde', valor: false }, {
        texto: 'Agregar', valor: true, accion: async () => {
          const v = valores(cuerpo);
          if (!v.titulo.trim()) throw new Error('Escribí un título para el material.');
          if (v.tipo === 'enlace') {
            if (!enlaceSeguro(v.url.trim())) throw new Error('El enlace tiene que empezar con https://');
            await post(`/api/temas/${t.id}/materiales`, { titulo: v.titulo.trim(), url: v.url.trim() });
          } else {
            const f = archivo.files[0];
            if (!f) throw new Error('Elegí un archivo.');
            if (!EXTENSIONES.some((x) => f.name.toLowerCase().endsWith(x))) throw new Error('Ese tipo de archivo no está permitido. Podés subir PDF, imágenes, Word, PowerPoint, Excel o texto.');
            if (f.size > LIMITE_ARCHIVO) throw new Error(`El archivo pesa más de ${LIMITE_ARCHIVO / 1024 / 1024} MB.`);
            await post(`/api/temas/${t.id}/materiales`, { titulo: v.titulo.trim(), archivo: f.name, datos: await leerBase64(f) });
          }
        }
      }]
    });
    if (r === true) { toast('Material agregado. Se avisó a los alumnos que adeudan la materia.'); await pintar(); }
  }

  await pintar();
  return zona;
}

// ---------- Consultas ----------
export function burbuja(texto, mio, autor) {
  return h('div', { class: 'mensaje ' + (mio ? 'yo' : 'otro') }, h('small', {}, autor), texto);
}

function formularioMensaje(rotulo, enviar) {
  return forma(async (d, f) => {
    const texto = d.texto.trim();
    if (!texto) throw new Error('Escribí el mensaje antes de enviarlo.');
    await enviar(texto);
    f.reset();
  }, campo(rotulo, h('textarea', { name: 'texto', required: true, maxlength: 2000, rows: 3 })), h('button', { class: 'boton', type: 'submit' }, 'Enviar'));
}

// Consultas de una materia. Alumno: un solo hilo con el profesor. Profesor: un hilo por alumno.
export async function consultasDe(ctx, mid, { comoProfesor = false } = {}) {
  const zona = h('div', {});

  async function pintar() {
    const filas = await get(`/api/materias/${mid}/consultas`);
    if (!comoProfesor) {
      const chat = h('div', { class: 'chat' }, filas.length ? filas.map((f) => burbuja(f.texto, f.autor === ctx.yo.nombre, f.autor === ctx.yo.nombre ? 'Vos' : f.autor))
        : h('p', { class: 'suave' }, 'Todavía no escribiste ninguna consulta. Si algo no te queda claro, escribile a tu profesor acá.'));
      zona.replaceChildren(chat, formularioMensaje('Tu consulta para el profesor', async (texto) => {
        await post(`/api/materias/${mid}/consultas`, { texto });
        toast('Consulta enviada. Tu profesor la va a ver.');
        await pintar();
      }));
      requestAnimationFrame(() => { chat.scrollTop = chat.scrollHeight; });
      return;
    }
    const hilos = new Map();
    for (const f of filas) { if (!hilos.has(f.alumno_id)) hilos.set(f.alumno_id, { nombre: f.alumno, mensajes: [] }); hilos.get(f.alumno_id).mensajes.push(f); }
    zona.replaceChildren(hilos.size ? [...hilos.entries()].map(([alumnoId, hilo]) => seccion(hilo.nombre, [
      h('div', { class: 'chat' }, hilo.mensajes.map((f) => burbuja(f.texto, f.autor !== hilo.nombre, f.autor !== hilo.nombre ? 'Vos' : f.autor))),
      formularioMensaje('Tu respuesta', async (texto) => {
        await post(`/api/materias/${mid}/consultas`, { texto, alumno_id: alumnoId });
        toast('Respuesta enviada.');
        await pintar();
      })], { abierta: hilos.size === 1, nota: plural(hilo.mensajes.length, 'mensaje', 'mensajes') }))
      : vacio('Todavía no hay consultas', 'Cuando un alumno que adeuda esta materia te escriba, lo vas a ver acá.'));
  }

  await pintar();
  return zona;
}

// ---------- Evaluaciones y calendario ----------
export function fechaCaja(iso) {
  const [, m, d] = String(iso).slice(0, 10).split('-');
  return h('div', { class: 'fecha-caja' }, h('b', {}, String(Number(d))), h('span', {}, MESES_CORTOS[Number(m) - 1]));
}

// «12» → «Aula 12»; si ya dice «Aula 12» o «Laboratorio», se deja como está.
export const textoAula = (a) => /^(aula|laboratorio|sala|gimnasio|patio|sum)\b/i.test(a) ? a : 'Aula ' + a;

const fechaLarga = (iso) => {
  const [a, m, d] = String(iso).slice(0, 10).split('-').map(Number);
  const t = new Intl.DateTimeFormat('es-AR', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' }).format(new Date(Date.UTC(a, m - 1, d, 12)));
  return t.charAt(0).toUpperCase() + t.slice(1);
};

// Lista de evaluaciones (filas de /api/calendario). acciones(e) devuelve botones para cada una.
export function listaEvaluaciones(filas, { acciones, mostrarProfesor = false, vacioTitulo = 'No hay evaluaciones programadas', vacioTexto = '' } = {}) {
  if (!filas.length) return vacio(vacioTitulo, vacioTexto);
  return h('div', {}, filas.map((e) => h('div', { class: 'dia-calendario' }, fechaCaja(e.fecha),
    h('div', {},
      h('div', {}, h('b', {}, e.materia), ' ', h('span', { class: 'suave' }, `(${e.curso})`)),
      h('div', {}, `${fechaLarga(e.fecha)} · ${e.hora} h` + (e.aula ? ` · ${textoAula(e.aula)}` : '')),
      h('div', {}, h('b', {}, 'Temas: '), e.temas),
      e.indicaciones ? h('div', {}, h('b', {}, 'Indicaciones: '), e.indicaciones) : null,
      mostrarProfesor && e.profesor ? h('small', { class: 'suave' }, `Profesor: ${e.profesor}`) : null,
      acciones ? h('div', { class: 'acciones', style: 'margin-top:8px' }, acciones(e)) : null))));
}

// Crear o modificar una evaluación. materias: [{id, nombre, curso?}]. existente: fila de /api/calendario (para modificar).
export async function dialogoEvaluacion(materias, existente = null) {
  const materia = existente
    ? h('input', { type: 'hidden', name: 'materia_id', value: existente.materia_id })
    : seleccion('materia_id', materias.map((m) => [m.id, m.curso ? `${m.nombre} (${m.curso})` : m.nombre]), materias[0]?.id);
  const cuerpo = h('div', {},
    existente ? h('p', {}, h('b', {}, existente.materia), ' ', h('span', { class: 'suave' }, `(${existente.curso})`), materia) : campo('Materia', materia),
    h('div', { class: 'fila-campos' },
      campo('Fecha', h('input', { type: 'date', name: 'fecha', min: hoyISO(), required: true, value: existente?.fecha || '' })),
      campo('Hora', h('input', { type: 'time', name: 'hora', required: true, value: existente?.hora || '' })),
      campo('Aula', entrada('aula', { maxlength: 50, value: existente?.aula || '', placeholder: 'Por ejemplo: 12' }))),
    campo('Temas que se evalúan', h('textarea', { name: 'temas', required: true, maxlength: 500, rows: 3 }, existente?.temas || '')),
    campo('Indicaciones (opcional)', h('textarea', { name: 'indicaciones', maxlength: 1000, rows: 3, placeholder: 'Por ejemplo: llevar calculadora y lapicera azul' }, existente?.indicaciones || '')));
  const r = await dialogo({
    titulo: existente ? 'Modificar la evaluación' : 'Programar una evaluación', cuerpo,
    acciones: [{ texto: 'Cancelar', clase: 'borde', valor: false }, {
      texto: existente ? 'Guardar los cambios' : 'Programar', valor: true, accion: async () => {
        const v = valores(cuerpo);
        if (!v.fecha || !v.hora) throw new Error('Elegí la fecha y la hora.');
        if (!v.temas.trim()) throw new Error('Escribí qué temas se evalúan.');
        const cuerpoApi = { materia_id: Number(v.materia_id), fecha: v.fecha, hora: v.hora, temas: v.temas.trim(), aula: v.aula.trim(), indicaciones: v.indicaciones.trim() };
        if (existente) await put(`/api/evaluaciones/${existente.id}`, cuerpoApi);
        else await post('/api/evaluaciones', cuerpoApi);
      }
    }]
  });
  return r === true;
}

// Evaluaciones del profesor: lista con botones para modificar y cancelar, y botón para programar una nueva.
export async function panelEvaluaciones(ctx, materias, { materiaId } = {}) {
  const zona = h('div', {});
  async function pintar() {
    const todas = await get('/api/calendario');
    const filas = materiaId ? todas.filter((e) => e.materia_id === materiaId) : todas;
    zona.replaceChildren(
      h('div', { class: 'barra-pagina' },
        h('p', { class: 'suave', style: 'margin:0;flex:1' }, 'Se avisa a los alumnos que adeudan la materia cuando programás, cambiás o cancelás una evaluación.'),
        boton('Programar una evaluación', async () => { if (await dialogoEvaluacion(materias)) { toast('Evaluación programada. Se avisó a los alumnos.'); await pintar(); } })),
      listaEvaluaciones(filas, {
        vacioTexto: 'Programá una evaluación y los alumnos que adeudan la materia la van a ver en su calendario.',
        acciones: (e) => [
          boton('Modificar', async () => { if (await dialogoEvaluacion(materias, e)) { toast('Evaluación modificada. Se avisó a los alumnos.'); await pintar(); } }, 'borde chico'),
          boton('Cancelar la evaluación', async () => {
            if (!(await confirmar(`Se cancela la evaluación de ${e.materia} del ${e.fecha.split('-').reverse().join('/')}. Se avisa a los alumnos.`, { titulo: 'Cancelar la evaluación', texto: 'Cancelarla', peligro: true }))) return;
            await borrar(`/api/evaluaciones/${e.id}`);
            toast('Evaluación cancelada.');
            await pintar();
          }, 'peligro chico')]
      }));
  }
  await pintar();
  return zona;
}

export const sinMateriasAviso = () => vacio('Todavía no tenés materias asignadas', 'Cuando la dirección te asigne tus materias y cursos, los vas a ver acá.');
