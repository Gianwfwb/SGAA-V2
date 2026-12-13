"""Personas, exámenes de recuperación, ciclo lectivo y copia de seguridad."""
import os, sqlite3, tempfile, time
from pathlib import Path
from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, Field
import importacion, reglas
from estudio import estados
from notas import avisar_cambios, foto, guardar_nota
from textos import norm

TAM_PAGINA = 50


class Cambio(BaseModel):
    activo: bool | None = None
    curso_id: int | None = None


class Examen(BaseModel):
    alumno_id: int
    materia_id: int
    instancia: str
    nota: float = Field(ge=1, le=10)


class Ciclo(BaseModel):
    confirmacion: str = ""


def registrar(app, bd, rol, propio, log):
    admin = rol("admin")

    @app.get("/api/usuarios")
    def listar(q: str = "", r: str = "", curso_id: int | None = None, anio: int | None = None, materia: str = "", pagina: int = 0,
               u=Depends(admin), c=Depends(bd)):
        """Personas de la institución. Filtros: texto (nombre o DNI), rol, curso, año y materia que dicta. Devuelve de a 50.
        El curso significa: el de un alumno, un curso donde dicta un profesor o un curso fijado por un preceptor."""
        donde = """x.inst_id=? AND (x.nombre LIKE ? OR COALESCE(x.dni,'') LIKE ?) AND (?='' OR x.rol=?)
            AND (? IS NULL OR CASE x.rol WHEN 'profesor' THEN x.id IN (SELECT profesor_id FROM materias WHERE curso_id=?)
                 WHEN 'preceptor' THEN x.id IN (SELECT usuario_id FROM fijados WHERE curso_id=?) ELSE x.curso_id=? END)
            AND (? IS NULL OR k.anio=?)
            AND (?='' OR x.id IN (SELECT profesor_id FROM materias WHERE inst_id=x.inst_id AND nombre=? COLLATE NOCASE))"""
        args = (u["inst_id"], f"%{q}%", f"%{q}%", r, r, curso_id, curso_id, curso_id, curso_id, anio, anio, materia, materia)
        total = c.execute(f"SELECT COUNT(*) FROM usuarios x LEFT JOIN cursos k ON k.id=x.curso_id WHERE {donde}", args).fetchone()[0]
        filas = [dict(f) | {"yo": f["id"] == u["id"], "activo": bool(f["activo"])} for f in c.execute(f"""SELECT x.id, x.nombre, x.dni, x.rol, x.activo, k.nombre curso, x.curso_id,
            CASE WHEN instr(x.email,'@')>0 THEN x.email END email,
            (SELECT correo_esperado FROM activaciones a WHERE a.usuario_id=x.id) correo_cargado,
            EXISTS(SELECT 1 FROM activaciones a WHERE a.usuario_id=x.id) sin_activar,
            (SELECT GROUP_CONCAT(DISTINCT m.nombre) FROM materias m WHERE m.profesor_id=x.id) materias,
            (SELECT GROUP_CONCAT(DISTINCT kk.nombre) FROM materias m JOIN cursos kk ON kk.id=m.curso_id WHERE m.profesor_id=x.id) cursos_dicta,
            (SELECT GROUP_CONCAT(kf.nombre) FROM fijados fj JOIN cursos kf ON kf.id=fj.curso_id WHERE fj.usuario_id=x.id) cursos_fijados
            FROM usuarios x LEFT JOIN cursos k ON k.id=x.curso_id WHERE {donde}
            ORDER BY x.nombre COLLATE NOCASE LIMIT ? OFFSET ?""", (*args, TAM_PAGINA, max(0, pagina) * TAM_PAGINA))]
        return {"total": total, "pagina": max(0, pagina), "por_pagina": TAM_PAGINA, "filas": filas}

    @app.put("/api/usuarios/{uid}")
    def cambiar(uid: int, d: Cambio, u=Depends(admin), c=Depends(bd)):
        x = propio(c, "usuarios", uid, u)
        if d.activo is not None:
            if uid == u["id"]:
                raise HTTPException(422, "No podés desactivar tu propia cuenta")
            if not d.activo and x["rol"] == "admin" and not c.execute(
                    "SELECT 1 FROM usuarios WHERE inst_id=? AND rol='admin' AND activo=1 AND id<>?", (u["inst_id"], uid)).fetchone():
                raise HTTPException(422, "Tiene que quedar al menos una cuenta de dirección activa")
            c.execute("UPDATE usuarios SET activo=? WHERE id=?", (d.activo, uid))
            if not d.activo:
                c.execute("DELETE FROM sesiones WHERE usuario_id=?", (uid,))
            log(c, u["inst_id"], u["id"], "cuenta", f"id={uid} activa={d.activo}")
        if d.curso_id is not None:
            if x["rol"] != "alumno":
                raise HTTPException(422, "Solo los alumnos tienen curso")
            propio(c, "cursos", d.curso_id, u)
            c.execute("UPDATE usuarios SET curso_id=? WHERE id=?", (d.curso_id, uid))
            log(c, u["inst_id"], u["id"], "cambio_curso", f"alumno={uid}: {x['curso_id']} → {d.curso_id}")
        return {"ok": True}

    @app.post("/api/usuarios/{uid}/codigo")
    def reiniciar_acceso(uid: int, u=Depends(admin), c=Depends(bd)):
        """Nuevo código: sirve si perdió el anterior o necesita cambiar de correo."""
        x = propio(c, "usuarios", uid, u)
        if uid == u["id"] or not x["dni"]:
            raise HTTPException(422, "Solo para otra persona que tenga DNI cargado")
        c.execute("BEGIN")
        c.execute("UPDATE usuarios SET email=?, clave='00:' WHERE id=?", (f"sin-activar:{u['inst_id']}:{x['dni']}", uid))
        c.execute("DELETE FROM sesiones WHERE usuario_id=?", (uid,))
        c.execute("DELETE FROM recuperaciones WHERE usuario_id=?", (uid,))
        k = importacion._emitir(c, uid, "", time.time() + 30 * 86400)
        log(c, u["inst_id"], u["id"], "nuevo_codigo", f"id={uid}")
        c.execute("COMMIT")
        return {"codigo": k}

    @app.get("/api/adeudadas")
    def adeudadas(u=Depends(rol("preceptor", "profesor")), c=Depends(bd)):
        salida = []
        for m in c.execute("""SELECT m.id, m.nombre, m.profesor_id, m.curso_id, k.nombre curso FROM materias m
                JOIN cursos k ON k.id=m.curso_id WHERE m.inst_id=?""", (u["inst_id"],)).fetchall():
            if u["rol"] == "profesor" and m["profesor_id"] != u["id"]:
                continue
            for a, e in estados(c, m["id"]).items():
                if e in ("pendiente", "previa"):
                    nombre = c.execute("SELECT nombre FROM usuarios WHERE id=?", (a,)).fetchone()[0]
                    salida.append({"alumno_id": a, "materia_id": m["id"], "curso_id": m["curso_id"], "alumno": nombre,
                                   "materia": f"{m['nombre']} ({m['curso']})", "estado": e})
        return salida

    @app.post("/api/examenes")
    def examen(d: Examen, u=Depends(rol("preceptor", "profesor")), c=Depends(bd)):
        m = propio(c, "materias", d.materia_id, u)
        inst = c.execute("SELECT * FROM instituciones WHERE id=?", (u["inst_id"],)).fetchone()
        if d.instancia not in [*reglas.config(inst)["instancias"], "PREVIA"] + (["R" + p for p in reglas.config(inst)["periodos"]] if inst["modo"] == "periodo" else []):
            raise HTTPException(422, "Esa instancia no existe en tu institución")
        if (u["rol"] == "profesor" and m["profesor_id"] != u["id"]) or estados(c, d.materia_id).get(d.alumno_id) not in ("pendiente", "previa"):
            raise HTTPException(404, "Ese alumno no adeuda la materia")
        ant = c.execute("SELECT nota FROM notas WHERE alumno_id=? AND materia_id=? AND periodo=?", (d.alumno_id, d.materia_id, d.instancia)).fetchone()
        previo = foto(c, [d.materia_id])
        c.execute("BEGIN")
        guardar_nota(c, d.alumno_id, d.materia_id, d.instancia, d.nota, "examen", u["id"])
        log(c, u["inst_id"], u["id"], "nota_examen", f"alumno={d.alumno_id} materia={d.materia_id} {d.instancia}: {ant[0] if ant else '-'} → {d.nota:g}")
        c.execute("INSERT INTO avisos(usuario_id,texto,fecha) VALUES(?,?,date('now','-3 hours'))",
                  (d.alumno_id, f"Se cargó tu nota de {m['nombre']} ({reglas.etiqueta(d.instancia)}): {d.nota:g}"))
        avisar_cambios(c, u["inst_id"], previo, foto(c, [d.materia_id]))
        c.execute("COMMIT")
        return {"estado": estados(c, d.materia_id)[d.alumno_id]}

    @app.post("/api/ciclo")
    def nuevo_ciclo(d: Ciclo, u=Depends(admin), c=Depends(bd)):
        if d.confirmacion.strip().upper() != "NUEVO CICLO":
            raise HTTPException(422, "Escribí NUEVO CICLO para confirmar")
        c.execute("BEGIN")
        c.execute("DELETE FROM planillas WHERE curso_id IN (SELECT id FROM cursos WHERE inst_id=?)", (u["inst_id"],))
        c.execute("DELETE FROM plazos WHERE inst_id=?", (u["inst_id"],))
        log(c, u["inst_id"], u["id"], "nuevo_ciclo", "se reiniciaron planillas y plazos")
        c.execute("COMMIT")
        return {"mensaje": "Ciclo nuevo iniciado. Importá la lista actualizada de alumnos y cargá los plazos"}

    @app.get("/api/respaldo")
    def respaldo(u=Depends(rol("owner")), c=Depends(bd)):
        with tempfile.TemporaryDirectory() as t:
            ruta = os.path.join(t, "r.db")
            destino = sqlite3.connect(ruta)
            c.backup(destino)
            destino.close()
            datos = Path(ruta).read_bytes()
        log(c, None, u["id"], "respaldo", "descarga")
        return Response(datos, media_type="application/octet-stream",
                        headers={"Content-Disposition": "attachment; filename=respaldo.db"})
