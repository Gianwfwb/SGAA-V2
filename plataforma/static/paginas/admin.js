// Pantallas del director: inicio, cursos, materias, períodos, planillas, estadísticas, configuración e integraciones.
import { aviso, boton, campo, confirmar, consulta, dialogo, etiqueta, fechaCorta, forma, get, h, leerBase64, opcionesCursos, pagina, plural, porAnio, post, put, borrar, seccion,
  seleccion, tabla, tarjeta, todos, toast, vacio, valores } from '../base.js';
import { panelPlanillas, periodosCargables } from './planillas.js';
import { vistaPersonas } from './personas.js';
import { cabeceraPagina, camposDatos, camposDominio, camposNotas, kpi, filaBarra, radiosInstancias, radiosModo, radiosRegimen, resumenEstadisticas, selectorCursos } from './piezas.js';

export const menu = async () => [
  { ruta: '/inicio', texto: 'Inicio', icono: 'inicio' },
  { titulo: 'Personas' },
  { ruta: '/personas/alumnos', texto: 'Alumnos', icono: 'usuarios' },
  { ruta: '/personas/profesores', texto: 'Profesores', icono: 'libro' },
  { ruta: '/personas/preceptores', texto: 'Preceptores', icono: 'perfil' },
  { ruta: '/personas/directivos', texto: 'Directivos', icono: 'escudo' },
  { titulo: 'Académico' },
  { ruta: '/cursos', texto: 'Cursos y divisiones', icono: 'curso' },
  { ruta: '/materias', texto: 'Materias', icono: 'materias' },
  { ruta: '/periodos', texto: 'Períodos y plazos', icono: 'calendario' },
  { titulo: 'Seguimiento' },
  { ruta: '/planillas', texto: 'Planillas de notas', icono: 'planilla' },
  { ruta: '/estadisticas', texto: 'Estadísticas', icono: 'grafico' },
  { ruta: '/cambios', texto: 'Registro de cambios', icono: 'registro' },
  { titulo: 'Institución' },
  { ruta: '/configuracion', texto: 'Configuración institucional', icono: 'ajustes' },
  { ruta: '/integraciones', texto: 'Integraciones', icono: 'plug' },
  { ruta: '/perfil', texto: 'Mi perfil', icono: 'perfil' }
];

export const rutas = [
  { patron: '/inicio', titulo: 'Inicio', vista: (c) => vistaInicio(c) },
  { patron: '/personas/:tipo', titulo: 'Personas', vista: (c) => vistaPersonas(c) },
  { patron: '/cursos', titulo: 'Cursos y divisiones', vista: (c) => vistaCursos(c) },
  { patron: '/materias', titulo: 'Materias', vista: (c) => vistaMaterias(c) },
  { patron: '/periodos', titulo: 'Períodos y plazos', vista: (c) => vistaPeriodos(c) },
  { patron: '/planillas', titulo: 'Planillas de notas', vista: (c) => panelPlanillas(c) },
  { patron: '/estadisticas', titulo: 'Estadísticas', vista: (c) => vistaEstadisticas(c) },
  { patron: '/configuracion', titulo: 'Configuración institucional', vista: (c) => vistaConfiguracion(c) },
  { patron: '/integraciones', titulo: 'Integraciones', vista: () => vistaIntegraciones() }
];

// ---------- Inicio ----------
async function vistaInicio(ctx) {
  const [est, cursos, materias, plazos, profesores, preceptores] = await Promise.all([
    get('/api/estadisticas'), get('/api/cursos'), get('/api/materias'), get('/api/plazos'),
    consulta('/api/usuarios', { r: 'profesor' }), consulta('/api/usuarios', { r: 'preceptor' })]);
  const pasos = [
    ['Creá los cursos de cada año', cursos.length > 0, '/cursos'],
    ['Asigná las materias a los cursos', materias.length > 0, '/materias'],
    ['Cargá a los profesores y asignalos a sus materias', profesores.total > 0 && materias.some((m) => m.profesor_id), '/personas/profesores'],
    ['Cargá a los preceptores', preceptores.total > 0, '/personas/preceptores'],
    ['Importá a los alumnos', est.alumnos > 0, '/personas/alumnos'],
    ['Fijá las fechas límite de las planillas de notas', plazos.length > 0, '/periodos']
  ];
  const hechos = pasos.filter((p) => p[1]).length;
  return [
    h('div', { class: 'cuadricula' }, kpi(est.alumnos, 'Alumnos', 'marca-azul'), kpi(profesores.total, 'Profesores'), kpi(preceptores.total, 'Preceptores'), kpi(cursos.length, 'Cursos'),
      kpi(est.con_pendientes, 'Alumnos con materias pendientes'), kpi(est.con_previas, 'Alumnos con materias previas')),
    hechos < pasos.length ? tarjeta(h('h2', {}, `Primeros pasos: ${hechos} de ${pasos.length}`), h('p', { class: 'suave' }, 'Seguí este orden para dejar la escuela lista.'),
      h('ol', { style: 'padding-left:1.2em;margin:0' }, pasos.map(([texto, listo, ruta]) => h('li', { style: 'margin-bottom:8px' },
        listo ? etiqueta('Listo', 'ok') : etiqueta('Falta', 'pendiente'), ' ', h('a', { href: '#' + ruta }, texto))))) : null,
    h('div', { class: 'cuadricula ancha' },
      tarjeta(h('h3', {}, 'Planillas de notas cargadas'), ...(est.planillas.length ? est.planillas.map((p) => filaBarra(p.etiqueta, p.cargadas, p.total, `${p.cargadas}/${p.total}`)) : [h('p', { class: 'suave' }, 'Todavía no hay cursos.')]),
        h('a', { href: '#/planillas' }, 'Ver el estado de cada curso')),
      tarjeta(h('h3', {}, 'Materias con más alumnos que adeudan'), ...(est.por_materia.length ? est.por_materia.slice(0, 5).map((m) => filaBarra(m.nombre, m.alumnos, Math.max(...est.por_materia.map((x) => x.alumnos)))) : [h('p', { class: 'suave' }, 'Nadie adeuda materias por ahora.')]),
        h('a', { href: '#/estadisticas' }, 'Ver todas las estadísticas')))
  ];
}

// ---------- Cursos y divisiones ----------
async function vistaCursos(ctx) {
  const [cursos, cfg] = await Promise.all([get('/api/cursos'), get('/api/configuracion')]);
  const anios = cfg.anios;
  const porAn = porAnio(cursos);
  const cuenta = (n) => porAn.find((g) => g.anio === n)?.cursos.length || 0;
  const usaLetras = cursos.some((c) => c.division && !/^\d+$/.test(c.division));

  const generar = () => {
    const entradas = Array.from({ length: anios }, (_, i) => h('input', { type: 'number', min: 0, max: 20, value: cuenta(i + 1) || '', placeholder: '0', 'data-division': '1', 'aria-label': `Divisiones de ${i + 1}.º año` }));
    return forma(async (d, f) => {
      const r = await post('/api/cursos/generar', { divisiones: entradas.map((i) => Number(i.value) || 0), nombres: d.nombres });
      toast(r.mensaje);
      ctx.irAhora('/cursos');
    },
    h('p', { class: 'suave' }, 'Escribí cuántas divisiones tiene cada año y se crean todas juntas: si ponés 7 en 1.º año, se crean 1.º 1.ª, 1.º 2.ª… hasta 1.º 7.ª. Los cursos que ya existen no se tocan ni se duplican.'),
    h('div', { class: 'fila-campos' }, entradas.map((e, i) => campo(`${i + 1}.º año`, e))),
    campo('Nombre de las divisiones', seleccion('nombres', [['numeros', 'Con números: 1.º 1.ª, 1.º 2.ª…'], ['letras', 'Con letras: 1.º A, 1.º B…']], usaLetras ? 'letras' : 'numeros')),
    h('button', { class: 'boton', type: 'submit' }, 'Crear los cursos que faltan'));
  };

  const cantidadAnios = () => forma(async (d) => {
    await put('/api/configuracion', { anios: Number(d.anios) });
    toast('Cantidad de años guardada.');
    await ctx.recargarYo();
  }, h('div', { class: 'filtros' }, campo('¿Cuántos años tiene la escuela?', h('input', { type: 'number', name: 'anios', min: 1, max: 8, value: anios, required: true }), 'Por ejemplo 6 si va de 1.º a 6.º.'),
  h('button', { class: 'boton borde', type: 'submit' }, 'Guardar')));

  const suelto = () => forma(async (d) => {
    await post('/api/cursos', { anio: Number(d.anio), division: d.division.trim() });
    toast('Curso creado.');
    ctx.irAhora('/cursos');
  }, h('div', { class: 'filtros' }, campo('Año', seleccion('anio', Array.from({ length: anios }, (_, i) => [i + 1, `${i + 1}.º año`]))),
  campo('División', h('input', { type: 'text', name: 'division', required: true, maxlength: 3, placeholder: '1 o A' })), h('button', { class: 'boton borde', type: 'submit' }, 'Agregar el curso')));

  const ficha = (k) => h('span', { class: 'curso-ficha' }, h('b', {}, k.nombre), h('small', {}, `${plural(k.alumnos, 'alumno', 'alumnos')} · ${plural(k.materias, 'materia', 'materias')}`),
    !k.alumnos && !k.materias ? h('button', { class: 'icono-boton', type: 'button', 'aria-label': `Borrar ${k.nombre}`, title: 'Borrar el curso (está vacío)', onclick: async () => {
      if (!(await confirmar(`Se borra el curso ${k.nombre}, que no tiene alumnos ni materias.`, { titulo: 'Borrar el curso', texto: 'Borrar', peligro: true }))) return;
      await borrar(`/api/cursos/${k.id}`);
      toast('Curso borrado.');
      ctx.irAhora('/cursos');
    } }, '✕') : null);

  return [
    h('div', { class: 'cuadricula' }, kpi(anios, 'Años de la escuela', 'marca-azul'), kpi(cursos.length, 'Cursos'), kpi(cursos.reduce((n, k) => n + k.alumnos, 0), 'Alumnos en cursos')),
    seccion('Crear cursos por año', generar, { nota: 'Todos los cursos de golpe' }),
    seccion('Cantidad de años de la escuela', cantidadAnios, { nota: `Hoy: ${anios}` }),
    seccion('Agregar un curso suelto', suelto, { nota: 'Por ejemplo, 4.º 9.ª' }),
    h('h2', {}, 'Cursos por año'),
    porAn.length ? porAn.map((g) => seccion(g.titulo, [h('div', { class: 'lista-cursos' }, g.cursos.map(ficha))],
      { abierta: true, nota: `${plural(g.cursos.length, 'curso', 'cursos')} · ${plural(g.cursos.reduce((n, k) => n + k.alumnos, 0), 'alumno', 'alumnos')}` })) : vacio('Todavía no hay cursos', 'Abrí «Crear cursos por año» y escribí cuántas divisiones tiene cada año.')
  ];
}

// ---------- Materias ----------
async function vistaMaterias(ctx) {
  const [cursos, materias, catalogo, profesores, opciones] = await Promise.all([get('/api/cursos'), get('/api/materias'), get('/api/catalogo'), todos('/api/usuarios', { r: 'profesor' }), get('/api/opciones')]);
  const activos = profesores.filter((p) => p.activo);
  const opcionesProfesor = (sinTexto) => [['', sinTexto], ...activos.map((p) => [p.id, p.nombre])];
  const titulosModo = Object.fromEntries(opciones.modos.map((m) => [m.clave, m.titulo]));
  const inst = ctx.yo.inst;

  const asignar = () => {
    const nombres = catalogo.map((g) => g.nombre);
    const elegidas = new Set();
    const lista = h('div', { class: 'seleccion-cursos' });
    const resumen = h('p', { class: 'aviso' });
    const selector = selectorCursos(cursos);
    const otra = h('input', { type: 'text', placeholder: 'Otra materia', maxlength: 80, 'aria-label': 'Nombre de otra materia' });
    const actualizar = () => {
      const m = elegidas.size, k = selector.elegidos().length;
      resumen.textContent = m && k ? `Se van a crear hasta ${plural(m * k, 'materia', 'materias')} (${plural(m, 'materia', 'materias')} × ${plural(k, 'curso', 'cursos')}). Las que ya existen no se duplican.`
        : 'Elegí al menos una materia y un curso.';
    };
    const pintar = () => {
      lista.replaceChildren(...nombres.map((n) => h('label', {}, h('input', { type: 'checkbox', checked: elegidas.has(n), onchange: (e) => { e.target.checked ? elegidas.add(n) : elegidas.delete(n); actualizar(); } }), n)));
    };
    selector.alCambiar(actualizar);
    const profesor = seleccion('profesor_id', opcionesProfesor('Sin asignar por ahora'));
    pintar();
    actualizar();
    return forma(async (d) => {
      if (!elegidas.size) throw new Error('Elegí al menos una materia.');
      if (!selector.elegidos().length) throw new Error('Elegí al menos un curso.');
      const r = await post('/api/materias/asignar', { nombres: [...elegidas], curso_ids: selector.elegidos(), profesor_id: d.profesor_id ? Number(d.profesor_id) : null });
      toast(r.mensaje);
      ctx.irAhora('/materias');
    },
    h('h4', {}, '1. ¿Qué materias?'), lista,
    h('div', { class: 'filtros', style: 'margin-top:10px' }, campo('Agregar una materia que no está en la lista', otra),
      boton('Agregar a la lista', () => {
        const n = otra.value.trim().replace(/\s+/g, ' ');
        if (n.length < 2) return;
        if (!nombres.some((x) => x.toLowerCase() === n.toLowerCase())) nombres.push(n);
        elegidas.add(nombres.find((x) => x.toLowerCase() === n.toLowerCase()));
        otra.value = '';
        pintar();
        actualizar();
      }, 'borde')),
    h('h4', {}, '2. ¿En qué cursos?'), selector.nodo,
    h('h4', {}, '3. ¿Quién la dicta? (opcional)'), campo('Profesor', profesor, 'Se asigna el mismo profesor a todas. Después podés cambiarlo curso por curso.'),
    resumen, h('button', { class: 'boton', type: 'submit' }, 'Asignar las materias'));
  };

  const editarCatalogo = () => {
    const caja = h('div', {});
    const pintar = () => caja.replaceChildren(
      h('p', { class: 'suave' }, 'Es la lista de materias que se ofrece al asignar. Quitar una materia del catálogo no la borra de los cursos donde ya está.'),
      h('div', { class: 'chips' }, catalogo.map((g) => h('span', { class: 'chip borra' }, g.nombre, g.cursos ? h('small', {}, `(${g.cursos})`) : null,
        h('button', { type: 'button', 'aria-label': `Quitar ${g.nombre} del catálogo`, onclick: async () => { await borrar(`/api/catalogo/${g.id}`); catalogo.splice(catalogo.indexOf(g), 1); pintar(); } }, '✕')))),
      forma(async (d, f) => { const r = await post('/api/catalogo', { nombre: d.nombre }); catalogo.push({ id: r.id, nombre: d.nombre.trim(), cursos: 0 }); catalogo.sort((a, b) => a.nombre.localeCompare(b.nombre, 'es')); f.reset(); pintar(); },
        h('div', { class: 'filtros', style: 'margin-top:12px' }, campo('Nueva materia del catálogo', h('input', { type: 'text', name: 'nombre', required: true, minlength: 2, maxlength: 80 })), h('button', { class: 'boton borde', type: 'submit' }, 'Agregar al catálogo'))),
      boton('Restaurar las materias sugeridas', async () => { const r = await post('/api/catalogo/restaurar'); toast(r.mensaje); ctx.irAhora('/materias'); }, 'borde'));
    pintar();
    return caja;
  };

  // Lista de materias por curso, con filtros y asignación de profesor en lote
  const f = { anio: '', curso: '', materia: '', sinProfesor: false, pagina: 0 };
  const elegidas = new Set();
  const zona = h('div', {});
  const barraLote = h('div', { class: 'aviso', hidden: true });
  const nombresMateria = [...new Set(materias.map((m) => m.nombre))].sort((a, b) => a.localeCompare(b, 'es'));
  const filtroAnio = seleccion('anio', [['', 'Todos los años'], ...porAnio(cursos).filter((g) => g.anio).map((g) => [g.anio, g.titulo])]);
  const filtroCurso = seleccion('curso', [['', 'Todos los cursos'], ...opcionesCursos(cursos)]);
  const filtroMateria = seleccion('materia', [['', 'Todas las materias'], ...nombresMateria.map((n) => [n, n])]);
  const soloSin = h('input', { type: 'checkbox' });
  const PAG = 40;

  const visibles = () => materias.filter((m) => (!f.anio || m.anio === Number(f.anio)) && (!f.curso || m.curso_id === Number(f.curso)) && (!f.materia || m.nombre === f.materia) && (!f.sinProfesor || !m.profesor_id));

  function lote() {
    const sel = seleccion('p', opcionesProfesor('Quitar el profesor'));
    barraLote.hidden = !elegidas.size;
    barraLote.replaceChildren(h('b', {}, plural(elegidas.size, 'materia elegida', 'materias elegidas')), ' → ', sel, ' ',
      boton('Asignar este profesor', async () => {
        const r = await post('/api/materias/profesor', { materia_ids: [...elegidas], profesor_id: sel.value ? Number(sel.value) : null });
        toast(r.mensaje);
        ctx.irAhora('/materias');
      }), ' ', boton('Limpiar la selección', () => { elegidas.clear(); pintarLista(); }, 'borde chico'));
  }

  function criterio(m) {
    const cuerpo = h('div', {}, h('p', {}, `Materia: ${m.nombre} (${m.curso}).`), h('div', { class: 'opciones' }, [['', 'Usar el de la escuela: ' + inst.modo_titulo, ''], ...opciones.modos.map((o) => [o.clave, o.titulo, o.ayuda])].map(([clave, titulo, ayuda]) =>
      h('label', { class: 'opcion' }, h('input', { type: 'radio', name: 'modo', value: clave, checked: (m.modo_propio || '') === clave }), h('div', {}, h('b', {}, titulo), ayuda ? h('small', {}, ayuda) : null)))));
    return dialogo({ titulo: 'Criterio de recuperación de la materia', cuerpo, ancho: true, acciones: [{ texto: 'Cancelar', clase: 'borde', valor: false }, { texto: 'Guardar', accion: async () => {
      await put(`/api/materias/${m.id}/regla`, { modo: valores(cuerpo).modo || null });
      toast('Criterio guardado.');
      ctx.irAhora('/materias');
    } }] });
  }

  function pintarLista() {
    const todas = visibles();
    const desde = f.pagina * PAG;
    const trozo = todas.slice(desde, desde + PAG);
    const todasEnPagina = trozo.length && trozo.every((m) => elegidas.has(m.id));
    zona.replaceChildren(
      tabla([
        { t: h('input', { type: 'checkbox', 'aria-label': 'Elegir todas las de esta página', checked: !!todasEnPagina, onchange: (e) => { trozo.forEach((m) => e.target.checked ? elegidas.add(m.id) : elegidas.delete(m.id)); pintarLista(); } }), c: (m) => h('input', { type: 'checkbox', 'aria-label': `Elegir ${m.nombre} de ${m.curso}`, checked: elegidas.has(m.id), onchange: (e) => { e.target.checked ? elegidas.add(m.id) : elegidas.delete(m.id); lote(); } }) },
        { t: 'Curso', c: (m) => m.curso }, { t: 'Materia', c: (m) => m.nombre },
        { t: 'Profesor', c: (m) => { const s = seleccion('p', opcionesProfesor('Sin profesor'), m.profesor_id || '', { 'aria-label': `Profesor de ${m.nombre} en ${m.curso}` });
          s.addEventListener('change', async () => { try { await post('/api/materias/profesor', { materia_ids: [m.id], profesor_id: s.value ? Number(s.value) : null }); m.profesor_id = s.value ? Number(s.value) : null; toast('Profesor guardado.'); } catch (e) { toast(e.message, 'error'); } });
          return s; } },
        { t: 'Criterio', c: (m) => m.modo_propio ? titulosModo[m.modo_propio] : h('span', { class: 'suave' }, 'El de la escuela') },
        { t: '', acc: true, c: (m) => h('span', { class: 'acciones' }, boton('Criterio', () => criterio(m), 'chico borde'), boton('Quitar', async () => {
          if (!(await confirmar(`Se quita ${m.nombre} de ${m.curso}. Solo se puede si todavía no tiene notas, temas, evaluaciones ni consultas.`, { titulo: 'Quitar la materia', texto: 'Quitar', peligro: true }))) return;
          await borrar(`/api/materias/${m.id}`);
          toast('Materia quitada.');
          ctx.irAhora('/materias');
        }, 'chico peligro')) }
      ], trozo, { vacio: materias.length ? 'Ninguna materia coincide con los filtros.' : 'Todavía no hay materias. Abrí «Asignar materias a varios cursos».' }),
      todas.length > PAG ? pagina({ total: todas.length, pagina: f.pagina, por_pagina: PAG }, (p) => { f.pagina = p; pintarLista(); }) : null);
    lote();
  }
  const filtrar = () => { f.pagina = 0; pintarLista(); };
  filtroAnio.addEventListener('change', () => { f.anio = filtroAnio.value; f.curso = ''; filtroCurso.value = ''; filtrar(); });
  filtroCurso.addEventListener('change', () => { f.curso = filtroCurso.value; filtrar(); });
  filtroMateria.addEventListener('change', () => { f.materia = filtroMateria.value; filtrar(); });
  soloSin.addEventListener('change', () => { f.sinProfesor = soloSin.checked; filtrar(); });
  pintarLista();

  return [
    cabeceraPagina(`${plural(materias.length, 'materia', 'materias')} en ${plural(new Set(materias.map((m) => m.curso_id)).size, 'curso', 'cursos')}`),
    seccion('Asignar materias a varios cursos', asignar, { nota: 'Varias materias en varios cursos, de una vez' }),
    seccion('Catálogo de materias', editarCatalogo, { nota: `${catalogo.length} materias para elegir` }),
    h('div', { class: 'tarjeta' }, h('h2', {}, 'Materias por curso'),
      h('div', { class: 'filtros' }, campo('Año', filtroAnio), campo('Curso', filtroCurso), campo('Materia', filtroMateria), h('label', { class: 'casilla', style: 'margin:0 0 10px' }, soloSin, 'Solo sin profesor')),
      barraLote, zona)
  ];
}

// ---------- Períodos y plazos ----------
async function vistaPeriodos(ctx) {
  const inst = ctx.yo.inst;
  const plazos = Object.fromEntries((await get('/api/plazos')).map((p) => [p.periodo, p]));
  const filas = periodosCargables(inst);
  const fila = ([codigo, nombre]) => {
    const p = plazos[codigo];
    const fecha = h('input', { type: 'date', value: p ? p.limite : '', 'aria-label': `Fecha límite de ${nombre}`, required: true });
    const gracia = h('input', { type: 'number', min: 0, max: 60, value: p ? p.gracia : 0, 'aria-label': `Días de gracia de ${nombre}` });
    const cada = h('input', { type: 'number', min: 1, max: 60, value: p ? p.cada : 3, 'aria-label': `Avisar cada cuántos días, ${nombre}` });
    return { codigo, nombre, p, fecha, gracia, cada };
  };
  const lista = filas.map(fila);
  return [
    tarjeta(h('h2', {}, 'Cómo está armado el año'),
      h('p', {}, h('b', {}, 'Períodos: '), inst.periodos.map((c) => inst.etiquetas[c]).join(', '), '. ', h('b', {}, 'Instancias de recuperación: '), inst.instancias.map((c) => inst.etiquetas[c]).join(', '), '.'),
      h('p', {}, h('b', {}, 'Nota mínima: '), `${inst.minima}`, inst.minima_rec !== inst.minima ? ` (en recuperaciones, ${inst.minima_rec})` : '', '. ', h('b', {}, 'Criterio: '), inst.modo_titulo, '.'),
      h('a', { href: '#/configuracion' }, 'Cambiar el régimen y las reglas en Configuración institucional')),
    tarjeta(h('h2', {}, 'Fechas límite para cargar las planillas'),
      h('p', { class: 'suave' }, 'Es el último día para cargar la planilla de notas de cada curso. Pasada la fecha (más los días de gracia) la planilla figura como vencida y se avisa a los preceptores cada tanto; si sigue sin cargarse, también a la dirección.'),
      tabla([
        { t: 'Período', c: (x) => x.nombre }, { t: 'Fecha límite', c: (x) => x.fecha }, { t: 'Días de gracia', c: (x) => x.gracia }, { t: 'Avisar cada (días)', c: (x) => x.cada },
        { t: '', acc: true, c: (x) => h('span', { class: 'acciones' }, boton('Guardar', async () => {
          if (!x.fecha.value) throw new Error('Elegí la fecha límite.');
          await put('/api/plazos', { periodo: x.codigo, limite: x.fecha.value, gracia: Number(x.gracia.value) || 0, cada: Number(x.cada.value) || 3 });
          toast(`Plazo de ${x.nombre} guardado.`);
        }, 'chico'), x.p ? boton('Quitar el plazo', async () => { await borrar(`/api/plazos/${x.codigo}`); toast('Plazo quitado.'); ctx.irAhora('/periodos'); }, 'chico borde') : null) }
      ], lista))
  ];
}

// ---------- Estadísticas ----------
async function vistaEstadisticas(ctx) {
  const [cursos, materias] = await Promise.all([get('/api/cursos'), get('/api/materias')]);
  const inst = ctx.yo.inst;
  const estado = { anio: '', curso_id: '', materia: '', estado: '', periodo: '' };
  const zona = h('div', {});
  const nombres = [...new Set(materias.map((m) => m.nombre))].sort((a, b) => a.localeCompare(b, 'es'));
  const controles = {
    anio: seleccion('anio', [['', 'Todos los años'], ...porAnio(cursos).filter((g) => g.anio).map((g) => [g.anio, g.titulo])]),
    curso_id: seleccion('curso_id', [['', 'Todos los cursos'], ...opcionesCursos(cursos)]),
    materia: seleccion('materia', [['', 'Todas las materias'], ...nombres.map((n) => [n, n])]),
    estado: seleccion('estado', [['', 'Pendientes y previas'], ['pendiente', 'Solo pendientes'], ['previa', 'Solo previas']]),
    periodo: seleccion('periodo', [['', 'Todos los períodos'], ...inst.periodos.map((p) => [p, inst.etiquetas[p]])])
  };
  async function cargar() { zona.replaceChildren(resumenEstadisticas(await consulta('/api/estadisticas', estado))); }
  for (const [k, c] of Object.entries(controles)) c.addEventListener('change', () => { estado[k] = c.value; cargar().catch((e) => toast(e.message, 'error')); });
  await cargar();
  return [h('div', { class: 'tarjeta' }, h('div', { class: 'filtros' }, campo('Año', controles.anio), campo('Curso', controles.curso_id), campo('Materia', controles.materia), campo('Estado', controles.estado), campo('Período de las planillas', controles.periodo))), zona];
}

// ---------- Configuración institucional ----------
function contraste(color) {
  const f = (v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  const [r, g, b] = [1, 3, 5].map((i) => f(parseInt(color.slice(i, i + 2), 16) / 255));
  return 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05);
}

async function vistaConfiguracion(ctx) {
  const cfg = await get('/api/configuracion');
  const o = cfg.opciones;
  const guardar = (cuerpoFn, mensaje = 'Se guardaron los cambios.') => async (_, f) => {
    const r = await put('/api/configuracion', cuerpoFn(f));
    toast(r.cambios.length ? mensaje : r.mensaje);
    await ctx.recargarYo();
  };
  const num = (v) => (v === '' || v === undefined ? 0 : Number(v));

  const datos = () => forma(guardar((f) => { const v = valores(f); return { localidad: v.localidad, provincia: v.provincia, modalidad: v.modalidad, contacto: v.contacto, anios: Number(v.anios) }; }),
    campo('Nombre de la institución', h('input', { type: 'text', value: cfg.nombre, disabled: true }), 'Solo quien administra la plataforma puede cambiarlo.'),
    camposDatos(cfg),
    campo('Cantidad de años', h('input', { type: 'number', name: 'anios', min: Math.max(1, cfg.anio_maximo_en_uso), max: 8, value: cfg.anios, required: true }), cfg.anio_maximo_en_uso ? `Hay cursos hasta ${cfg.anio_maximo_en_uso}.º año.` : ''),
    h('button', { class: 'boton', type: 'submit' }, 'Guardar los datos'));

  const regimen = () => forma(guardar((f) => ({ regimen: valores(f).regimen })),
    cfg.tiene_notas ? aviso('alerta', h('b', {}, 'Ya hay notas cargadas. '), 'Cambiar los períodos las dejaría sin sentido, así que solo se puede hacer al empezar un ciclo nuevo.') : null,
    h('p', { class: 'suave' }, 'Elegí una sola forma de dividir el año. Cada escuela y cada jurisdicción tiene la suya; esta lista incluye las que se usan hoy.'),
    h('fieldset', { disabled: cfg.tiene_notas, style: 'border:0;padding:0;margin:0' }, radiosRegimen(o, cfg.regimen), h('button', { class: 'boton', type: 'submit' }, 'Guardar el régimen')));

  const reglas = () => forma(guardar((f) => { const v = valores(f); return { minima: Number(v.minima), minima_rec: num(v.minima_rec), modo: v.modo, instancias: v.instancias }; }),
    camposNotas(cfg), h('h4', {}, 'Criterio de recuperación'), radiosModo(o, cfg.modo), h('h4', {}, 'Instancias de recuperación'), radiosInstancias(o, cfg.instancias),
    h('button', { class: 'boton', type: 'submit' }, 'Guardar las reglas'));

  const correo = () => forma(guardar((f) => { const v = valores(f); return { dominio: v.dominio, exigir_dominio: v.exigir_dominio }; }), ...camposDominio(cfg), h('button', { class: 'boton', type: 'submit' }, 'Guardar'));

  const identidad = () => {
    const color = h('input', { type: 'color', name: 'color', value: cfg.color || '#0b2559', 'aria-label': 'Color principal' });
    const lectura = h('span', { class: 'suave' });
    const mirar = () => { const c = contraste(color.value); lectura.textContent = c >= 4.5 ? `Contraste con el texto blanco: ${c.toFixed(1)} a 1. Se lee bien.` : `Contraste con el texto blanco: ${c.toFixed(1)} a 1. Es muy claro: el texto blanco no se leería bien.`; };
    color.addEventListener('input', mirar);
    mirar();
    const archivo = h('input', { type: 'file', accept: 'image/png,image/jpeg,image/webp', 'aria-label': 'Logo de la institución' });
    return h('div', {},
      forma(guardar((f) => ({ color: valores(f).color })), h('div', { class: 'filtros' }, campo('Color principal', color), h('div', {}, lectura)),
        h('div', { class: 'acciones' }, h('button', { class: 'boton', type: 'submit' }, 'Guardar el color'), boton('Volver al azul marino', async () => { await put('/api/configuracion', { color: '' }); toast('Color restablecido.'); await ctx.recargarYo(); }, 'borde'))),
      h('h4', { style: 'margin-top:18px' }, 'Logo'),
      cfg.tiene_logo ? h('p', {}, h('img', { src: '/api/logo?v=' + Date.now(), alt: 'Logo actual', style: 'max-height:72px;max-width:240px;background:#fff;border:1px solid var(--c-borde);border-radius:8px;padding:6px' })) : h('p', { class: 'suave' }, 'Todavía no cargaste un logo.'),
      campo('Elegí una imagen PNG, JPG o WebP de hasta 400 KB', archivo),
      h('div', { class: 'acciones' }, boton('Subir el logo', async () => {
        const a = archivo.files[0];
        if (!a) throw new Error('Elegí primero una imagen.');
        if (a.size > 400_000) throw new Error('El logo pesa demasiado: el máximo es 400 KB.');
        await put('/api/configuracion/logo', { tipo: a.type, datos: await leerBase64(a) });
        toast('Logo guardado.');
        await ctx.recargarYo();
      }), cfg.tiene_logo ? boton('Quitar el logo', async () => { await borrar('/api/configuracion/logo'); toast('Logo quitado.'); await ctx.recargarYo(); }, 'borde') : null));
  };

  const ciclo = () => forma(async (d, f) => {
    const r = await post('/api/ciclo', { confirmacion: d.confirmacion });
    toast(r.mensaje);
    f.reset();
  }, h('p', {}, 'Al empezar un año nuevo se reinicia el seguimiento de las planillas: se borran el registro de planillas cargadas y las fechas límite. ',
    h('b', {}, 'No se borran los alumnos, las materias ni las notas'), ' (las materias previas siguen vigentes).'),
  h('p', { class: 'suave' }, 'Después importá la lista actualizada de alumnos (los que cambian de curso se pasan solos) y volvé a fijar las fechas límite.'),
  campo('Para confirmar, escribí NUEVO CICLO', h('input', { type: 'text', name: 'confirmacion', required: true, autocomplete: 'off' })),
  h('button', { class: 'boton peligro', type: 'submit' }, 'Iniciar un ciclo nuevo'));

  return [
    seccion('Datos de la institución', datos, { abierta: true }),
    seccion('Períodos del año', regimen, { nota: cfg.periodos_etiquetas.map((p) => p.etiqueta).join(' · ') }),
    seccion('Notas y recuperación', reglas, { nota: `Mínima ${cfg.minima}` }),
    seccion('Correo y registro', correo, { nota: cfg.dominio ? '@' + cfg.dominio : 'Sin dominio' }),
    seccion('Identidad visual', identidad, { nota: 'Color y logo' }),
    seccion('Nuevo ciclo lectivo', ciclo, { nota: 'Al empezar el año' })
  ];
}

// ---------- Integraciones ----------
async function vistaIntegraciones() {
  const s = await get('/api/integraciones');
  const ficha = (titulo, estado, texto) => tarjeta(h('div', { class: 'barra-pagina', style: 'margin-bottom:6px' }, h('h3', { style: 'margin:0;flex:1' }, titulo), estado), h('p', { class: 'suave', style: 'margin:0' }, texto));
  return [
    h('p', { class: 'suave' }, 'Acá se ve qué está conectado de verdad. Lo que no está disponible lo dice sin disimular.'),
    h('div', { class: 'cuadricula ancha' },
      ficha('Importación desde Excel o CSV', etiqueta('Disponible', 'ok'), 'Funciona hoy para alumnos, profesores, preceptores y directivos, y para las planillas de notas.'),
      ficha('Lectura de planillas con IA y asistente de estudio', s.ia ? etiqueta('Conectado', 'ok') : etiqueta('No configurado', 'neutra'),
        s.ia ? 'Se pueden leer fotos y PDF de planillas, y los alumnos tienen su asistente de estudio.' : 'Quien administra la plataforma tiene que cargar la clave del servicio de IA en el servidor. Mientras tanto, las planillas se cargan por Excel, CSV o pegando el texto.'),
      ficha('Correo electrónico', s.correo === 'smtp' ? etiqueta('Conectado', 'ok') : s.correo === 'consola' ? etiqueta('Solo de prueba', 'alerta') : etiqueta('No configurado', 'neutra'),
        s.correo === 'smtp' ? 'Los códigos de verificación y de recuperación se envían por correo.' : s.correo === 'consola' ? 'Los códigos no se envían a nadie: quedan escritos en los registros del servidor. Sirve para probar.' : 'Sin correo no se puede recuperar la contraseña ni verificar el correo al registrarse.'),
      ficha('Google Classroom', etiqueta('No conectado', 'neutra'), 'Todavía no está implementado. Hace falta un proyecto de Google Cloud con credenciales OAuth y la verificación de Google; cuando esté, se podrán importar alumnos y cursos desde Classroom. Hoy no se simula ninguna conexión.'))
  ];
}
