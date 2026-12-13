// Pantallas del Owner: panel global, instituciones, usuarios, escuela de demostración, seguridad y configuración global.
import { aviso, boton, campo, confirmar, consulta, copiar, debounce, descargar, dialogo, etiqueta, fechaCorta, fechaHora, forma, get, h, pagina, plural, post, put, borrar, api,
  ROLES, seccion, seleccion, tabla, tarjeta, toast, vacio, valores } from '../base.js';
import { registroDeCambios } from './comun.js';
import { cabeceraPagina, camposDatos, camposDominio, camposNotas, kpi, migas, radiosInstancias, radiosModo, radiosRegimen, resumenEstadisticas } from './piezas.js';

export const menu = async () => [
  { ruta: '/panel', texto: 'Panel global', icono: 'panel' },
  { ruta: '/instituciones', texto: 'Instituciones', icono: 'escuela' },
  { ruta: '/usuarios', texto: 'Usuarios', icono: 'usuarios' },
  { ruta: '/demo', texto: 'Escuela de demostración', icono: 'estrella' },
  { titulo: 'Sistema' },
  { ruta: '/auditoria', texto: 'Seguridad y auditoría', icono: 'escudo' },
  { ruta: '/configuracion', texto: 'Configuración global', icono: 'ajustes' },
  { ruta: '/suscripciones', texto: 'Suscripciones', icono: 'tarjeta' },
  { ruta: '/perfil', texto: 'Mi perfil', icono: 'perfil' }
];

export const rutas = [
  { patron: '/panel', titulo: 'Panel global', vista: (c) => vistaPanel(c) },
  { patron: '/instituciones', titulo: 'Instituciones', vista: (c) => vistaInstituciones(c) },
  { patron: '/instituciones/:id', titulo: 'Institución', vista: (c) => vistaInstitucion(c) },
  { patron: '/usuarios', titulo: 'Usuarios de todas las escuelas', vista: (c) => vistaUsuarios(c) },
  { patron: '/demo', titulo: 'Escuela de demostración', vista: (c) => vistaDemo(c) },
  { patron: '/auditoria', titulo: 'Seguridad y auditoría', vista: (c) => vistaAuditoria(c) },
  { patron: '/configuracion', titulo: 'Configuración global', vista: (c) => vistaConfiguracion(c) },
  { patron: '/suscripciones', titulo: 'Suscripciones', vista: () => vistaSuscripciones() }
];

const ok = (t) => etiqueta(t, 'ok');
const alerta = (t) => etiqueta(t, 'alerta');
const neutro = (t) => etiqueta(t, 'neutra');

// Estado de cada servicio del servidor, dicho tal cual está (nada se simula).
function filasServicios(s) {
  return [
    ['Lectura de planillas con IA y asistente de estudio', s.ia ? ok('Configurado') : neutro('No configurado'),
      s.ia ? 'Listo para usar.' : 'Falta la variable ANTHROPIC_API_KEY en el servidor. Sin ella esas funciones avisan que no están disponibles; la carga por Excel o CSV funciona igual.'],
    ['Envío de correos', s.correo === 'smtp' ? ok('Configurado') : s.correo === 'consola' ? alerta('Solo de prueba') : neutro('No configurado'),
      s.correo === 'smtp' ? 'Los códigos de verificación y de recuperación llegan por correo.'
        : s.correo === 'consola' ? 'Los códigos se escriben en los registros del servidor y no se envían a nadie. Sirve para probar, no para usar con personas reales.'
          : 'Faltan SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD y SMTP_FROM. Sin correo no se puede recuperar la contraseña ni verificar correos.'],
    ['Almacenamiento de los datos', s.almacenamiento === 'disco' ? ok('Permanente') : s.almacenamiento === 'temporal' ? alerta('Temporal') : ok('En esta computadora'),
      s.almacenamiento === 'disco' ? 'La base de datos está en la ruta indicada por DB_PATH.'
        : s.almacenamiento === 'temporal' ? 'Los datos se borran cuando el servidor se reinicia. Sirve para probar. Para usarlo en serio hace falta un disco persistente y la variable DB_PATH.'
          : `La base de datos es el archivo ${s.ruta_base}. Hacé copias de seguridad.`],
    ['Cookies seguras (HTTPS)', s.cookie_segura ? ok('Activadas') : alerta('Desactivadas'),
      s.cookie_segura ? 'La sesión solo viaja por conexiones seguras.' : 'COOKIE_SECURE está en 0: es válido solo para probar en tu propia computadora.'],
    ['Google Classroom', neutro('No conectado'), 'Todavía no está implementado. Requiere un proyecto de Google Cloud con credenciales OAuth que tiene que crear el dueño de la plataforma.'],
    ['Versión publicada', neutro(s.version), `Fecha de esta versión: ${s.fecha}.`]
  ];
}

const tablaServicios = (s) => tabla([{ t: 'Servicio', c: (f) => f[0] }, { t: 'Estado', c: (f) => f[1] }, { t: 'Qué significa', c: (f) => f[2] }], filasServicios(s));

// ---------- Panel global ----------
async function vistaPanel() {
  const p = await get('/api/panel');
  const per = (r) => p.personas[r] || 0;
  return [
    h('div', { class: 'cuadricula' },
      kpi(p.instituciones, 'Instituciones', 'marca-azul'), kpi(per('alumno'), 'Alumnos activos'), kpi(per('profesor'), 'Profesores'), kpi(per('preceptor'), 'Preceptores'),
      kpi(per('admin'), 'Directores'), kpi(p.sin_activar, 'Cuentas sin activar'), kpi(p.demostracion, 'Escuelas de demostración'), kpi(p.suspendidas, 'Instituciones suspendidas')),
    h('div', { class: 'cuadricula' }, kpi(p.cuentas_bloqueadas, 'Cuentas bloqueadas ahora'), kpi(p.sesiones_activas, 'Sesiones abiertas')),
    seccion('Estado del servidor', [tablaServicios(p.servicios)], { abierta: true }),
    seccion('Actividad reciente', [tabla([
      { t: 'Fecha y hora', c: (f) => fechaHora(f.fecha) }, { t: 'Institución', c: (f) => f.institucion || '—' }, { t: 'Persona', c: (f) => f.usuario },
      { t: 'Acción', c: (f) => f.titulo }, { t: 'Detalle', c: (f) => f.detalle }], p.actividad, { vacio: 'Todavía no hay actividad.' })]),
    seccion('Errores del servidor', [tabla([{ t: 'Fecha y hora', c: (f) => fechaHora(f.fecha) }, { t: 'Ruta', c: (f) => h('span', { class: 'mono' }, f.ruta) }, { t: 'Tipo de error', c: (f) => f.tipo }],
      p.errores, { vacio: 'No se registraron errores. Cuando uno ocurre, solo se guarda la ruta y el tipo, nunca datos de las personas.' })])
  ];
}

// ---------- Instituciones ----------
async function vistaInstituciones(ctx) {
  const [lista, opciones] = await Promise.all([get('/api/instituciones'), get('/api/opciones')]);
  return [
    seccion('Añadir institución', () => formularioInstitucion(opciones, ctx), { nota: 'Se abre para completar los datos' }),
    h('div', { class: 'tarjeta' }, h('h2', {}, plural(lista.length, 'institución', 'instituciones')),
      tabla([
        { t: 'Institución', c: (i) => h('a', { href: `#/instituciones/${i.id}` }, i.nombre) },
        { t: 'Lugar', c: (i) => [i.localidad, i.provincia].filter(Boolean).join(', ') || '—' },
        { t: 'Alumnos', num: true, c: (i) => i.alumnos }, { t: 'Profesores', num: true, c: (i) => i.profesores }, { t: 'Preceptores', num: true, c: (i) => i.preceptores },
        { t: 'Directores', num: true, c: (i) => i.directores }, { t: 'Cursos', num: true, c: (i) => i.cursos },
        { t: 'Estado', c: (i) => [i.demo ? etiqueta('Demostración', 'neutra') : null, ' ', i.activa ? ok('Activa') : alerta('Suspendida')] },
        { t: '', acc: true, c: (i) => h('a', { class: 'boton chico borde', href: `#/instituciones/${i.id}` }, 'Ver detalle') }
      ], lista, { vacio: 'Todavía no hay instituciones. Tocá «Añadir institución» para crear la primera.' }))
  ];
}

function formularioInstitucion(opciones, ctx) {
  const anios = h('input', { type: 'number', name: 'anios', min: 1, max: 8, value: 6, required: true });
  const divisiones = h('div', { class: 'fila-campos' });
  const pintarDivisiones = () => {
    const n = Math.min(8, Math.max(1, Number(anios.value) || 1));
    const previos = [...divisiones.querySelectorAll('input')].map((i) => i.value);
    divisiones.replaceChildren(...Array.from({ length: n }, (_, i) => campo(`${i + 1}.º año`,
      h('input', { type: 'number', min: 0, max: 20, placeholder: '0', value: previos[i] ?? '', 'data-division': '1', 'aria-label': `Divisiones de ${i + 1}.º año` }))));
  };
  anios.addEventListener('input', pintarDivisiones);
  pintarDivisiones();
  return forma(async (d, f) => {
    const cuerpo = {
      nombre: d.nombre, localidad: d.localidad || null, provincia: d.provincia || null, modalidad: d.modalidad || null, contacto: d.contacto || null,
      anios: Number(d.anios), divisiones: [...f.querySelectorAll('[data-division]')].map((i) => Number(i.value) || 0), nombres: d.nombres,
      regimen: d.regimen, minima: Number(d.minima), minima_rec: d.minima_rec ? Number(d.minima_rec) : null, modo: d.modo, instancias: d.instancias,
      dominio: d.dominio || null, exigir_dominio: !!f.elements.exigir_dominio.checked, admin_nombre: d.admin_nombre, admin_email: d.admin_email, admin_clave: d.admin_clave
    };
    const r = await post('/api/instituciones', cuerpo);
    toast(`Institución creada con ${plural(r.cursos, 'curso', 'cursos')}.`);
    ctx.ir('/instituciones/' + r.id);
  },
  h('h3', {}, '1. Datos de la institución'),
  campo('Nombre de la institución', h('input', { type: 'text', name: 'nombre', required: true, minlength: 2, autocomplete: 'off' })),
  camposDatos(),
  h('h3', {}, '2. Cursos y divisiones'),
  h('div', { class: 'fila-campos' }, campo('Cantidad de años', anios, 'Por ejemplo 6 si va de 1.º a 6.º.'),
    campo('Nombre de las divisiones', seleccion('nombres', [['numeros', 'Con números: 1.º 1.ª, 1.º 2.ª…'], ['letras', 'Con letras: 1.º A, 1.º B…']], 'numeros'))),
  h('p', { class: 'suave' }, 'Escribí cuántas divisiones (cursos) tiene cada año. Podés dejarlo en blanco y crear los cursos después.'), divisiones,
  h('h3', {}, '3. Períodos y notas'),
  h('p', { class: 'suave' }, 'Elegí cómo divide el año tu escuela. Si tenés dudas, podés cambiarlo más adelante mientras no haya notas cargadas.'),
  radiosRegimen(opciones, 'cuatrimestral'),
  camposNotas({ minima: 6 }),
  h('h4', {}, 'Criterio de recuperación'), radiosModo(opciones, 'todos'),
  h('h4', {}, 'Instancias de recuperación'), radiosInstancias(opciones, 'DIC,FEB'),
  h('h3', {}, '4. Correo de la escuela'), ...camposDominio(),
  h('h3', {}, '5. Director o directora'),
  h('div', { class: 'fila-campos' },
    campo('Nombre y apellido', h('input', { type: 'text', name: 'admin_nombre', required: true, minlength: 2, autocomplete: 'off' })),
    campo('Correo electrónico', h('input', { type: 'email', name: 'admin_email', required: true, autocomplete: 'off' })),
    campo('Contraseña provisoria', h('input', { type: 'text', name: 'admin_clave', required: true, minlength: 10, autocomplete: 'off' }), 'Mínimo 10 caracteres. Pedile que la cambie al ingresar, en «Mi perfil».')),
  h('button', { class: 'boton', type: 'submit' }, 'Crear la institución'));
}

async function vistaInstitucion(ctx) {
  const id = Number(ctx.params.id);
  const [d, opciones] = await Promise.all([get(`/api/instituciones/${id}`), get('/api/opciones')]);
  const a = d.ajustes;
  ctx.titulo(a.nombre);
  const per = (r) => d.personas[r] || 0;

  const dato = (rotulo, valor) => h('div', { class: 'campo' }, h('span', {}, rotulo), h('div', {}, valor || '—'));
  const regimen = opciones.regimenes.find((r) => r.clave === a.regimen);
  const modo = opciones.modos.find((m) => m.clave === a.modo);
  const conjunto = opciones.instancias.find((i) => i.clave === a.instancias);

  const editar = () => {
    const cuerpo = h('div', {},
      campo('Nombre de la institución', h('input', { type: 'text', name: 'nombre', value: a.nombre })), camposDatos(a),
      h('h4', {}, 'Períodos del año'), radiosRegimen(opciones, a.regimen),
      a.tiene_notas ? aviso('alerta', 'Ya hay notas cargadas, así que el régimen de períodos no se puede cambiar.') : null,
      camposNotas(a), h('h4', {}, 'Criterio de recuperación'), radiosModo(opciones, a.modo), h('h4', {}, 'Instancias de recuperación'), radiosInstancias(opciones, a.instancias),
      ...camposDominio(a));
    return dialogo({
      titulo: 'Editar la institución', cuerpo, ancho: true,
      acciones: [{ texto: 'Cancelar', clase: 'borde', valor: false }, {
        texto: 'Guardar los cambios', accion: async () => {
          const v = valores(cuerpo);
          await put(`/api/instituciones/${id}`, {
            nombre: v.nombre, localidad: v.localidad, provincia: v.provincia, modalidad: v.modalidad, contacto: v.contacto, regimen: v.regimen,
            minima: Number(v.minima), minima_rec: v.minima_rec ? Number(v.minima_rec) : 0, modo: v.modo, instancias: v.instancias, dominio: v.dominio, exigir_dominio: v.exigir_dominio
          });
          toast('Se guardaron los cambios.');
          ctx.irAhora(`/instituciones/${id}`);
        }
      }]
    });
  };

  const suspender = async () => {
    const quiere = a.activa;
    if (!(await confirmar(quiere ? 'Nadie de esta institución va a poder ingresar hasta que la reactives. Sus datos no se borran.' : 'Las personas de esta institución van a poder ingresar de nuevo.',
      { titulo: quiere ? 'Suspender la institución' : 'Reactivar la institución', texto: quiere ? 'Suspender' : 'Reactivar', peligro: quiere }))) return;
    await put(`/api/instituciones/${id}`, { activa: !quiere });
    toast(quiere ? 'Institución suspendida.' : 'Institución reactivada.');
    ctx.irAhora(`/instituciones/${id}`);
  };

  const nuevoDirector = forma(async (v, f) => {
    await post(`/api/instituciones/${id}/director`, { nombre: v.nombre, email: v.email, clave: v.clave });
    toast('Director agregado.');
    ctx.irAhora(`/instituciones/${id}`);
  },
  h('div', { class: 'fila-campos' }, campo('Nombre y apellido', h('input', { type: 'text', name: 'nombre', required: true, minlength: 2 })),
    campo('Correo electrónico', h('input', { type: 'email', name: 'email', required: true })),
    campo('Contraseña provisoria', h('input', { type: 'text', name: 'clave', required: true, minlength: 10 }, ), 'Mínimo 10 caracteres.')),
  h('button', { class: 'boton', type: 'submit' }, 'Agregar director'));

  return [
    migas({ texto: 'Instituciones', href: '#/instituciones' }, { texto: a.nombre }),
    cabeceraPagina(a.nombre, a.demo ? etiqueta('Demostración', 'neutra') : null, a.activa ? ok('Activa') : alerta('Suspendida'),
      boton('Editar', editar, 'borde'), boton(a.activa ? 'Suspender' : 'Reactivar', suspender, a.activa ? 'peligro' : '')),
    h('div', { class: 'cuadricula' }, kpi(per('alumno'), 'Alumnos activos', 'marca-azul'), kpi(per('profesor'), 'Profesores'), kpi(per('preceptor'), 'Preceptores'), kpi(per('admin'), 'Directores'),
      kpi(d.sin_activar, 'Sin activar'), kpi(d.cursos_por_anio.reduce((n, g) => n + g.cursos.length, 0), 'Cursos')),
    seccion('Datos y configuración', [h('div', { class: 'fila-campos' },
      dato('Localidad', a.localidad), dato('Provincia', a.provincia), dato('Modalidad', a.modalidad), dato('Contacto', a.contacto), dato('Cantidad de años', String(a.anios)),
      dato('Períodos del año', regimen ? `${regimen.titulo} (${a.periodos_etiquetas.map((p) => p.etiqueta).join(', ')})` : a.periodos),
      dato('Nota mínima', String(a.minima)), dato('Nota mínima en recuperaciones', a.minima_rec ? String(a.minima_rec) : 'La misma'),
      dato('Criterio de recuperación', modo && modo.titulo), dato('Instancias de recuperación', conjunto && conjunto.titulo),
      dato('Dominio de correo', a.dominio ? `${a.dominio}${a.exigir_dominio ? ' (obligatorio)' : ''}` : null), dato('Creada el', a.creada ? fechaCorta(a.creada) : null))], { abierta: true }),
    seccion('Resumen académico', [resumenEstadisticas(d.estadisticas)]),
    seccion('Cursos por año', d.cursos_por_anio.length ? d.cursos_por_anio.map((g) => h('div', { class: 'grupo-anio' }, h('h4', {}, `${g.anio}.º año`),
      h('div', { class: 'lista-cursos' }, g.cursos.map((k) => h('span', { class: 'curso-ficha' }, h('b', {}, k.nombre), h('small', {}, `${plural(k.alumnos, 'alumno', 'alumnos')} · ${plural(k.materias, 'materia', 'materias')}`)))))) : [vacio('Todavía no hay cursos')]),
    seccion('Directores', [tabla([{ t: 'Nombre', c: (x) => x.nombre }, { t: 'Correo', c: (x) => x.email || 'Sin activar' }, { t: 'Estado', c: (x) => x.activo ? ok('Activo') : alerta('Desactivado') },
      { t: '', acc: true, c: (x) => boton(x.activo ? 'Desactivar' : 'Activar', async () => {
        if (x.activo && !(await confirmar(`${x.nombre} no va a poder ingresar.`, { titulo: 'Desactivar la cuenta', texto: 'Desactivar', peligro: true }))) return;
        await put(`/api/owner/usuarios/${x.id}`, { activo: !x.activo });
        ctx.irAhora(`/instituciones/${id}`);
      }, 'chico ' + (x.activo ? 'peligro' : 'borde')) }], d.directores), h('h4', { style: 'margin-top:18px' }, 'Agregar otro director'), nuevoDirector]),
    seccion('Personas de esta institución', [h('p', {}, 'Para ver o desactivar cuentas, buscar por nombre o DNI y cambiar contraseñas, entrá a la lista de usuarios filtrada por esta institución.'),
      h('a', { class: 'boton borde', href: `#/usuarios?inst=${id}` }, 'Ver los usuarios de esta institución')]),
    seccion('Actividad reciente', [tabla([{ t: 'Fecha y hora', c: (f) => fechaHora(f.fecha) }, { t: 'Persona', c: (f) => f.usuario }, { t: 'Acción', c: (f) => f.titulo }, { t: 'Detalle', c: (f) => f.detalle }],
      d.actividad, { vacio: 'Todavía no hay actividad en esta institución.' })])
  ];
}

// ---------- Usuarios ----------
async function vistaUsuarios(ctx) {
  const instituciones = await get('/api/instituciones');
  const estado = { q: '', r: '', inst_id: ctx.q.get('inst') || '', pagina: 0 };
  const buscar = h('input', { type: 'search', placeholder: 'Nombre, DNI o correo', 'aria-label': 'Buscar personas' });
  const rol = seleccion('r', [['', 'Todos los roles'], ['admin', 'Directores'], ['profesor', 'Profesores'], ['preceptor', 'Preceptores'], ['alumno', 'Alumnos']]);
  const inst = seleccion('inst', [['', 'Todas las instituciones'], ...instituciones.map((i) => [i.id, i.nombre])], estado.inst_id);
  const zona = h('div', {});

  const claveNueva = (u) => {
    const cuerpo = h('div', {}, h('p', {}, `Vas a darle una contraseña provisoria a ${u.nombre}. Se cierran sus sesiones abiertas.`),
      campo('Contraseña provisoria', h('input', { type: 'text', name: 'clave', minlength: 10, autocomplete: 'off' }), 'Mínimo 10 caracteres. Pedile que la cambie al ingresar.'));
    return dialogo({ titulo: 'Cambiar la contraseña', cuerpo, acciones: [{ texto: 'Cancelar', clase: 'borde', valor: false }, {
      texto: 'Cambiar', accion: async () => { const r = await put(`/api/owner/usuarios/${u.id}/clave`, { clave: valores(cuerpo).clave }); toast(r.mensaje); } }] });
  };

  async function cargar() {
    const r = await consulta('/api/owner/usuarios', estado);
    zona.replaceChildren(
      tabla([
        { t: 'Nombre', c: (u) => u.nombre }, { t: 'Rol', c: (u) => ROLES[u.rol] }, { t: 'Institución', c: (u) => u.institucion || '—' }, { t: 'Curso', c: (u) => u.curso || '—' },
        { t: 'Correo', c: (u) => u.email || etiqueta('Sin activar', 'sin-activar') }, { t: 'Estado', c: (u) => u.activo ? ok('Activo') : alerta('Desactivado') },
        { t: '', acc: true, c: (u) => h('span', { class: 'acciones' },
          u.email ? boton('Cambiar contraseña', () => claveNueva(u), 'chico borde') : null,
          boton(u.activo ? 'Desactivar' : 'Activar', async () => {
            if (u.activo && !(await confirmar(`${u.nombre} no va a poder ingresar.`, { titulo: 'Desactivar la cuenta', texto: 'Desactivar', peligro: true }))) return;
            await put(`/api/owner/usuarios/${u.id}`, { activo: !u.activo });
            await cargar();
          }, 'chico ' + (u.activo ? 'peligro' : 'borde'))) }
      ], r.filas, { vacio: 'No hay personas que coincidan con la búsqueda.' }),
      r.total > r.por_pagina ? pagina(r, async (p) => { estado.pagina = p; await cargar(); }) : null);
  }
  const recargar = () => { estado.pagina = 0; return cargar().catch((e) => toast(e.message, 'error')); };
  buscar.addEventListener('input', debounce(() => { estado.q = buscar.value; recargar(); }));
  rol.addEventListener('change', () => { estado.r = rol.value; recargar(); });
  inst.addEventListener('change', () => { estado.inst_id = inst.value; recargar(); });
  await cargar();
  return h('div', { class: 'tarjeta' }, h('div', { class: 'filtros' }, campo('Buscar', buscar), campo('Rol', rol), campo('Institución', inst)), zona);
}

// ---------- Escuela de demostración ----------
async function vistaDemo(ctx) {
  const contenedor = h('div', {});
  let recienCreada = null;

  async function pintar() {
    const d = await get('/api/demo');
    if (!d.existe) {
      const clave = h('input', { type: 'text', name: 'clave', value: d.sugerida, required: true, minlength: 10, autocomplete: 'off' });
      contenedor.replaceChildren(tarjeta(h('h2', {}, 'Creá una escuela con datos ficticios'),
        h('p', {}, 'Es una escuela completa para probar todo sin cargar nada a mano: 3 cursos, 22 alumnos (20 con cuenta lista y 2 para probar el registro), 4 profesores, 2 preceptores, 2 directores, notas, planillas, materiales y una evaluación. ',
          'Cada rol tiene una cuenta lista y todas usan la misma contraseña, que elegís vos.'),
        h('p', { class: 'suave' }, 'Los correos terminan en «.test» (no existen en internet) y los DNI empiezan con 999, así que no se puede confundir con datos reales.'),
        forma(async (v) => {
          const r = await post('/api/demo', { clave: v.clave });
          recienCreada = { clave: v.clave, registro: r.registro_prueba };
          await pintar();
        }, campo('Contraseña para todas las cuentas de prueba', clave, 'Se ve en pantalla porque es solo de prueba. Mínimo 10 caracteres.'),
        h('button', { class: 'boton', type: 'submit' }, 'Crear la escuela de demostración'))));
      return;
    }
    const nodos = [];
    if (recienCreada) {
      nodos.push(aviso('exito', h('b', {}, 'Escuela creada. '), 'Anotá esto: se muestra una sola vez.',
        h('ul', {}, h('li', {}, 'Contraseña de todas las cuentas: ', h('span', { class: 'mono' }, recienCreada.clave), ' ', h('button', { class: 'enlace', type: 'button', onclick: () => copiar(recienCreada.clave) }, 'Copiar')),
          ...recienCreada.registro.map((p) => h('li', {}, `Para probar el registro de ${p.nombre}: DNI `, h('span', { class: 'mono' }, p.dni),
            p.correo ? [' y correo ', h('span', { class: 'mono' }, p.correo), ' (no necesita código).'] : [' y código ', h('span', { class: 'mono' }, p.codigo), '.'])))));
    }
    nodos.push(aviso('', 'Todas estas cuentas usan la contraseña que elegiste al crear la escuela. Para probar un rol, cerrá tu sesión de Owner y entrá con ese correo.'));
    const tablaCuentas = (lista) => tabla([
      { t: 'Rol', c: (c) => ROLES[c.rol] }, { t: 'Nombre', c: (c) => c.nombre },
      { t: 'Correo', c: (c) => h('span', {}, h('span', { class: 'mono' }, c.email), ' ', h('button', { class: 'enlace', type: 'button', onclick: () => copiar(c.email) }, 'Copiar')) },
      { t: 'Para qué sirve', c: (c) => c.detalle || c.curso || '—' }], lista);
    nodos.push(tarjeta(h('h2', {}, 'Cuentas listas para probar'), tablaCuentas(d.cuentas.filter((c) => c.destacada))));
    const otras = d.cuentas.filter((c) => !c.destacada);
    if (otras.length) nodos.push(seccion(`Otros alumnos de la escuela (${otras.length})`, [tablaCuentas(otras)]));
    nodos.push(seccion('Probar el registro de alumnos nuevos', [
      h('p', {}, 'Estos alumnos están cargados pero todavía no activaron su cuenta. Sirven para probar «Registrarme».'),
      tabla([{ t: 'Alumno', c: (a) => a.nombre }, { t: 'DNI', c: (a) => h('span', { class: 'mono' }, a.dni) }, { t: 'Curso', c: (a) => a.curso || '—' }], d.sin_activar),
      h('p', { class: 'suave' }, 'Milagros Ortiz se registra con su código; Ezequiel Bravo no necesita código porque la escuela cargó su correo (ezequiel@demo.test). ',
        'Los códigos se muestran solo al crear la escuela. Si perdiste uno, entrá como director y usá «Nuevo código» en Alumnos.')]));
    nodos.push(seccion('Cambiar la contraseña de todas las cuentas', [forma(async (v, f) => {
      const r = await put('/api/demo/clave', { clave: v.clave });
      toast(r.mensaje);
      f.reset();
    }, campo('Contraseña nueva', h('input', { type: 'text', name: 'clave', required: true, minlength: 10, autocomplete: 'off' }), 'Mínimo 10 caracteres.'),
    h('button', { class: 'boton', type: 'submit' }, 'Cambiar la contraseña'))]));
    nodos.push(seccion('Borrar la escuela de demostración', [h('p', {}, 'Se borran la escuela y todos sus datos ficticios. Después podés crear otra desde cero. Esto no toca ninguna escuela real.'),
      boton('Borrar la escuela de demostración', async () => {
        if (!(await confirmar('Se borran todos los datos de la escuela de demostración.', { titulo: 'Borrar la escuela de demostración', texto: 'Borrar', peligro: true }))) return;
        recienCreada = null;
        const r = await borrar('/api/demo');
        toast(r.mensaje);
        await pintar();
        ctx.recargarMenu();
      }, 'peligro')]));
    contenedor.replaceChildren(...nodos);
  }
  await pintar();
  return contenedor;
}

// ---------- Seguridad y auditoría ----------
async function vistaAuditoria(ctx) {
  const p = await get('/api/panel');
  return [
    h('div', { class: 'cuadricula' }, kpi(p.cuentas_bloqueadas, 'Cuentas bloqueadas ahora'), kpi(p.sesiones_activas, 'Sesiones abiertas'), kpi(p.errores.length, 'Errores recientes del servidor')),
    seccion('Cómo está protegida la plataforma', [h('ul', {},
      h('li', {}, 'Las contraseñas se guardan con una función de hash lenta (scrypt); nadie, ni vos, puede leerlas.'),
      h('li', {}, 'Después de 5 intentos fallidos la cuenta se bloquea 15 minutos. La sesión dura 8 horas y se puede cerrar en todos los dispositivos.'),
      h('li', {}, 'Cada consulta a los datos se filtra por institución: una escuela nunca ve a otra.'),
      h('li', {}, 'Los códigos de activación son de un solo uso y vencen a los 30 días. El DNI solo no alcanza para tomar una cuenta.'),
      h('li', {}, 'Todo cambio importante queda en el registro de abajo, con quién lo hizo y cuándo.'),
      h('li', {}, 'Todavía no está implementada la verificación en dos pasos (MFA).'))]),
    h('h2', {}, 'Registro de todas las instituciones'), ...await registroDeCambios(ctx, { global: true })
  ];
}

// ---------- Configuración global ----------
async function vistaConfiguracion(ctx) {
  const p = await get('/api/panel');
  return [
    h('div', { class: 'tarjeta' }, h('h2', {}, 'Estado de los servicios'), h('p', { class: 'suave' }, 'Estos valores se configuran en el servidor, no desde acá. Lo que falta se dice sin disimular.'), tablaServicios(p.servicios)),
    seccion('Copia de seguridad', [
      h('p', {}, 'Descargá una copia completa de la base de datos. Tiene datos personales de todas las escuelas: guardala en un lugar seguro y no la compartas.'),
      boton('Descargar la copia de seguridad', async () => {
        const r = await api('/api/respaldo', { crudo: true });
        descargar('respaldo.db', await r.blob());
        toast('Copia descargada.');
      }, 'borde')]),
    seccion('Mi cuenta', [h('p', {}, 'Cambiá tu contraseña o cerrá las sesiones abiertas desde «Mi perfil».'), h('a', { class: 'boton borde', href: '#/perfil' }, 'Ir a Mi perfil')])
  ];
}

function vistaSuscripciones() {
  return tarjeta(h('h2', {}, 'Suscripciones'), vacio('Próximamente', 'Acá se van a administrar los planes y los cobros de cada institución. Todavía no está implementado.'));
}
