"""Cursos y divisiones: crear por año, listar agrupados, fijar (preceptor) y borrar los vacíos."""
import re
from typing import Literal
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from estudio import estados
from textos import nombre_curso, partes_curso

LETRAS = "ABCDEFGHIJKLMNOPQRST"


class Generar(BaseModel):
    divisiones: list[int] = Field(min_length=1, max_length=8)
    nombres: Literal["numeros", "letras"] = "numeros"


class NuevoCurso(BaseModel):
    nombre: str | None = Field(None, max_length=40)
    anio: int | None = Field(None, ge=1, le=8)
    division: str | None = Field(None, max_length=3)


def division_texto(n, nombres):
    return LETRAS[n - 1] if nombres == "letras" else str(n)


def crear_cursos(c, inst, divisiones, nombres="numeros"):
    """Crea 1.º 1.ª, 1.º 2.ª… (o 1.º A, 1.º B…). Devuelve cuántos cursos nuevos hubo."""
    tope = c.execute("SELECT anios FROM instituciones WHERE id=?", (inst,)).fetchone()[0]
    if len(divisiones) > tope:
        raise HTTPException(422, f"Esta institución tiene {tope} años. Para agregar más, cambiá la cantidad de años en Configuración")
    nuevos = 0
    for anio, n in enumerate(divisiones, 1):
        for d in range(1, min(max(n, 0), 20) + 1):
            div = division_texto(d, nombres)
            nuevos += c.execute("INSERT OR IGNORE INTO cursos(inst_id,nombre,anio,division) VALUES(?,?,?,?)",
                                (inst, nombre_curso(anio, div), anio, div)).rowcount
    return nuevos


def orden(c):
    """Año primero (los cursos sin año al final) y después la división: 1, 2, 10, A, B."""
    div = c["division"] or ""
    return (c["anio"] is None, c["anio"] or 0, (not div.isdigit(), int(div) if div.isdigit() else 0, div), c["nombre"])


def listar(c, inst, usuario_id):
    filas = [dict(r) for r in c.execute("""SELECT k.id, k.nombre, k.anio, k.division,
        EXISTS(SELECT 1 FROM fijados f WHERE f.curso_id=k.id AND f.usuario_id=?) fijado,
        (SELECT COUNT(*) FROM usuarios a WHERE a.curso_id=k.id AND a.rol='alumno' AND a.activo=1) alumnos,
        (SELECT COUNT(*) FROM materias m WHERE m.curso_id=k.id) materias
        FROM cursos k WHERE k.inst_id=?""", (usuario_id, inst))]
    return sorted(filas, key=orden)


def registrar(app, bd, rol, propio, log):
    @app.get("/api/cursos")
    def cursos(u=Depends(rol("admin", "preceptor")), c=Depends(bd)):
        return listar(c, u["inst_id"], u["id"])

    @app.get("/api/cursos/{cid}/alumnos")
    def alumnos_del_curso(cid: int, u=Depends(rol("admin", "preceptor", "profesor")), c=Depends(bd)):
        """Alumnos de un curso con su estado en cada materia. El profesor ve solo sus materias y no ve el DNI."""
        k = propio(c, "cursos", cid, u)
        materias = [dict(m) for m in c.execute("""SELECT m.id, m.nombre, m.profesor_id, p.nombre profesor FROM materias m
            LEFT JOIN usuarios p ON p.id=m.profesor_id WHERE m.curso_id=? ORDER BY m.nombre COLLATE NOCASE""", (cid,))]
        if u["rol"] == "profesor":
            materias = [m for m in materias if m["profesor_id"] == u["id"]]
            if not materias:
                raise HTTPException(404, "No existe")
        por_materia = {m["id"]: estados(c, m["id"]) for m in materias}
        alumnos = [{"id": a["id"], "nombre": a["nombre"], "dni": None if u["rol"] == "profesor" else a["dni"], "sin_activar": bool(a["sin_activar"]),
                    "estados": {m["id"]: por_materia[m["id"]].get(a["id"], "sin_datos") for m in materias}}
                   for a in c.execute("""SELECT x.id, x.nombre, x.dni, EXISTS(SELECT 1 FROM activaciones z WHERE z.usuario_id=x.id) sin_activar
                       FROM usuarios x WHERE x.curso_id=? AND x.rol='alumno' AND x.activo=1 ORDER BY x.nombre COLLATE NOCASE""", (cid,))]
        return {"curso": {"id": k["id"], "nombre": k["nombre"], "anio": k["anio"]},
                "materias": [{"id": m["id"], "nombre": m["nombre"], "profesor": m["profesor"]} for m in materias], "alumnos": alumnos}

    @app.post("/api/cursos")
    def crear_curso(d: NuevoCurso, u=Depends(rol("admin")), c=Depends(bd)):
        p = (d.anio, (d.division or "").strip()) if d.anio and d.division else partes_curso(d.nombre)
        if not p or not p[1]:
            raise HTTPException(422, "Escribí el curso como 4.º 9.ª o indicá el año y la división")
        anio, div = p[0], str(p[1]).upper() if not str(p[1]).isdigit() else str(int(p[1]))
        tope = c.execute("SELECT anios FROM instituciones WHERE id=?", (u["inst_id"],)).fetchone()[0]
        if anio > tope:
            raise HTTPException(422, f"Esta institución tiene {tope} años")
        i = c.execute("INSERT INTO cursos(inst_id,nombre,anio,division) VALUES(?,?,?,?)",
                      (u["inst_id"], nombre_curso(anio, div), anio, div)).lastrowid
        log(c, u["inst_id"], u["id"], "crear_curso", nombre_curso(anio, div))
        return {"id": i}

    @app.post("/api/cursos/generar")
    def generar(d: Generar, u=Depends(rol("admin")), c=Depends(bd)):
        c.execute("BEGIN")
        n = crear_cursos(c, u["inst_id"], d.divisiones, d.nombres)
        log(c, u["inst_id"], u["id"], "generar_cursos", f"{n} nuevos")
        c.execute("COMMIT")
        return {"mensaje": "No había cursos nuevos para crear." if n == 0 else "Se creó 1 curso nuevo." if n == 1 else f"Se crearon {n} cursos nuevos."}

    @app.delete("/api/cursos/{cid}")
    def borrar(cid: int, u=Depends(rol("admin")), c=Depends(bd)):
        k = propio(c, "cursos", cid, u)
        if c.execute("SELECT 1 FROM usuarios WHERE curso_id=? UNION SELECT 1 FROM materias WHERE curso_id=?", (cid, cid)).fetchone():
            raise HTTPException(409, "Ese curso tiene alumnos o materias. Pasá los alumnos a otro curso y quitá las materias primero")
        c.execute("DELETE FROM fijados WHERE curso_id=?", (cid,))
        c.execute("DELETE FROM planillas WHERE curso_id=?", (cid,))
        c.execute("DELETE FROM cursos WHERE id=?", (cid,))
        log(c, u["inst_id"], u["id"], "borrar_curso", k["nombre"])
        return {"ok": True}

    @app.put("/api/cursos/{cid}/fijar")
    def fijar(cid: int, u=Depends(rol("preceptor")), c=Depends(bd)):
        propio(c, "cursos", cid, u)
        if c.execute("DELETE FROM fijados WHERE usuario_id=? AND curso_id=?", (u["id"], cid)).rowcount:
            return {"fijado": False}
        c.execute("INSERT INTO fijados VALUES(?,?)", (u["id"], cid))
        return {"fijado": True}
