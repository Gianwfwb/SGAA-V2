// Pantalla de acceso: Iniciar sesión, Registrarme, Primera configuración y recuperar la contraseña.
import { aviso, campo, forma, get, h, post } from './base.js';

const MIN_CLAVE = 10;

function parametrosDelEnlace() {
  const [ruta, texto = ''] = location.hash.replace(/^#/, '').split('?');
  return { ruta, q: new URLSearchParams(texto) };
}

function claveConOjo(nombre, rotulo, ayuda, autocompletar) {
  const entrada = h('input', { type: 'password', name: nombre, autocomplete: autocompletar, required: true });
  const ojo = h('button', { type: 'button', class: 'enlace', 'aria-label': 'Mostrar u ocultar la contraseña', onclick: () => {
    const visible = entrada.type === 'text';
    entrada.type = visible ? 'password' : 'text';
    ojo.textContent = visible ? 'Mostrar' : 'Ocultar';
  } }, 'Mostrar');
  return h('label', { class: 'campo' }, h('span', {}, rotulo, ' ', ojo), entrada, ayuda ? h('small', {}, ayuda) : null);
}

function textoCampo(nombre, rotulo, { tipo = 'text', requerido = true, ayuda = '', valor = '', autocompletar = 'off', modo } = {}) {
  return campo(rotulo, h('input', { type: tipo, name: nombre, required: requerido, value: valor, autocomplete: autocompletar, inputmode: modo }), ayuda);
}

function validarClave(d, minimo = MIN_CLAVE) {
  if (d.clave.length < minimo) throw new Error(`La contraseña tiene que tener al menos ${minimo} caracteres.`);
  if (d.clave !== d.clave2) throw new Error('Las dos contraseñas no coinciden.');
}

export async function mostrarAcceso(raiz, { mensaje = '', alIngresar }) {
  let estado = { instalar: false, temporal: false, version: '', fecha: '' };
  let fallo = '';
  try { estado = await get('/api/estado'); } catch (e) { fallo = e.message; }

  const enlace = parametrosDelEnlace();
  let vista = estado.instalar ? 'instalar' : enlace.ruta === '/registro' ? 'registrarme' : 'ingresar';
  let aviso_ = mensaje;
  let correoPrevio = '';

  const tarjeta = h('div', { class: 'acceso-tarjeta' });
  const ir = (v, texto = '') => { vista = v; aviso_ = texto; pintar(); };

  function selector() {
    const boton = (id, texto, clase = '') => h('button', { type: 'button', class: clase, 'aria-pressed': String(vista === id), onclick: () => ir(id) }, texto);
    return h('div', { class: 'selector-acceso' }, boton('ingresar', 'Iniciar sesión'), boton('registrarme', 'Registrarme', 'registro'));
  }

  function vistaIngresar() {
    return [h('h2', {}, 'Iniciar sesión'),
      forma(async (d) => {
        await post('/api/login', { email: d.email, clave: d.clave }, { sinSesion: true });
        await alIngresar();
      },
      textoCampo('email', 'Correo electrónico', { tipo: 'email', autocompletar: 'username', valor: correoPrevio }),
      claveConOjo('clave', 'Contraseña', '', 'current-password'),
      h('button', { class: 'boton ancho', type: 'submit' }, 'Iniciar sesión'),
      h('p', { style: 'margin-top:14px;text-align:center' }, h('button', { type: 'button', class: 'enlace', onclick: () => ir('recuperar') }, 'Olvidé mi contraseña'))),
      h('p', { class: 'suave', style: 'text-align:center;margin-top:10px' }, '¿Es tu primera vez? Tocá «Registrarme» y usá tu DNI.')];
  }

  function vistaRegistro() {
    const q = enlace.q;
    let verificando = false;
    const bloqueVerificacion = h('div', { hidden: true },
      textoCampo('codigo_correo', 'Código de verificación', { requerido: false, ayuda: 'Te lo enviamos por correo (en una escuela de demostración aparece en el aviso de arriba).' }));
    const avisoPaso = h('div', { class: 'aviso exito', hidden: true, role: 'status' });
    const boton = h('button', { class: 'boton ancho', type: 'submit' }, 'Crear mi cuenta');
    const f = forma(async (d) => {
      validarClave(d);
      const cuerpo = { dni: d.dni, codigo: d.codigo, email: d.email, clave: d.clave };
      if (verificando) cuerpo.codigo_correo = d.codigo_correo;
      const r = await post('/api/activar', cuerpo, { sinSesion: true });
      if (r.listo) {
        correoPrevio = d.email.trim().toLowerCase();
        history.replaceState(null, '', location.pathname);
        return ir('ingresar', 'Tu cuenta quedó activada. Ya podés iniciar sesión.');
      }
      verificando = true;
      avisoPaso.textContent = r.mensaje;
      avisoPaso.hidden = false;
      bloqueVerificacion.hidden = false;
      boton.textContent = 'Verificar y crear mi cuenta';
      bloqueVerificacion.querySelector('input').required = true;
      bloqueVerificacion.querySelector('input').focus();
    },
    h('p', { class: 'suave' }, 'Tu escuela te tiene que haber cargado antes. Con tu DNI y el código que te entregaron creás tu cuenta. Si la escuela cargó tu correo, podés dejar el código vacío: te mandamos uno por correo.'),
    avisoPaso,
    textoCampo('dni', 'DNI', { modo: 'numeric', valor: q.get('dni') || '', ayuda: 'Solo números, sin puntos.' }),
    textoCampo('codigo', 'Código de activación', { requerido: false, valor: q.get('codigo') || '', ayuda: 'Es el que te dio tu escuela. Dejalo vacío solo si ya cargaron tu correo.' }),
    textoCampo('email', 'Correo electrónico', { tipo: 'email', autocompletar: 'email' }),
    claveConOjo('clave', 'Contraseña', `Mínimo ${MIN_CLAVE} caracteres.`, 'new-password'),
    campo('Repetir la contraseña', h('input', { type: 'password', name: 'clave2', required: true, autocomplete: 'new-password' })),
    bloqueVerificacion, boton);
    return [h('h2', {}, 'Registrarme'), f];
  }

  function vistaInstalar() {
    return [h('h2', {}, 'Primera configuración'),
      aviso('alerta', h('b', {}, 'Todavía no hay una cuenta Owner. '), 'Creala ahora: es la cuenta que administra todas las escuelas. Esta pantalla desaparece cuando exista.'),
      forma(async (d) => {
        validarClave(d, 12);
        await post('/api/instalar', { clave_instalacion: d.clave_instalacion, email: d.email, clave: d.clave }, { sinSesion: true });
        estado.instalar = false;
        correoPrevio = d.email.trim().toLowerCase();
        ir('ingresar', 'Cuenta Owner creada. Iniciá sesión con ese correo y esa contraseña.');
      },
      claveConOjo('clave_instalacion', 'Clave de instalación', 'Es el valor que cargaste en el servidor como CLAVE_INSTALACION.', 'off'),
      textoCampo('email', 'Tu correo electrónico', { tipo: 'email', autocompletar: 'email' }),
      claveConOjo('clave', 'Contraseña del Owner', 'Mínimo 12 caracteres.', 'new-password'),
      campo('Repetir la contraseña', h('input', { type: 'password', name: 'clave2', required: true, autocomplete: 'new-password' })),
      h('button', { class: 'boton ancho', type: 'submit' }, 'Crear la cuenta Owner'))];
  }

  function vistaRecuperar() {
    const paso2 = h('div', { hidden: true });
    let correo = '';
    const f1 = forma(async (d) => {
      correo = d.email.trim().toLowerCase();
      const r = await post('/api/recuperar', { email: correo }, { sinSesion: true });
      f1.hidden = true;
      paso2.hidden = false;
      paso2.prepend(aviso('exito', r.mensaje));
    }, textoCampo('email', 'Correo electrónico', { tipo: 'email', autocompletar: 'username' }),
    h('p', { class: 'suave' }, 'Si el correo todavía no está configurado en el servidor, pedile a tu director que te genere un código nuevo y volvé a registrarte.'),
    h('button', { class: 'boton ancho', type: 'submit' }, 'Enviarme un código'));
    paso2.append(forma(async (d) => {
      validarClave(d);
      await post('/api/restablecer', { email: correo, codigo: d.codigo, clave: d.clave }, { sinSesion: true });
      correoPrevio = correo;
      ir('ingresar', 'Contraseña cambiada. Ya podés iniciar sesión.');
    }, textoCampo('codigo', 'Código que recibiste por correo'),
    claveConOjo('clave', 'Contraseña nueva', `Mínimo ${MIN_CLAVE} caracteres.`, 'new-password'),
    campo('Repetir la contraseña', h('input', { type: 'password', name: 'clave2', required: true, autocomplete: 'new-password' })),
    h('button', { class: 'boton ancho', type: 'submit' }, 'Cambiar la contraseña')));
    return [h('h2', {}, 'Recuperar la contraseña'), f1, paso2,
      h('p', { style: 'margin-top:14px;text-align:center' }, h('button', { type: 'button', class: 'enlace', onclick: () => ir('ingresar') }, 'Volver a iniciar sesión'))];
  }

  function pintar() {
    const cuerpo = vista === 'registrarme' ? vistaRegistro() : vista === 'instalar' ? vistaInstalar() : vista === 'recuperar' ? vistaRecuperar() : vistaIngresar();
    tarjeta.replaceChildren(
      vista === 'recuperar' ? null : selector(),
      fallo ? h('div', { class: 'error', role: 'alert' }, fallo) : null,
      aviso_ ? aviso('exito', aviso_) : null,
      ...cuerpo,
      estado.instalar && vista !== 'instalar' ? h('p', { style: 'text-align:center;margin-top:14px' }, h('button', { type: 'button', class: 'enlace', onclick: () => ir('instalar') }, 'Primera configuración: crear la cuenta Owner')) : null);
    const primero = tarjeta.querySelector('input:not([hidden])');
    if (primero && !primero.value) primero.focus({ preventScroll: true });
  }

  raiz.replaceChildren(h('div', { class: 'acceso' },
    h('aside', { class: 'acceso-lado' },
      h('div', { class: 'logo-acceso' }, h('img', { src: '/static/icono.svg', alt: '' }), 'Materias Pendientes'),
      h('div', {},
        h('h1', {}, 'Seguimiento de materias pendientes y previas'),
        h('p', {}, 'Cada escuela ordena sus alumnos, planillas de notas y recuperaciones en un solo lugar, y cada alumno sabe qué debe y cuándo rinde.'),
        h('ul', {}, h('li', {}, 'Planillas de notas por curso y período.'), h('li', {}, 'Estados claros: aprobada, pendiente o previa.'), h('li', {}, 'Material de estudio y calendario de evaluaciones.'))),
      h('small', {}, estado.version ? `Versión ${estado.version} · ${estado.fecha}` : '')),
    h('main', { class: 'acceso-centro' }, h('div', { style: 'width:100%;max-width:460px' }, tarjeta,
      estado.temporal ? aviso('alerta', h('b', {}, 'Almacenamiento temporal. '), 'Este servidor borra los datos cuando se reinicia. Sirve para probar, no para usar con datos reales.') : null,
      h('p', { class: 'acceso-pie' }, 'Si tenés problemas para ingresar, consultá en tu escuela.')))));
  pintar();
}

