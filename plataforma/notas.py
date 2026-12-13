"""Notas de una materia: revisión, carga opcional del profesor y avisos automáticos cuando cambia el estado de un alumno."""
from fastapi import Depends, HTTPException
from pydantic import BaseModel
import reglas
from estudio import estados
from textos import solo_digitos

AVISO_ESTADO = {
    "pendiente": "{m} quedó pendiente de recuperación.",
    "previa": "{m} pasó a materia previa.",
    "aprobada": "¡Aprobaste {m}!",
}


def foto(c, materia_ids):
    """Estado de cada alumno en cada materia, para comparar antes y después de cargar notas."""
    return {mid: estados(c, mid) for mid in materia_ids}


def avisar_cambios(c, inst, antes, despues):
    """Avisa a cada alumno cuyo estado cambió y deja constancia automática en el registro de cambios."""
    n = 0
    for mid, nuevos in despues.items():
        nombre = c.execute("SELECT nombre FROM materias WHERE id=?", (mid,)).fetchone()[0]
        for alumno, e in nuevos.items():
            antes_e = antes.get(mid, {}).get(alumno)
            if e == antes_e or e not in AVISO_ESTADO or (e == "aprobada" and antes_e not in ("pendiente", "previa")):
                continue
            c.execute("INSERT INTO avisos(usuario_id,texto,fecha) VALUES(?,?,date('now','-3 hours'))",
                      (alumno, AVISO_ESTADO[e].format(m=nombre)))
            n += 1
    if n:
        c.execute("INSERT INTO auditoria(inst_id,usuario_id,accion,detalle) VALUES(?,NULL,'automatico',?)",
                  (inst, f"El sistema actualizó automáticamente el estado de {n} materia{'s' if n != 1 else ''} de alumnos"))
    return n


def guardar_nota(c, alumno, materia, periodo, nota, fuente, usuario):
    c.execute("""INSERT INTO notas(alumno_id,materia_id,periodo,nota,fuente,cargado_por,fecha) VALUES(?,?,?,?,?,?,datetime('now'))
        ON CONFLICT(alumno_id,materia_id,periodo) DO UPDATE SET nota=excluded.nota, fuente=excluded.fuente,
        cargado_por=excluded.cargado_por, fecha=excluded.fecha""", (alumno, materia, periodo, nota, fuente, usuario))


class NotasProfesor(BaseModel):
    periodo: str
    notas: dict[int, float | None]


def registrar(app, bd, rol, propio, log):
    def materia_de(c, mid, u):
        m = propio(c, "materias", mid, u)
        if u["rol"] == "profesor" and m["profesor_id"] != u["id"]:
            raise HTTPException(404, "No existe")
        return m

    @app.get("/api/materias/{mid}/alumnos")
    def alumnos(mid: int, u=Depends(rol("profesor", "admin", "preceptor")), c=Depends(bd)):
        """Alumnos de la materia con sus notas, de dónde salió cada una y su estado actual."""
        m = materia_de(c, mid, u)
        inst = c.execute("SELECT * FROM instituciones WHERE id=?", (u["inst_id"],)).fetchone()
        notas, fuentes = {}, {}
        for r in c.execute("SELECT alumno_id,periodo,nota,fuente FROM notas WHERE materia_id=?", (mid,)):
            notas.setdefault(r[0], {})[r[1]] = r[2]
            fuentes.setdefault(r[0], {})[r[1]] = r[3]
        filas = []
        for a in c.execute("""SELECT id,nombre,dni,curso_id,activo FROM usuarios WHERE rol='alumno' AND inst_id=?
                AND (curso_id=? OR id IN (SELECT alumno_id FROM notas WHERE materia_id=?)) ORDER BY nombre""", (u["inst_id"], m["curso_id"], mid)):
            n = notas.get(a["id"], {})
            estado, adeudados, sin_nota = reglas.evaluar_inst(n, inst, m["modo"])
            filas.append({"alumno_id": a["id"], "nombre": a["nombre"], "dni": a["dni"], "actual": a["curso_id"] == m["curso_id"],
                          "activo": bool(a["activo"]), "notas": n, "fuentes": fuentes.get(a["id"], {}), "estado": estado,
                          "adeudados": adeudados, "sin_nota": sin_nota, "promedio": reglas.promedio(n, reglas.config(inst)["periodos"])})
        return filas

    @app.get("/api/materias/{mid}/planillas")
    def planillas_de_la_materia(mid: int, u=Depends(rol("profesor", "admin", "preceptor")), c=Depends(bd)):
        """Para cada período, si ya se recibió la planilla completa del curso de la materia (entonces no hace falta cargar notas a mano)."""
        m = materia_de(c, mid, u)
        return {r[0]: bool(r[1]) for r in c.execute("SELECT periodo, completa FROM planillas WHERE curso_id=?", (m["curso_id"],))}

    @app.put("/api/materias/{mid}/notas")
    def cargar_profesor(mid: int, d: NotasProfesor, u=Depends(rol("profesor")), c=Depends(bd)):
        """Carga opcional del profesor: solo completa lo que falta, nunca pisa una nota ya cargada."""
        m = materia_de(c, mid, u)
        inst = c.execute("SELECT * FROM instituciones WHERE id=?", (u["inst_id"],)).fetchone()
        if d.periodo not in reglas.config(inst)["periodos"]:
            raise HTTPException(422, "Ese período no existe en tu institución")
        if c.execute("SELECT 1 FROM planillas WHERE curso_id=? AND periodo=? AND completa=1", (m["curso_id"], d.periodo)).fetchone():
            raise HTTPException(409, "Ya se recibió la planilla completa de este curso para ese período, así que no hace falta cargar las notas")
        alumnos = {r[0] for r in c.execute("SELECT id FROM usuarios WHERE curso_id=? AND rol='alumno' AND activo=1", (m["curso_id"],))}
        previo = foto(c, [mid])
        guardadas, iguales, conflictos = 0, 0, []
        c.execute("BEGIN")
        for alumno, nota in d.notas.items():
            if nota is None:
                continue
            if alumno not in alumnos:
                c.execute("ROLLBACK")
                raise HTTPException(422, "Hay un alumno que no pertenece a este curso")
            if not 1 <= nota <= 10:
                c.execute("ROLLBACK")
                raise HTTPException(422, "Las notas van de 1 a 10")
            ant = c.execute("SELECT nota FROM notas WHERE alumno_id=? AND materia_id=? AND periodo=?", (alumno, mid, d.periodo)).fetchone()
            if ant and ant[0] == nota:
                iguales += 1
            elif ant:
                conflictos.append({"alumno_id": alumno, "cargada": ant[0], "tuya": nota})
            else:
                guardar_nota(c, alumno, mid, d.periodo, nota, "profesor", u["id"])
                log(c, u["inst_id"], u["id"], "nota_profesor", f"alumno={alumno} materia={mid} {d.periodo}: - → {nota:g}")
                guardadas += 1
        avisar_cambios(c, u["inst_id"], previo, foto(c, [mid]))
        c.execute("COMMIT")
        return {"guardadas": guardadas, "iguales": iguales, "conflictos": conflictos}
