// Pantallas que tienen todos los roles: Mi perfil, Notificaciones y el Registro de cambios.
import { aviso, boton, campo, confirmar, consulta, debounce, etiqueta, fechaCorta, fechaHora, forma, get, h, pagina, put, post, ROLES, seccion, seleccion, tabla, toast, vacio, tarjeta } from '../base.js';
import { cabeceraPagina } from './piezas.js';

export const rutas = (yo) => [
  { patron: '/perfil', titulo: 'Mi perfil', vista: (c) => vistaPerfil(c) },
  { patron: '/notificaciones', titulo: 'Notificaciones', vista: (c) => vistaNotificaciones(c) },
  ...(['admin', 'preceptor'].includes(yo.rol) ? [{ patron: '/cambios', titulo: 'Registro de cambios', vista: (c) => registroDeCambios(c) }] : [])
];

function vistaPerfil(ctx) {
  const { yo } = ctx;
  const dato = (rotulo, valor) => valor ? h('div', { class: 'campo' }, h('span', {}, rotulo), h('div', {}, valor)) : null;
  return [
    tarjeta(h('h2', {}, 'Mis datos'),
      h('div', { class: 'fila-campos' }, dato('Nombre', yo.nombre), dato('Rol', ROLES[yo.rol]), dato('Institución', yo.inst && yo.inst.nombre), dato('Curso', yo.curso), dato('Correo electrónico', yo.email))),
    seccion('Cambiar la contraseña', [forma(async (d, f) => {
      if (d.nueva.length < 10) throw new Error('La contraseña nueva tiene que tener al menos 10 caracteres.');
      if (d.nueva !== d.nueva2) throw new Error('Las dos contraseñas nuevas no coinciden.');
      const r = await put('/api/clave', { actual: d.actual, nueva: d.nueva });
      f.reset();
      toast(r.mensaje);
    },
    campo('Contraseña actual', h('input', { type: 'password', name: 'actual', required: true, autocomplete: 'current-password' })),
    campo('Contraseña nueva', h('input', { type: 'password', name: 'nueva', required: true, autocomplete: 'new-password' }), 'Mínimo 10 caracteres.'),
    campo('Repetir la contraseña nueva', h('input', { type: 'password', name: 'nueva2', required: true, autocomplete: 'new-password' })),
    h('button', { class: 'boton', type: 'submit' }, 'Cambiar la contraseña'))]),
    seccion('Sesiones abiertas', [
      h('p', {}, 'Si usaste la plataforma en una computadora que no es tuya, podés cerrar la sesión en todos los dispositivos a la vez.'),
      boton('Cerrar sesión en todos los dispositivos', async () => {
        if (!(await confirmar('Se va a cerrar tu sesión en todos los dispositivos, también en este.', { titulo: 'Cerrar todas las sesiones', texto: 'Cerrar todas' }))) return;
        await post('/api/logout-todos');
        await ctx.cerrarSesion();
      }, 'borde')])
  ];
}

async function vistaNotificaciones(ctx) {
  const contenedor = h('div', {});
  async function pintar() {
    const lista = await get('/api/avisos?todos=1');
    const sin = lista.filter((a) => !a.leido).length;
    contenedor.replaceChildren(
      cabeceraPagina(sin ? `${sin} sin leer` : 'Estás al día', sin ? boton('Marcar todas como leídas', async () => { await put('/api/avisos/leidos'); await pintar(); ctx.refrescarAvisos(); }, 'borde') : null),
      lista.length ? h('div', { class: 'tarjeta' }, lista.map((a) => h('div', { class: 'dia-calendario', style: 'grid-template-columns:90px 1fr' },
        h('small', {}, fechaCorta(a.fecha)),
        h('div', {}, a.leido ? a.texto : h('b', {}, a.texto), a.leido ? null : [' ', h('button', { class: 'enlace', type: 'button', onclick: async () => { await put(`/api/avisos/${a.id}/leido`); await pintar(); ctx.refrescarAvisos(); } }, 'Marcar como leída')])))) : vacio('No tenés notificaciones', 'Cuando haya novedades sobre tus materias, notas o evaluaciones, las vas a ver acá.'));
  }
  await pintar();
  return contenedor;
}

// Registro de cambios: lo ve el director (todo), la preceptora (solo lo académico) y el Owner (todas las escuelas, con opciones.global).
export async function registroDeCambios(ctx, { global = false } = {}) {
  const estado = { q: '', accion: '', inst_id: '', pagina: 0 };
  const instituciones = global ? await get('/api/instituciones') : [];
  const filtroTexto = h('input', { type: 'search', placeholder: 'Nombre de una persona o parte del detalle', 'aria-label': 'Buscar en el registro' });
  const filtroAccion = h('select', { 'aria-label': 'Filtrar por tipo de acción' });
  const filtroInst = global ? seleccion('inst', [['', 'Todas las instituciones'], ...instituciones.map((i) => [i.id, i.nombre])]) : null;
  const zona = h('div', {});
  let acciones = null;

  async function cargar() {
    const r = await consulta('/api/auditoria', estado);
    if (!acciones) {
      acciones = r.acciones;
      filtroAccion.replaceChildren(h('option', { value: '' }, 'Todas las acciones'), ...acciones.map((a) => h('option', { value: a.clave }, a.titulo)));
    }
    zona.replaceChildren(
      tabla([
        { t: 'Fecha y hora', c: (f) => fechaHora(f.fecha) },
        { t: 'Persona', c: (f) => h('span', {}, f.usuario, f.rol ? h('small', {}, ' · ' + f.rol) : null) },
        ...(global ? [{ t: 'Institución', c: (f) => f.institucion || '—' }] : []),
        { t: 'Acción', c: (f) => etiqueta(f.titulo, f.accion === 'automatico' ? 'neutra' : 'ok') },
        { t: 'Detalle', c: (f) => f.detalle }
      ], r.filas, { vacio: 'No hay movimientos que coincidan con la búsqueda.' }),
      r.total > r.por_pagina || r.pagina > 0 ? pagina(r, async (p) => { estado.pagina = p; await cargar(); }) : null);
  }
  const recargar = async () => { estado.pagina = 0; await cargar(); };
  filtroTexto.addEventListener('input', debounce(() => { estado.q = filtroTexto.value; recargar().catch((e) => toast(e.message, 'error')); }));
  filtroAccion.addEventListener('change', () => { estado.accion = filtroAccion.value; recargar(); });
  if (filtroInst) filtroInst.addEventListener('change', () => { estado.inst_id = filtroInst.value; recargar(); });
  await cargar();
  return [
    ctx.yo.rol === 'preceptor' ? aviso('', 'Acá ves los movimientos académicos: planillas, notas, cambios de curso y plazos.') : null,
    h('div', { class: 'tarjeta' }, h('div', { class: 'filtros' },
      campo('Buscar', filtroTexto), campo('Tipo de acción', filtroAccion), filtroInst ? campo('Institución', filtroInst) : null), zona)
  ];
}
