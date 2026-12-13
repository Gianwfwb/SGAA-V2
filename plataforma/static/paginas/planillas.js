// Planillas de notas: estado por período (director y preceptores) y carga de una planilla desde Excel, CSV, foto o PDF (preceptores).
import { aviso, boton, campo, cargando, descargar, etiquetaPlanilla, fechaCorta, get, h, leerBase64, opcionesCursos, plural, post, seccion, seleccion, tabla, toast } from '../base.js';
import { kpi } from './piezas.js';

// «Se guardó 1 nota» / «Se guardaron 12 notas».
const seGuardaron = (n) => (n === 1 ? 'Se guardó 1 nota' : `Se guardaron ${n} notas`);

// Todos los períodos en los que se pueden cargar planillas, con su nombre legible.
export function periodosCargables(inst) {
  const codigos = [...inst.periodos, ...inst.instancias, ...(inst.recupera_por_periodo ? inst.periodos.map((p) => 'R' + p) : [])];
  return codigos.map((c) => [c, inst.etiquetas[c] || c]);
}

// Estado de la planilla de cada curso en un período.
// Opciones: elegir (el curso es un enlace), accion(fila, periodo) (agrega una columna con botones), periodo (el que se muestra primero), soloMios (preceptor).
export async function panelPlanillas(ctx, { elegir, accion, periodo, soloMios } = {}) {
  const inst = ctx.yo.inst;
  const periodos = periodosCargables(inst);
  const zona = h('div', {});
  const selector = seleccion('periodo', periodos, periodos.some((p) => p[0] === periodo) ? periodo : periodos[0][0]);
  const casilla = h('input', { type: 'checkbox', checked: true });
  const filtroMios = h('label', { class: 'casilla', style: 'margin:0', hidden: true }, casilla, h('span', {}, 'Mostrar solo mis cursos fijados'));
  let filas = [];

  function pintar() {
    const mias = soloMios && filas.some((f) => f.responsables.includes(ctx.yo.nombre));
    filtroMios.hidden = !mias;
    const vistas = mias && casilla.checked ? filas.filter((f) => f.responsables.includes(ctx.yo.nombre)) : filas;
    const cargadas = vistas.filter((f) => f.estado === 'cargada').length;
    zona.replaceChildren(
      h('div', { class: 'cuadricula' }, kpi(`${cargadas} de ${vistas.length}`, 'Planillas cargadas', 'marca-azul'),
        kpi(vistas.filter((f) => f.estado === 'incompleta').length, 'Incompletas'), kpi(vistas.filter((f) => f.estado === 'vencida').length, 'Vencidas')),
      tabla([
        { t: 'Curso', c: (f) => elegir ? h('a', { href: `#/curso/${f.curso_id}` }, f.curso) : f.curso },
        { t: 'Estado', c: (f) => etiquetaPlanilla(f.estado) },
        { t: 'Fecha límite', c: (f) => f.limite ? fechaCorta(f.limite) : 'Sin plazo' },
        { t: 'Demora', c: (f) => f.dias_demora ? plural(f.dias_demora, 'día', 'días') : '—' },
        { t: 'Responsables', c: (f) => f.responsables.join(', ') },
        { t: 'Cargada el', c: (f) => f.cargada_el ? fechaCorta(f.cargada_el) : '—' },
        accion ? { t: '', acc: true, c: (f) => accion(f, selector.value) } : null
      ].filter(Boolean), vistas, { vacio: 'Todavía no hay cursos. La dirección los crea en «Cursos y divisiones».' }));
  }

  async function cargar() {
    filas = await get(`/api/planillas/panel?periodo=${encodeURIComponent(selector.value)}`);
    pintar();
  }
  selector.addEventListener('change', () => cargar().catch((e) => zona.replaceChildren(h('div', { class: 'error' }, e.message))));
  casilla.addEventListener('change', pintar);
  await cargar();
  const nodo = h('div', { class: 'tarjeta' }, h('div', { class: 'filtros' }, campo('Período', selector), filtroMios), zona);
  nodo.recargar = (p) => { if (p && periodos.some((x) => x[0] === p)) selector.value = p; return cargar(); };
  return nodo;
}

// ---------- Carga de una planilla ----------
const LIMITE_TABLA = 5 * 1024 * 1024;
const LIMITE_IMAGEN = 10 * 1024 * 1024;
const TIPOS_IMAGEN = { jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp', pdf: 'application/pdf' };

function aBase64(texto) {
  const bytes = new TextEncoder().encode(texto);
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

// Asistente para cargar una planilla: archivo → curso detectado → revisión → guardado.
// cursos: lista de /api/cursos. Devuelve { nodo }.
export function cargadorPlanilla(ctx, cursos, { curso = '', periodo = '', alGuardar } = {}) {
  const inst = ctx.yo.inst;
  const periodos = periodosCargables(inst);
  const e = { cabecera: [], filas: [], analisis: null, editado: false, relecturas: 0, eligioSolo: false, cursoAuto: false };

  const selCurso = seleccion('curso_id', opcionesCursos(cursos, [['', 'Elegí un curso']]), String(curso || ''));
  const selPeriodo = seleccion('periodo', periodos, periodos.some((p) => p[0] === periodo) ? periodo : periodos[0][0]);
  const selArchivo = h('input', { type: 'file', accept: '.xlsx,.csv,.txt,.tsv,.jpg,.jpeg,.png,.webp,.pdf', 'aria-label': 'Archivo de la planilla' });
  const pegado = h('textarea', { rows: 6, placeholder: 'Pegá acá las filas copiadas desde Excel, con la fila de los títulos de las columnas.', 'aria-label': 'Filas copiadas desde Excel' });
  const mensaje = h('div', {});
  const resultado = h('div', {});
  const botonModelo = boton('Descargar la planilla vacía del curso', async () => {
    const k = cursos.find((c) => String(c.id) === selCurso.value);
    const r = await get(`/api/planillas/modelo/${selCurso.value}`);
    descargar(`planilla_${k.nombre.replace(/[^\p{L}\p{N}]+/gu, '_')}.csv`, '\ufeff' + r.csv);
  }, 'borde chico', { disabled: !selCurso.value });

  const etiquetaPeriodo = () => inst.etiquetas[selPeriodo.value] || selPeriodo.value;
  const nombreCurso = () => cursos.find((c) => String(c.id) === selCurso.value)?.nombre || '';
  const mostrarError = (err) => { mensaje.replaceChildren(h('div', { class: 'error', role: 'alert' }, err.estado === 503 && /IA/.test(err.message)
    ? 'La lectura de fotos y PDF con IA todavía no está activada en esta escuela. Podés cargar un Excel o un CSV.' : err.message)); resultado.replaceChildren(); };

  function ponerTabla(texto) {
    const lineas = String(texto).replace(/\r/g, '').split('\n');
    const separador = lineas[0].includes(';') ? ';' : lineas[0].includes('\t') ? '\t' : ',';
    const t = lineas.map((l) => l.split(separador)).filter((f) => f.some((x) => x.trim()));
    e.cabecera = (t[0] || []).map((x) => x.trim());
    e.filas = t.slice(1).map((f) => e.cabecera.map((_, i) => (f[i] ?? '').trim()));
    e.editado = false;
  }
  const aCsv = () => [e.cabecera, ...e.filas].map((f) => f.join(';')).join('\n');

  // «por» dice de dónde salió el curso: 'alumnos' si el archivo no lo nombra y se dedujo de los DNI que figuran en él.
  function aplicarCurso(k, por) {
    if (!k) return false;
    if (String(k.id) !== selCurso.value) { e.eligioSolo = true; e.cursoAuto = true; }
    selCurso.value = String(k.id);
    botonModelo.disabled = false;
    const origen = por === 'alumnos' ? ', por los alumnos que figuran en ella,' : '';
    mensaje.append(aviso('exito', e.eligioSolo ? `Detecté que la planilla es del curso ${k.nombre}${origen} y lo elegí por vos.` : `La planilla es del curso ${k.nombre}${origen} como habías elegido.`));
    return true;
  }

  // Lee un Excel, un CSV o el texto pegado (todos pasan por el mismo lector del servidor).
  async function leerTabular(datos, nombre) {
    const r = await post('/api/planillas/excel', { datos, archivo: nombre });
    ponerTabla(r.csv);
    if (!aplicarCurso(r.curso_detectado, r.curso_por) && !selCurso.value) {
      mensaje.append(aviso('alerta', 'No encontré el curso dentro del archivo. Elegilo en la lista y reviso la planilla.'));
      resultado.replaceChildren();
      return false;
    }
    return true;
  }

  // Lee una foto o un PDF con IA. Si el documento dice que es de otro curso, cambia el curso y lo lee de nuevo una vez.
  async function leerVisual(datos, tipo) {
    if (!selCurso.value) throw new Error('Para leer una foto o un PDF primero elegí el curso: la IA necesita saber qué alumnos y materias esperar.');
    mensaje.replaceChildren(aviso('', 'Leyendo la planilla con IA. Puede tardar hasta un minuto…'));
    const r = await post('/api/planillas/leer', { curso_id: Number(selCurso.value), periodo: selPeriodo.value, tipo, datos });
    mensaje.replaceChildren();
    if (r.curso_detectado && String(r.curso_detectado.id) !== selCurso.value && e.relecturas < 1) {
      e.relecturas++;
      aplicarCurso(r.curso_detectado);
      mensaje.append(aviso('', 'Vuelvo a leer la planilla con los alumnos y materias de ese curso…'));
      return leerVisual(datos, tipo);
    }
    ponerTabla(r.csv);
    aplicarCurso(r.curso_detectado);
    if (r.avisos.length) mensaje.append(aviso('', h('b', {}, 'Avisos de la lectura'), h('ul', {}, r.avisos.map((a) => h('li', {}, a)))));
    mensaje.append(aviso('', 'La IA puede equivocarse: revisá cada nota contra la planilla original antes de guardar.'));
    return true;
  }

  // El curso que el programa eligió al leer un archivo no se arrastra al siguiente: cada planilla tiene que decir el suyo o lo elegís vos.
  function soltarCursoAutomatico() {
    if (!e.cursoAuto) return;
    selCurso.value = '';
    e.cursoAuto = false;
    botonModelo.disabled = true;
  }

  async function alElegirArchivo() {
    const f = selArchivo.files[0];
    if (!f) return;
    mensaje.replaceChildren();
    resultado.replaceChildren();
    soltarCursoAutomatico();
    e.relecturas = 0;
    e.eligioSolo = false;
    selArchivo.disabled = true;
    try {
      const extension = f.name.split('.').pop().toLowerCase();
      const visual = extension in TIPOS_IMAGEN;
      if (!visual && !['xlsx', 'csv', 'txt', 'tsv'].includes(extension)) throw new Error('Ese tipo de archivo no se puede leer. Usá un Excel (.xlsx), un CSV, una foto (JPG o PNG) o un PDF.');
      if (f.size > (visual ? LIMITE_IMAGEN : LIMITE_TABLA)) throw new Error(`El archivo pesa más de ${(visual ? LIMITE_IMAGEN : LIMITE_TABLA) / 1024 / 1024} MB. Probá con uno más liviano.`);
      const datos = await leerBase64(f);
      const listo = visual ? await leerVisual(datos, f.type || TIPOS_IMAGEN[extension]) : await leerTabular(datos, f.name);
      if (listo) await revisar();
    } catch (err) { mostrarError(err); } finally { selArchivo.disabled = false; selArchivo.value = ''; }
  }

  async function alPegar() {
    if (!pegado.value.trim()) { mensaje.replaceChildren(h('div', { class: 'error' }, 'Pegá primero las filas copiadas desde Excel.')); return; }
    mensaje.replaceChildren();
    resultado.replaceChildren();
    soltarCursoAutomatico();
    e.eligioSolo = false;
    try { if (await leerTabular(aBase64(pegado.value), 'pegado.csv')) await revisar(); } catch (err) { mostrarError(err); }
  }

  async function revisar() {
    if (!selCurso.value) { resultado.replaceChildren(aviso('', 'Elegí el curso para revisar la planilla.')); return; }
    resultado.replaceChildren(cargando());
    try {
      e.analisis = await post('/api/planillas', { curso_id: Number(selCurso.value), periodo: selPeriodo.value, csv: aCsv(), confirmar: false });
      e.editado = false;
      pintarResultado();
    } catch (err) { resultado.replaceChildren(h('div', { class: 'error', role: 'alert' }, err.message)); }
  }

  function grilla(porFila) {
    return h('div', { class: 'tabla-wrap' }, h('table', { class: 'grilla' },
      h('thead', {}, h('tr', {}, e.cabecera.map((c) => h('th', {}, c)), h('th', {}, 'Observación'))),
      h('tbody', {}, e.filas.map((fila, i) => h('tr', { class: porFila.has(i) ? 'fila-error' : '' },
        fila.map((valor, j) => h('td', {}, h('input', { type: 'text', value: valor, class: /alumno|nombre|apellido/i.test(e.cabecera[j]) ? 'celda ancha' : 'celda', 'aria-label': `${e.cabecera[j]}, fila ${i + 1}`, autocomplete: 'off',
          oninput: (ev) => { e.filas[i][j] = ev.target.value; marcarEditado(); } }))),
        h('td', {}, (porFila.get(i) || []).join(' ')))))));
  }

  let avisoEditado = null, botonGuardar = null;
  function marcarEditado() {
    if (e.editado) return;
    e.editado = true;
    if (botonGuardar) botonGuardar.disabled = true;
    if (avisoEditado) avisoEditado.hidden = false;
  }

  function pintarResultado() {
    const a = e.analisis;
    const porFila = new Map(), generales = [];
    for (const t of a.errores) {
      const m = /^Fila (\d+):\s*(.*)$/.exec(t);
      if (m) { const i = Number(m[1]) - 2; if (!porFila.has(i)) porFila.set(i, []); porFila.get(i).push(m[2]); } else generales.push(t);
    }
    const hayErrores = a.errores.length > 0;
    const sinNotas = !hayErrores && a.leidas === 0;
    avisoEditado = aviso('alerta', 'Cambiaste datos. Tocá «Revisar de nuevo» para ver cómo queda antes de guardar.');
    avisoEditado.hidden = true;
    botonGuardar = boton(`Guardar como «${etiquetaPeriodo()}» de ${nombreCurso()}`, async () => {
      const r = await post('/api/planillas', { curso_id: Number(selCurso.value), periodo: selPeriodo.value, csv: aCsv(), confirmar: true });
      if (!r.guardada) { e.analisis = r; pintarResultado(); throw new Error('No se guardó: revisá los datos marcados.'); }
      toast(r.completa ? 'Planilla guardada. El curso quedó completo.' : 'Planilla guardada. Quedaron notas sin cargar.');
      e.cabecera = []; e.filas = [];
      resultado.replaceChildren(
        aviso('exito', h('b', {}, r.completa ? 'Planilla guardada: el curso quedó completo.' : 'Planilla guardada, pero quedó incompleta.'),
          h('p', {}, r.completa ? `${seGuardaron(r.leidas)} de ${nombreCurso()} (${etiquetaPeriodo()}). Los alumnos con cambios de estado ya fueron avisados.`
            : `${seGuardaron(r.leidas)}, pero faltan ${plural(r.faltantes.length, 'dato', 'datos')}. Cuando tengas la planilla completa volvé a cargarla: lo que ya está guardado no se pierde.`)),
        boton('Cargar otra planilla', () => { mensaje.replaceChildren(); resultado.replaceChildren(); }, 'borde'));
      if (alGuardar) await alGuardar(r, selPeriodo.value);
    }, '', { disabled: hayErrores || sinNotas });
    const botonRevisar = boton('Revisar de nuevo', revisar, 'borde');
    resultado.replaceChildren(
      hayErrores ? aviso('alerta', h('b', {}, 'Hay datos para corregir antes de guardar'),
        generales.length ? h('ul', {}, generales.map((t) => h('li', {}, t))) : null,
        porFila.size ? h('p', {}, `Las filas con problemas están marcadas en rojo en la tabla de abajo (${porFila.size}). Corregí los datos ahí mismo y tocá «Revisar de nuevo».`) : null)
        : sinNotas ? aviso('alerta', 'No encontré ninguna nota para guardar en la planilla.')
          : aviso('exito', h('b', {}, `Todo en orden: se leyeron ${plural(a.leidas, 'nota', 'notas')}.`), ` El curso tiene ${plural(a.alumnos, 'alumno', 'alumnos')}. Revisá el resumen y guardá.`),
      a.avisos.length ? aviso('', h('ul', {}, a.avisos.map((t) => h('li', {}, t)))) : null,
      a.faltantes.length ? aviso('', h('b', {}, `Faltan ${plural(a.faltantes.length, 'dato', 'datos')}`),
        h('p', {}, 'Una nota que falta no cuenta como desaprobada: el alumno queda «sin datos» en esa materia hasta que se cargue.'),
        h('details', {}, h('summary', {}, 'Ver qué falta'), h('ul', {}, a.faltantes.slice(0, 40).map((t) => h('li', {}, t)), a.faltantes.length > 40 ? h('li', {}, `y ${a.faltantes.length - 40} más…`) : null))) : null,
      a.cambios.length ? [h('h3', {}, 'Notas que ya estaban cargadas y van a cambiar'), tabla([
        { t: 'Alumno', c: (c) => c.alumno }, { t: 'Materia', c: (c) => c.materia }, { t: 'Antes', c: (c) => String(c.antes), num: true }, { t: 'Ahora', c: (c) => String(c.ahora), num: true },
        { t: 'Cargada por', c: (c) => ({ planilla: 'Una planilla', profesor: 'El profesor', examen: 'Un examen' })[c.fuente] || c.fuente }], a.cambios)] : null,
      avisoEditado,
      seccion('Ver y corregir las notas leídas', [grilla(porFila)], { abierta: hayErrores, nota: plural(e.filas.length, 'fila', 'filas') }),
      h('div', { class: 'acciones' }, botonGuardar, botonRevisar));
  }

  const alCambiar = () => { botonModelo.disabled = !selCurso.value; if (e.filas.length) revisar(); };
  selCurso.addEventListener('change', () => { e.cursoAuto = false; });   // si lo cambia la persona, ya es su elección
  selCurso.addEventListener('change', alCambiar);
  selPeriodo.addEventListener('change', alCambiar);
  selArchivo.addEventListener('change', alElegirArchivo);

  const nodo = h('div', {},
    h('p', { class: 'suave' }, 'Subí la planilla en Excel o CSV, o una foto o un PDF de la planilla en papel. Si en el archivo figura el curso, lo elijo yo. No se guarda nada hasta que lo revises y lo confirmes.'),
    h('div', { class: 'fila-campos' }, campo('Curso', selCurso), campo('Período', selPeriodo)),
    campo('Archivo de la planilla', selArchivo, 'Excel (.xlsx), CSV, foto (JPG o PNG) o PDF. Una sola planilla por archivo.'),
    h('div', { class: 'acciones', style: 'margin-bottom:12px' }, botonModelo),
    seccion('Otra opción: pegar las filas copiadas desde Excel', [pegado, h('div', { class: 'acciones', style: 'margin-top:8px' }, boton('Revisar lo que pegué', alPegar, 'borde'))], { nota: 'Sin archivo' }),
    mensaje, resultado);
  return { nodo, elegirCurso: (id) => { selCurso.value = String(id); botonModelo.disabled = !selCurso.value; } };
}
