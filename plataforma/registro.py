"""Registro de cambios: quién hizo qué y cuándo, con textos que se entienden sin conocer la base de datos."""
import re
from fastapi import Depends
import reglas

ACCIONES = {
    "nota": "Cambió o cargó una nota", "planilla": "Cargó una planilla", "nota_examen": "Cargó la nota de un examen",
    "nota_profesor": "Un profesor cargó una nota", "automatico": "Actualización automática", "cambio_curso": "Cambió a un alumno de curso",
    "lectura_ia": "Leyó una planilla con IA", "importar": "Importó personas", "activacion": "Activó su cuenta",
    "cuenta": "Activó o desactivó una cuenta", "nuevo_codigo": "Generó un código de activación", "clave": "Cambió una contraseña",
    "crear_usuario": "Creó una persona", "crear_curso": "Creó un curso", "generar_cursos": "Creó cursos por año", "borrar_curso": "Borró un curso",
    "crear_materia": "Creó una materia", "asignar_materias": "Asignó materias a cursos", "profesor_materias": "Asignó un profesor a materias",
    "borrar_materia": "Borró una materia", "catalogo_agregar": "Agregó una materia al catálogo", "catalogo_quitar": "Quitó una materia del catálogo",
    "regla": "Cambió el criterio de una materia", "plazo": "Fijó un plazo de planilla", "nuevo_ciclo": "Inició un ciclo nuevo",
    "configuracion": "Cambió la configuración", "crear_evaluacion": "Programó una evaluación", "modificar_evaluacion": "Modificó una evaluación",
    "cancelar_evaluacion": "Canceló una evaluación", "crear_tema": "Creó un tema", "editar_tema": "Renombró un tema", "borrar_tema": "Borró un tema",
    "crear_material": "Subió un material", "borrar_material": "Borró un material", "asistente": "Usó el asistente de estudio",
    "crear_institucion": "Creó una institución", "demo": "Escuela de demostración", "respaldo": "Descargó una copia de seguridad",
    "owner_cuenta": "El Owner activó o desactivó una cuenta", "owner_clave": "El Owner cambió una contraseña", "owner_admin": "El Owner agregó un director",
}
ACADEMICAS = ("nota", "planilla", "nota_examen", "nota_profesor", "automatico", "cambio_curso", "lectura_ia", "regla", "plazo")
ROTULOS = {"owner": "Owner", "admin": "Director", "profesor": "Profesor", "preceptor": "Preceptor", "alumno": "Alumno"}
POR_PAGINA = 50
_PERIODO = re.compile(r"\b(?:R?[1-4][BCT]|DIC|FEB|PREVIA)\b")


def humanizar(c, texto):
    """Cambia «alumno=12 materia=5 1C» por «Ana Paz, Matemática (1.º 1.ª), 1.er cuatrimestre»."""
    uno = lambda sql, i: (c.execute(sql, (int(i),)).fetchone() or [None])[0]
    texto = re.sub(r"^(alumno=\d+) (materia=\d+) (\S+): ", r"\1 — \2 — \3: ", texto or "")   # nota: alumno — materia — período: antes → ahora
    texto = texto.replace(": - → ", ": sin nota → ")
    texto = re.sub(r"alumno=(\d+)", lambda m: uno("SELECT nombre FROM usuarios WHERE id=?", m[1]) or "un alumno", texto)
    texto = re.sub(r"materia=(\d+)", lambda m: uno("SELECT m.nombre || ' (' || k.nombre || ')' FROM materias m JOIN cursos k ON k.id=m.curso_id WHERE m.id=?", m[1]) or "una materia", texto)
    texto = re.sub(r"curso=(\d+)", lambda m: uno("SELECT nombre FROM cursos WHERE id=?", m[1]) or "un curso", texto)
    texto = re.sub(r"profesor (\d+)", lambda m: "el profesor " + (uno("SELECT nombre FROM usuarios WHERE id=?", m[1]) or "elegido"), texto)
    texto = re.sub(r"\bid=(\d+)", lambda m: uno("SELECT nombre FROM usuarios WHERE id=?", m[1]) or "una persona", texto)
    texto = re.sub(r"activa=(True|1)", "cuenta activa", texto)
    texto = re.sub(r"activa=(False|0)", "cuenta desactivada", texto)
    texto = re.sub(r"completa=(True|1)", "completa", texto)
    texto = re.sub(r"completa=(False|0)", "incompleta", texto)
    return _PERIODO.sub(lambda m: reglas.etiqueta(m[0]), texto)


def listar(c, inst, solo=None, q="", accion="", pagina=0):
    """Una página del registro. inst=None trae todas las instituciones (solo el Owner)."""
    cond, args = [], []
    if inst is not None:
        cond.append("a.inst_id=?")
        args.append(inst)
    if solo:
        cond.append(f"a.accion IN ({','.join('?' * len(solo))})")
        args += list(solo)
    if accion:
        cond.append("a.accion=?")
        args.append(accion)
    if q.strip():
        ids = [r[0] for r in c.execute("SELECT id FROM usuarios WHERE nombre LIKE ? AND (? IS NULL OR inst_id=?) LIMIT 20", (f"%{q.strip()}%", inst, inst))]
        partes = ["u.nombre LIKE ?", "a.detalle LIKE ?"]
        extra = [f"%{q.strip()}%"] * 2
        for i in ids:
            partes += ["a.detalle LIKE ?", "a.detalle LIKE ?"]
            extra += [f"%alumno={i} %", f"%alumno={i}"]
        cond.append("(" + " OR ".join(partes) + ")")
        args += extra
    donde = " AND ".join(cond) or "1=1"
    total = c.execute(f"SELECT COUNT(*) FROM auditoria a LEFT JOIN usuarios u ON u.id=a.usuario_id WHERE {donde}", args).fetchone()[0]
    filas = []
    for r in c.execute(f"""SELECT a.id, a.fecha, a.accion, a.detalle, a.inst_id, u.nombre usuario, u.rol, i.nombre institucion FROM auditoria a
            LEFT JOIN usuarios u ON u.id=a.usuario_id LEFT JOIN instituciones i ON i.id=a.inst_id WHERE {donde}
            ORDER BY a.id DESC LIMIT ? OFFSET ?""", (*args, POR_PAGINA, max(0, pagina) * POR_PAGINA)).fetchall():
        filas.append({"id": r["id"], "fecha": (r["fecha"] or "").replace(" ", "T") + "Z", "accion": r["accion"],
                      "titulo": ACCIONES.get(r["accion"], r["accion"]), "detalle": humanizar(c, r["detalle"]),
                      "usuario": r["usuario"] or "Sistema", "rol": ROTULOS.get(r["rol"], ""), "institucion": r["institucion"]})
    visibles = [a for a in ACCIONES if not solo or a in solo]
    return {"total": total, "pagina": max(0, pagina), "por_pagina": POR_PAGINA, "filas": filas,
            "acciones": [{"clave": a, "titulo": ACCIONES[a]} for a in visibles]}


def registrar(app, bd, rol, propio, log):
    @app.get("/api/auditoria")
    def ver(q: str = "", accion: str = "", inst_id: int | None = None, pagina: int = 0,
            u=Depends(rol("admin", "preceptor", "owner")), c=Depends(bd)):
        if u["rol"] == "owner":
            return listar(c, inst_id, None, q, accion, pagina)
        return listar(c, u["inst_id"], ACADEMICAS if u["rol"] == "preceptor" else None, q, accion, pagina)
