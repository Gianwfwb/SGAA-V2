// Listas de personas del director (alumnos, profesores, preceptores, directivos) con alta individual e importación por tipo.
import { aviso, boton, campo, confirmar, consulta, copiar, debounce, descargar, dialogo, etiqueta, forma, get, h, leerBase64, opcionesCursos, pagina, plural, post, put, api,
  seccion, seleccion, tabla, tarjeta, toast, valores, vacio, porAnio } from '../base.js';
import { cabeceraPagina, descargarCodigos, imprimirTarjetas, kpi } from './piezas.js';

export const TIPOS = {
  alumnos: {
    rol: 'alumno', titulo: 'Alumnos', uno: 'alumno', agregar: 'Agregar un alumno',
    obligatorias: ['Nombre y apellido (en dos columnas o juntas)', 'DNI', 'Curso: como «1°1» o en dos columnas, Año y División'], opcionales: ['Correo electrónico']
  },
  profesores: {
    rol: 'profesor', titulo: 'Profesores', uno: 'profesor', agregar: 'Agregar un profesor',
    obligatorias: ['Nombre y apellido (en dos columnas o juntas)', 'DNI'], opcionales: ['Materia', 'Curso o cursos donde dicta (por ejemplo «1°1, 1°2»)', 'Correo electrónico'],
    nota: 'Si el archivo trae materia y cursos, el profesor queda asignado automáticamente. Los alumnos no llevan año ni división acá.'
  },
  preceptores: {
    rol: 'preceptor', titulo: 'Preceptores', uno: 'preceptor', agregar: 'Agregar un preceptor',
    obligatorias: ['Nombre y apellido (en dos columnas o juntas)', 'DNI'], opcionales: ['Curso o cursos de referencia (quedan fijados)', 'Correo electrónico']
  },
  directivos: {
    rol: 'admin', titulo: 'Directivos', uno: 'directivo', agregar: 'Agregar un directivo',
    obligatorias: ['Nombre y apellido (en dos columnas o juntas)', 'DNI'], opcionales: ['Correo electrónico']
  }
};

const MAX_ARCHIVO = 5_000_000;

// Ventana con el código de una persona recién cargada.
function mostrarCodigo(fila, institucion) {
  const [dni, apellido, nombre, codigo, curso] = fila;
  return dialogo({
    titulo: 'Código de activación',
    cuerpo: h('div', {},
      h('p', {}, h('b', {}, `${apellido} ${nombre}`.trim()), curso ? ` · ${curso}` : '', ` · DNI ${dni}`),
      h('p', {}, h('span', { class: 'codigo-grande' }, codigo)),
      h('p', { class: 'suave' }, 'Entregáselo en mano. La persona entra a la plataforma, toca «Registrarme» y escribe su DNI y este código. Se usa una sola vez y se ve solo ahora.')),
    acciones: [
      { texto: 'Copiar el código', clase: 'borde', accion: async () => { await copiar(codigo); return false; } },
      { texto: 'Imprimir la tarjeta', clase: 'borde', accion: async () => { imprimirTarjetas([fila], institucion); return false; } },
      { texto: 'Cerrar' }]
  });
}

// ---------- Importador (3 pasos) ----------
function importador(tipo, T, ctx, alTerminar) {
  const caja = h('div', {});
  let archivo = null;
  let mapeo = null;
  let regenerar = false;
  const institucion = ctx.yo.inst.nombre;

  const pasos = (n) => h('div', { class: 'pasos' }, ['Elegir el archivo', 'Revisar', 'Listo'].map((t, i) => h('div', { class: 'paso' + (i + 1 === n ? ' activo' : '') }, h('b', {}, String(i + 1)), t)));

  async function bajarPlantilla(formato) {
    const r = await api(`/api/importar/plantilla/${tipo}?formato=${formato}`, { crudo: true });
    descargar(`plantilla_${tipo}.${formato}`, await r.blob());
  }

  function paso1(error = '') {
    const entrada = h('input', { type: 'file', accept: '.xlsx,.csv,.txt', 'aria-label': 'Archivo con la lista de personas' });
    entrada.addEventListener('change', async () => {
      const f = entrada.files[0];
      if (!f) return;
      if (f.size > MAX_ARCHIVO) return paso1('El archivo es demasiado grande: el máximo es 5 MB.');
      try {
        archivo = { nombre: f.name, datos: await leerBase64(f) };
        mapeo = null;
        regenerar = false;
        await analizar();
      } catch (e) { paso1(e.message); }
    });
    caja.replaceChildren(pasos(1),
      error ? h('div', { class: 'error', role: 'alert' }, error) : null,
      aviso('', h('b', {}, 'Esto carga personas, no notas. '), 'Las calificaciones se cargan en «Planillas de notas».'),
      h('div', { class: 'cuadricula ancha' },
        tarjeta(h('h4', {}, 'Columnas obligatorias'), h('ul', {}, T.obligatorias.map((x) => h('li', {}, x)))),
        tarjeta(h('h4', {}, 'Columnas opcionales'), h('ul', {}, T.opcionales.map((x) => h('li', {}, x))))),
      T.nota ? h('p', { class: 'suave' }, T.nota) : null,
      h('p', { class: 'suave' }, 'No importa el orden de las columnas ni si hay títulos arriba del encabezado: la plataforma busca la fila de títulos y reconoce los nombres más comunes. Después podés ajustar lo que no haya entendido.'),
      h('div', { class: 'acciones', style: 'margin-bottom:14px' }, boton('Descargar plantilla de Excel', () => bajarPlantilla('xlsx'), 'borde'), boton('Descargar plantilla CSV', () => bajarPlantilla('csv'), 'borde')),
      campo('Elegí tu archivo (Excel .xlsx o CSV)', entrada));
  }

  async function analizar() {
    const r = await post('/api/importar', { tipo, archivo: archivo.nombre, datos: archivo.datos, mapeo, confirmar: false });
    paso2(r);
  }

  function selectoresColumnas(r) {
    const crear = (clave, titulo) => {
      const s = h('select', { name: clave, 'aria-label': titulo }, h('option', { value: '' }, '(No usar)'),
        r.columnas.map((c) => h('option', { value: c, selected: r.mapeo[clave] === c }, c || '(columna sin título)')));
      return campo(titulo, s);
    };
    const principales = r.campos.map((c) => crear(c.clave, c.titulo + (c.obligatorio ? ' *' : '')));
    const extras = [crear('completo', 'Apellido y nombre juntos, en una sola columna')];
    if (r.campos.some((c) => c.clave === 'curso')) extras.push(crear('anio', 'Año (cuando está separado de la división)'), crear('division', 'División (cuando está separada del año)'));
    const nodo = h('div', {}, h('p', { class: 'suave' }, 'Elegí qué columna de tu archivo corresponde a cada dato. Las que dejes en «No usar» se ignoran.'),
      h('div', { class: 'fila-campos' }, principales),
      h('details', {}, h('summary', { style: 'cursor:pointer;margin-bottom:10px' }, 'Más opciones de columnas'), h('div', { class: 'fila-campos' }, extras)),
      boton('Volver a analizar con estas columnas', async () => {
        const nuevo = {};
        for (const s of nodo.querySelectorAll('select')) if (s.value) nuevo[s.name] = s.value;
        mapeo = nuevo;
        await analizar();
      }, 'borde'));
    return nodo;
  }

  function paso2(r) {
    const conCurso = r.campos.some((c) => c.clave === 'curso');
    const conMateria = r.campos.some((c) => c.clave === 'materia');
    const estadoFila = (e) => ({ nuevo: etiqueta('Nuevo', 'ok'), existe: etiqueta('Ya estaba', 'neutra'), cambia: etiqueta('Cambia de curso', 'pendiente'), error: etiqueta('Error', 'alerta') })[e];
    const hacerAlgo = r.nuevos || r.cambian || r.asignaciones;
    const pendientes = r.filas.filter((f) => f.estado === 'existe').length;
    const check = h('input', { type: 'checkbox', checked: regenerar, onchange: (e) => { regenerar = e.target.checked; actualizar(); } });
    const botonImportar = boton('', () => importar(), '');
    const resumen = h('p', {});
    function actualizar() {
      const partes = [];
      if (r.nuevos) partes.push(`${plural(r.nuevos, 'persona nueva', 'personas nuevas')}`);
      if (r.cambian) partes.push(`${plural(r.cambian, 'alumno cambia', 'alumnos cambian')} de curso`);
      if (r.asignaciones) partes.push(`${plural(r.asignaciones, 'materia asignada', 'materias asignadas')}`);
      resumen.textContent = partes.length ? 'Se van a cargar: ' + partes.join(', ') + '.' : (regenerar ? 'Se van a generar códigos nuevos para quienes todavía no se registraron.' : 'No hay nada nuevo para cargar con este archivo.');
      botonImportar.textContent = 'Confirmar e importar';
      botonImportar.disabled = !(hacerAlgo || regenerar);
    }
    caja.replaceChildren(pasos(2),
      h('div', { class: 'cuadricula' }, kpi(r.nuevos, 'Personas nuevas', r.nuevos ? 'marca-azul' : ''), kpi(r.existentes, 'Ya estaban cargadas'),
        conCurso ? kpi(r.cambian, 'Cambian de curso') : null, conMateria ? kpi(r.asignaciones, 'Materias asignadas') : null, kpi(r.errores.length, 'Filas con error')),
      r.errores.length ? aviso('alerta', h('b', {}, 'Hay datos para revisar. '), r.faltan ? '' : 'Esas filas no se van a importar; podés corregirlas en el archivo y subirlo de nuevo.',
        h('ul', {}, r.errores.slice(0, 8).map((e) => h('li', {}, e)), r.errores.length > 8 ? h('li', {}, `…y ${r.errores.length - 8} más.`) : null)) : null,
      r.avisos.length ? aviso('', h('ul', {}, r.avisos.slice(0, 8).map((e) => h('li', {}, e)))) : null,
      seccion('Ajustar columnas', [selectoresColumnas(r)], { abierta: !!r.faltan, clase: 'interno', nota: r.faltan ? 'Faltan columnas' : 'Si algo no se entendió bien, corregilo acá' }),
      r.filas.length ? h('div', {}, h('h4', {}, 'Vista previa'), tabla([
        { t: 'Fila', num: true, c: (f) => f.fila }, { t: 'Nombre', c: (f) => f.nombre }, { t: 'DNI', c: (f) => h('span', { class: 'nw' }, f.dni) },
        ...(conCurso ? [{ t: 'Curso', c: (f) => h('span', { class: tipo === 'alumnos' ? 'nw' : '' }, f.curso || '—') }] : []), ...(conMateria ? [{ t: 'Materia', c: (f) => f.materia || '—' }] : []),
        { t: 'Correo', c: (f) => f.correo || '—' }, { t: 'Qué pasa', c: (f) => h('span', {}, estadoFila(f.estado), f.motivo ? h('small', {}, ' ' + f.motivo) : null) }
      ], r.filas.slice(0, 100)), r.filas.length > 100 ? h('p', { class: 'suave' }, `Se muestran las primeras 100 filas de ${r.filas.length}.`) : null) : null,
      pendientes ? h('label', { class: 'casilla', style: 'margin-top:14px' }, check, h('span', {}, 'Generar un código nuevo también para los que ya estaban cargados y todavía no se registraron')) : null,
      resumen,
      h('div', { class: 'acciones' }, boton('Elegir otro archivo', () => paso1(), 'borde'), botonImportar));
    actualizar();
  }

  async function importar() {
    const r = await post('/api/importar', { tipo, archivo: archivo.nombre, datos: archivo.datos, mapeo, confirmar: true, regenerar });
    paso3(r);
    await alTerminar();
  }

  function paso3(r) {
    caja.replaceChildren(pasos(3),
      aviso('exito', h('b', {}, 'Importación terminada. '), `${plural(r.nuevos, 'persona nueva', 'personas nuevas')}` + (r.cambian ? `, ${plural(r.cambian, 'cambio de curso', 'cambios de curso')}` : '') +
        (r.asignaciones ? `, ${plural(r.asignaciones, 'materia asignada', 'materias asignadas')}` : '') + (r.errores.length ? `. ${plural(r.errores.length, 'fila quedó', 'filas quedaron')} afuera por errores.` : '.')),
      r.codigos.length ? tarjeta(h('h3', {}, 'Códigos de activación'),
        h('p', {}, 'Cada persona se registra con su DNI y su código. ', h('b', {}, 'Se muestran una sola vez'), ': imprimí las tarjetas o descargá la lista antes de salir de esta pantalla.'),
        h('div', { class: 'acciones', style: 'margin-bottom:14px' }, boton('Imprimir las tarjetas', () => imprimirTarjetas(r.codigos, institucion)), boton('Descargar la lista (CSV)', () => descargarCodigos(r.codigos), 'borde')),
        tabla([{ t: 'DNI', c: (f) => f[0] }, { t: 'Apellido', c: (f) => f[1] }, { t: 'Nombre', c: (f) => f[2] }, { t: 'Código', c: (f) => h('span', { class: 'mono' }, f[3]) }, { t: 'Curso', c: (f) => f[4] || '—' }], r.codigos))
        : h('p', {}, 'No hizo falta generar códigos nuevos.'),
      boton('Importar otro archivo', () => paso1(), 'borde'));
  }

  paso1();
  return caja;
}

// ---------- Lista de personas ----------
export async function vistaPersonas(ctx) {
  const tipo = ctx.params.tipo;
  const T = TIPOS[tipo];
  if (!T) throw new Error('Esa lista no existe.');
  ctx.titulo(T.titulo);
  const [cursos, materias] = await Promise.all([get('/api/cursos'), tipo === 'profesores' ? get('/api/materias') : Promise.resolve([])]);
  const institucion = ctx.yo.inst.nombre;
  const estado = { q: '', r: T.rol, curso_id: '', anio: '', materia: '', pagina: 0 };
  const zona = h('div', {});
  const contador = h('span', { class: 'suave' });

  // Filtros: cada tipo muestra solo los que le corresponden.
  const buscar = h('input', { type: 'search', placeholder: 'Nombre o DNI', 'aria-label': 'Buscar por nombre o DNI' });
  const filtroAnio = tipo === 'alumnos' ? seleccion('anio', [['', 'Todos los años'], ...porAnio(cursos).filter((g) => g.anio).map((g) => [g.anio, g.titulo])]) : null;
  const filtroCurso = ['alumnos', 'profesores', 'preceptores'].includes(tipo) ? seleccion('curso', [['', tipo === 'alumnos' ? 'Todos los cursos' : tipo === 'profesores' ? 'Cualquier curso donde dicte' : 'Cualquier curso fijado'], ...opcionesCursos(cursos)]) : null;
  const nombresMateria = [...new Set(materias.map((m) => m.nombre))].sort((a, b) => a.localeCompare(b, 'es'));
  const filtroMateria = tipo === 'profesores' ? seleccion('materia', [['', 'Todas las materias'], ...nombresMateria.map((n) => [n, n])]) : null;

  const opcionesDeCurso = () => {
    if (!filtroCurso) return;
    const anio = filtroAnio ? Number(filtroAnio.value) : 0;
    const lista = anio ? cursos.filter((c) => c.anio === anio) : cursos;
    filtroCurso.replaceChildren(h('option', { value: '' }, 'Todos los cursos'), ...opcionesCursos(lista).map((g) => h('optgroup', { label: g.grupo }, g.items.map((i) => h('option', { value: i[0] }, i[1])))));
    estado.curso_id = '';
  };

  const celdaEstado = (u) => u.yo ? etiqueta('Vos', 'negra') : !u.activo ? etiqueta('Desactivada', 'alerta') : u.sin_activar ? etiqueta('Sin activar', 'sin-activar') : etiqueta('Activa', 'ok');
  const celdaCorreo = (u) => u.email || (u.correo_cargado ? h('span', {}, u.correo_cargado, h('small', {}, ' (cargado por la escuela)')) : '—');

  const cambiarCurso = (u) => {
    const s = seleccion('curso_id', opcionesCursos(cursos), u.curso_id || '');
    return dialogo({
      titulo: 'Cambiar de curso', cuerpo: h('div', {}, h('p', {}, `Elegí el curso nuevo de ${u.nombre}.`), campo('Curso', s)),
      acciones: [{ texto: 'Cancelar', clase: 'borde', valor: false }, { texto: 'Cambiar', accion: async () => { await put(`/api/usuarios/${u.id}`, { curso_id: Number(s.value) }); toast('Curso actualizado.'); await cargar(); } }]
    });
  };

  async function nuevoCodigo(u) {
    const activa = !u.sin_activar;
    if (!(await confirmar(activa
      ? `${u.nombre} ya tiene su cuenta activa. Si generás un código nuevo, pierde su contraseña actual y tiene que volver a registrarse con ese código. Usalo si perdió el acceso o necesita cambiar de correo.`
      : `Se reemplaza el código anterior de ${u.nombre} por uno nuevo.`, { titulo: 'Generar un código nuevo', texto: 'Generar el código', peligro: activa }))) return;
    const r = await post(`/api/usuarios/${u.id}/codigo`);
    await cargar();
    await mostrarCodigo([u.dni, u.nombre, '', r.codigo, u.curso || ''], institucion);
  }

  const acciones = (u) => h('span', { class: 'acciones' },
    tipo === 'alumnos' ? boton('Cambiar de curso', () => cambiarCurso(u), 'chico borde') : null,
    !u.yo && u.dni ? boton('Nuevo código', () => nuevoCodigo(u), 'chico borde') : null,
    u.yo ? null : boton(u.activo ? 'Desactivar' : 'Activar', async () => {
      if (u.activo && !(await confirmar(`${u.nombre} no va a poder ingresar hasta que la actives de nuevo. Sus datos no se borran.`, { titulo: 'Desactivar la cuenta', texto: 'Desactivar', peligro: true }))) return;
      await put(`/api/usuarios/${u.id}`, { activo: !u.activo });
      await cargar();
    }, 'chico ' + (u.activo ? 'peligro' : 'borde')));

  const columnas = () => {
    const base = [{ t: 'Nombre', c: (u) => u.nombre }, { t: 'DNI', c: (u) => h('span', { class: 'nw' }, u.dni || '—') }];
    const cola = [{ t: 'Correo electrónico', c: celdaCorreo }, { t: 'Cuenta', c: celdaEstado }, { t: '', acc: true, c: acciones }];
    if (tipo === 'alumnos') return [...base, { t: 'Curso', c: (u) => h('span', { class: 'nw' }, u.curso || '—') }, ...cola];
    if (tipo === 'profesores') return [...base, { t: 'Materias', c: (u) => (u.materias || '—').split(',').join(', ') }, { t: 'Cursos donde dicta', c: (u) => (u.cursos_dicta || '—').split(',').join(', ') }, ...cola];
    if (tipo === 'preceptores') return [...base, { t: 'Cursos fijados', c: (u) => (u.cursos_fijados || '—').split(',').join(', ') }, ...cola];
    return [...base, ...cola];
  };

  async function cargar() {
    const r = await consulta('/api/usuarios', estado);
    contador.textContent = plural(r.total, T.uno, tipo);
    zona.replaceChildren(tabla(columnas(), r.filas, { vacio: `No hay ${T.titulo.toLowerCase()} que coincidan. Cargalos con «${T.agregar}» o importando un archivo.` }),
      r.total > r.por_pagina ? pagina(r, async (p) => { estado.pagina = p; await cargar(); }) : null);
  }
  const recargar = () => { estado.pagina = 0; return cargar().catch((e) => toast(e.message, 'error')); };
  buscar.addEventListener('input', debounce(() => { estado.q = buscar.value; recargar(); }));
  if (filtroAnio) filtroAnio.addEventListener('change', () => { estado.anio = filtroAnio.value; opcionesDeCurso(); recargar(); });
  if (filtroCurso) filtroCurso.addEventListener('change', () => { estado.curso_id = filtroCurso.value; recargar(); });
  if (filtroMateria) filtroMateria.addEventListener('change', () => { estado.materia = filtroMateria.value; recargar(); });

  // Alta individual
  const formAgregar = () => {
    const cursoCampo = tipo === 'alumnos'
      ? campo('Curso', seleccion('curso_id', [['', 'Elegí un curso'], ...opcionesCursos(cursos)], '', { required: true }), cursos.length ? '' : 'Primero creá los cursos en «Cursos y divisiones».')
      : tipo === 'preceptores' ? campo('Curso de referencia (opcional)', seleccion('curso_id', [['', 'Ninguno por ahora'], ...opcionesCursos(cursos)], '')) : null;
    return forma(async (d, f) => {
      const r = await post('/api/personas', { rol: T.rol, nombre: d.nombre, apellido: d.apellido, dni: d.dni, correo: d.correo || '', curso_id: d.curso_id ? Number(d.curso_id) : null });
      f.reset();
      await cargar();
      if (r.codigos.length) await mostrarCodigo(r.codigos[0], institucion);
      else toast('Esa persona ya estaba cargada: no se duplicó.');
    },
    h('div', { class: 'fila-campos' },
      campo('Nombre', h('input', { type: 'text', name: 'nombre', required: true, autocomplete: 'off' })),
      campo('Apellido', h('input', { type: 'text', name: 'apellido', required: true, autocomplete: 'off' })),
      campo('DNI', h('input', { type: 'text', name: 'dni', required: true, inputmode: 'numeric', autocomplete: 'off' }), 'Solo números, sin puntos.'),
      campo('Correo electrónico (opcional)', h('input', { type: 'email', name: 'correo', autocomplete: 'off' }), 'Si lo cargás, la persona puede registrarse sin código: le llega uno por correo.'),
      cursoCampo),
    h('button', { class: 'boton', type: 'submit' }, T.agregar));
  };

  await cargar();
  return [
    cabeceraPagina(T.titulo, contador),
    seccion(T.agregar, formAgregar, { nota: 'Una sola persona' }),
    seccion(`Importar ${T.titulo.toLowerCase()} desde Excel o CSV`, () => importador(tipo, T, ctx, cargar), { nota: 'Muchas personas a la vez' }),
    h('div', { class: 'tarjeta' }, h('div', { class: 'filtros' }, campo('Buscar', buscar), filtroAnio ? campo('Año', filtroAnio) : null, filtroCurso ? campo(tipo === 'alumnos' ? 'Curso' : tipo === 'profesores' ? 'Curso donde dicta' : 'Curso fijado', filtroCurso) : null,
      filtroMateria ? campo('Materia', filtroMateria) : null), zona)
  ];
}
