"""Materias: catálogo editable, asignación masiva a cursos, profesores y criterio de recuperación."""
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
import reglas
from estudio import estados

# Sugerencias generales, no atadas a ningún diseño curricular. Cada escuela las edita.
SUGERIDAS = ["Matemática", "Lengua y Literatura", "Prácticas del Lenguaje", "Inglés", "Historia", "Geografía",
             "Ciencias Naturales", "Ciencias Sociales", "Biología", "Física", "Química", "Educación Física",
             "Educación Artística", "Música", "Plástica", "Construcción de Ciudadanía", "Formación Ética y Ciudadana",
             "Educación Tecnológica", "Tecnología", "Informática", "Economía", "Filosofía", "Psicología", "Sociología", "Literatura"]


class Nombre(BaseModel):
    nombre: str = Field(min_length=2, max_length=80)


class Asignar(BaseModel):
    nombres: list[str] = Field(min_length=1, max_length=40)
    curso_ids: list[int] = Field(min_length=1, max_length=300)
    profesor_id: int | None = None


class ProfesorEnLote(BaseModel):
    materia_ids: list[int] = Field(min_length=1, max_length=500)
    profesor_id: int | None = None


class Regla(BaseModel):
    modo: str | None = None


def inicializar_catalogo(c, inst):
    if not c.execute("SELECT cat_init FROM instituciones WHERE id=?", (inst,)).fetchone()[0]:
        c.executemany("INSERT OR IGNORE INTO catalogo(inst_id,nombre) VALUES(?,?)", [(inst, n) for n in SUGERIDAS])
        c.execute("UPDATE instituciones SET cat_init=1 WHERE id=?", (inst,))


def registrar(app, bd, rol, propio, log):
    admin = rol("admin")

    def profesor_valido(c, pid, u):
        if pid and propio(c, "usuarios", pid, u)["rol"] != "profesor":
            raise HTTPException(422, "Ese usuario no es profesor")

    @app.get("/api/catalogo")
    def catalogo(u=Depends(admin), c=Depends(bd)):
        inicializar_catalogo(c, u["inst_id"])
        return [dict(r) for r in c.execute("""SELECT g.id, g.nombre, (SELECT COUNT(*) FROM materias m WHERE m.inst_id=g.inst_id
            AND m.nombre=g.nombre COLLATE NOCASE) cursos FROM catalogo g WHERE g.inst_id=? ORDER BY g.nombre COLLATE NOCASE""", (u["inst_id"],))]

    @app.post("/api/catalogo")
    def agregar(d: Nombre, u=Depends(admin), c=Depends(bd)):
        inicializar_catalogo(c, u["inst_id"])
        i = c.execute("INSERT INTO catalogo(inst_id,nombre) VALUES(?,?)", (u["inst_id"], " ".join(d.nombre.split()))).lastrowid
        log(c, u["inst_id"], u["id"], "catalogo_agregar", d.nombre)
        return {"id": i}

    @app.delete("/api/catalogo/{gid}")
    def quitar(gid: int, u=Depends(admin), c=Depends(bd)):
        g = propio(c, "catalogo", gid, u)
        c.execute("DELETE FROM catalogo WHERE id=?", (gid,))
        log(c, u["inst_id"], u["id"], "catalogo_quitar", g["nombre"])
        return {"ok": True}

    @app.post("/api/catalogo/restaurar")
    def restaurar(u=Depends(admin), c=Depends(bd)):
        inicializar_catalogo(c, u["inst_id"])
        n = sum(c.execute("INSERT OR IGNORE INTO catalogo(inst_id,nombre) VALUES(?,?)", (u["inst_id"], s)).rowcount for s in SUGERIDAS)
        return {"mensaje": f"Se agregaron {n} materias sugeridas." if n else "Ya estaban todas las materias sugeridas."}

    @app.get("/api/materias")
    def listar(u=Depends(rol("profesor", "admin", "preceptor")), c=Depends(bd)):
        return [dict(r) for r in c.execute("""SELECT m.id, m.nombre, m.curso_id, k.nombre curso, k.anio, k.division, m.profesor_id, p.nombre profesor,
            COALESCE(m.modo,i.modo) modo, m.modo modo_propio FROM materias m JOIN cursos k ON k.id=m.curso_id
            JOIN instituciones i ON i.id=m.inst_id LEFT JOIN usuarios p ON p.id=m.profesor_id
            WHERE m.inst_id=? AND (?<>'profesor' OR m.profesor_id=?) ORDER BY k.anio IS NULL, k.anio, k.division, k.nombre, m.nombre""",
            (u["inst_id"], u["rol"], u["id"]))]

    @app.get("/api/mis-cursos")
    def mis_cursos(u=Depends(rol("profesor")), c=Depends(bd)):
        """Los cursos donde dicta el profesor, con sus materias y cuántos alumnos deben cada una."""
        cursos = {}
        for m in c.execute("""SELECT m.id, m.nombre, m.curso_id, k.nombre curso, k.anio, k.division, m.modo FROM materias m JOIN cursos k ON k.id=m.curso_id
                WHERE m.profesor_id=? AND m.inst_id=? ORDER BY k.anio IS NULL, k.anio, k.division, k.nombre, m.nombre""", (u["id"], u["inst_id"])).fetchall():
            e = estados(c, m["id"]).values()
            k = cursos.setdefault(m["curso_id"], {"id": m["curso_id"], "nombre": m["curso"], "anio": m["anio"], "division": m["division"], "materias": [],
                "alumnos": c.execute("SELECT COUNT(*) FROM usuarios WHERE curso_id=? AND rol='alumno' AND activo=1", (m["curso_id"],)).fetchone()[0]})
            k["materias"].append({"id": m["id"], "nombre": m["nombre"], "modo_propio": m["modo"], "pendientes": sum(x == "pendiente" for x in e),
                                  "previas": sum(x == "previa" for x in e), "sin_datos": sum(x == "sin_datos" for x in e)})
        return list(cursos.values())

    @app.post("/api/materias/asignar")
    def asignar(d: Asignar, u=Depends(admin), c=Depends(bd)):
        """Una o varias materias en uno o varios cursos, con el mismo profesor si se elige."""
        for cid in set(d.curso_ids):
            propio(c, "cursos", cid, u)
        profesor_valido(c, d.profesor_id, u)
        nombres = list(dict.fromkeys(" ".join(n.split()) for n in d.nombres if n.strip()))
        if not nombres:
            raise HTTPException(422, "Elegí al menos una materia")
        inicializar_catalogo(c, u["inst_id"])
        creadas = existentes = 0
        c.execute("BEGIN")
        for n in nombres:
            c.execute("INSERT OR IGNORE INTO catalogo(inst_id,nombre) VALUES(?,?)", (u["inst_id"], n))
            for cid in dict.fromkeys(d.curso_ids):
                if c.execute("INSERT OR IGNORE INTO materias(inst_id,curso_id,nombre,profesor_id) VALUES(?,?,?,?)",
                             (u["inst_id"], cid, n, d.profesor_id)).rowcount:
                    creadas += 1
                else:
                    existentes += 1
                    if d.profesor_id:
                        c.execute("UPDATE materias SET profesor_id=? WHERE curso_id=? AND nombre=?", (d.profesor_id, cid, n))
        log(c, u["inst_id"], u["id"], "asignar_materias", f"{len(nombres)} materias × {len(set(d.curso_ids))} cursos: {creadas} nuevas")
        c.execute("COMMIT")
        partes = [f"Se crearon {creadas} materias" if creadas != 1 else "Se creó 1 materia"]
        if existentes:
            partes.append(f"{existentes} ya existían" if existentes != 1 else "1 ya existía")
        return {"creadas": creadas, "existentes": existentes, "mensaje": ", ".join(partes) + "."}

    @app.post("/api/materias/profesor")
    def profesor_en_lote(d: ProfesorEnLote, u=Depends(admin), c=Depends(bd)):
        profesor_valido(c, d.profesor_id, u)
        for mid in set(d.materia_ids):
            propio(c, "materias", mid, u)
        c.execute("BEGIN")
        for mid in set(d.materia_ids):
            c.execute("UPDATE materias SET profesor_id=? WHERE id=?", (d.profesor_id, mid))
        log(c, u["inst_id"], u["id"], "profesor_materias", f"{len(set(d.materia_ids))} materias → profesor {d.profesor_id}")
        c.execute("COMMIT")
        return {"mensaje": "Profesor asignado." if d.profesor_id else "Se quitó el profesor."}

    @app.delete("/api/materias/{mid}")
    def borrar(mid: int, u=Depends(admin), c=Depends(bd)):
        m = propio(c, "materias", mid, u)
        for tabla in ("notas", "temas", "evaluaciones", "consultas"):
            if c.execute(f"SELECT 1 FROM {tabla} WHERE materia_id=? LIMIT 1", (mid,)).fetchone():
                raise HTTPException(409, "Esa materia ya tiene notas, temas, evaluaciones o consultas, así que no se puede borrar")
        c.execute("DELETE FROM materias WHERE id=?", (mid,))
        log(c, u["inst_id"], u["id"], "borrar_materia", m["nombre"])
        return {"ok": True}

    @app.put("/api/materias/{mid}/regla")
    def regla(mid: int, d: Regla, u=Depends(rol("admin", "profesor")), c=Depends(bd)):
        m = propio(c, "materias", mid, u)
        if u["rol"] == "profesor" and m["profesor_id"] != u["id"]:
            raise HTTPException(403, "No es tu materia")
        if d.modo is not None and d.modo not in reglas.MODOS:
            raise HTTPException(422, "Criterio desconocido")
        c.execute("UPDATE materias SET modo=? WHERE id=?", (d.modo, mid))  # None = usar el de la institución
        log(c, u["inst_id"], u["id"], "regla", f"materia={mid}: {m['modo'] or 'de la institución'} → {d.modo or 'de la institución'}")
        return {"id": mid}
