"""Materiales de estudio y recuperación de contraseña."""
import base64, time
from urllib.parse import quote
from fastapi import BackgroundTasks, Depends, HTTPException, Response
from pydantic import BaseModel, Field
import correo
from db import hashear
from estudio import deudores
from importacion import codigo, sha

class Tema(BaseModel):
    titulo: str = Field(min_length=1, max_length=150)
class Material(Tema):
    url: str | None = Field(None, max_length=2000)
    archivo: str | None = Field(None, max_length=200)
    datos: str | None = Field(None, max_length=14_000_000)
class Pedido(BaseModel):
    email: str
class Cambio(Pedido):
    codigo: str
    clave: str = Field(min_length=10)

def registrar(app, bd, rol, propio, log):
    lector, profe = rol("profesor", "alumno", "admin"), rol("profesor")

    def materia(c, mid, u):
        m = propio(c, "materias", mid, u)
        if (u["rol"] == "profesor" and m["profesor_id"] != u["id"]) or (u["rol"] == "alumno" and not c.execute(
                "SELECT 1 FROM notas WHERE materia_id=? AND alumno_id=?", (mid, u["id"])).fetchone()):
            raise HTTPException(404, "No existe")

    def fila(c, tabla, id):
        r = c.execute(f"SELECT * FROM {tabla} WHERE id=?", (id,)).fetchone()
        if not r:
            raise HTTPException(404, "No existe")
        return r

    @app.get("/api/materias/{mid}/temas")
    def temas(mid: int, u=Depends(lector), c=Depends(bd)):
        materia(c, mid, u)
        return [dict(t) | {"materiales": [dict(m) for m in c.execute("SELECT id,titulo,url,archivo FROM materiales WHERE tema_id=?", (t["id"],))]}
                for t in c.execute("SELECT * FROM temas WHERE materia_id=?", (mid,)).fetchall()]

    @app.post("/api/materias/{mid}/temas")
    def crear_tema(mid: int, d: Tema, u=Depends(profe), c=Depends(bd)):
        materia(c, mid, u)
        log(c, u["inst_id"], u["id"], "crear_tema", d.titulo)
        return {"id": c.execute("INSERT INTO temas(materia_id,titulo) VALUES(?,?)", (mid, d.titulo)).lastrowid}

    @app.put("/api/temas/{tid}")
    def renombrar_tema(tid: int, d: Tema, u=Depends(profe), c=Depends(bd)):
        t = fila(c, "temas", tid)
        materia(c, t["materia_id"], u)
        c.execute("UPDATE temas SET titulo=? WHERE id=?", (d.titulo, tid))
        log(c, u["inst_id"], u["id"], "editar_tema", f"{t['titulo']} → {d.titulo}")
        return {"ok": True}

    @app.delete("/api/temas/{tid}")
    def borrar_tema(tid: int, u=Depends(profe), c=Depends(bd)):
        t = fila(c, "temas", tid)
        materia(c, t["materia_id"], u)
        if c.execute("SELECT 1 FROM materiales WHERE tema_id=?", (tid,)).fetchone():
            raise HTTPException(409, "Quitá primero los materiales de este tema")
        c.execute("DELETE FROM temas WHERE id=?", (tid,))
        log(c, u["inst_id"], u["id"], "borrar_tema", t["titulo"])
        return {"ok": True}

    @app.post("/api/temas/{tid}/materiales")
    def crear_material(tid: int, d: Material, u=Depends(profe), c=Depends(bd)):
        materia(c, fila(c, "temas", tid)["materia_id"], u)
        url, blob = (d.url or "").strip() or None, None
        if bool(url) == bool(d.datos):
            raise HTTPException(422, "Cargá un enlace o un archivo (uno de los dos)")
        if url and not url.lower().startswith(("https://", "http://")):
            raise HTTPException(422, "El enlace debe empezar con https://")
        if d.datos:
            if not (d.archivo or "").lower().endswith((".pdf", ".png", ".jpg", ".jpeg", ".webp", ".docx", ".pptx", ".xlsx", ".txt")):
                raise HTTPException(422, "Tipo de archivo no permitido")
            blob = base64.b64decode(d.datos)
        log(c, u["inst_id"], u["id"], "crear_material", d.titulo)
        i = c.execute("INSERT INTO materiales(tema_id,titulo,url,archivo,datos) VALUES(?,?,?,?,?)",
                      (tid, d.titulo, url, d.archivo if blob else None, blob)).lastrowid
        mid = fila(c, "temas", tid)["materia_id"]
        nombre = c.execute("SELECT nombre FROM materias WHERE id=?", (mid,)).fetchone()[0]
        for a in deudores(c, mid):
            c.execute("INSERT INTO avisos(usuario_id,texto,fecha) VALUES(?,?,date('now','-3 hours'))", (a, f"Nuevo material en {nombre}: {d.titulo}"))
        return {"id": i}

    @app.delete("/api/materiales/{id}")
    def borrar_material(id: int, u=Depends(profe), c=Depends(bd)):
        m = fila(c, "materiales", id)
        materia(c, fila(c, "temas", m["tema_id"])["materia_id"], u)
        c.execute("DELETE FROM materiales WHERE id=?", (id,))
        log(c, u["inst_id"], u["id"], "borrar_material", m["titulo"])
        return {"ok": True}

    @app.get("/api/materiales/{id}/archivo")
    def descargar(id: int, u=Depends(lector), c=Depends(bd)):
        m = fila(c, "materiales", id)
        materia(c, fila(c, "temas", m["tema_id"])["materia_id"], u)
        if m["datos"] is None:
            raise HTTPException(404, "No hay archivo")
        return Response(m["datos"], media_type="application/octet-stream", headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(m["archivo"]), "X-Content-Type-Options": "nosniff"})

    @app.post("/api/recuperar")
    def recuperar(d: Pedido, tareas: BackgroundTasks, c=Depends(bd)):
        if not correo.configurado():
            raise HTTPException(503, "El envío de correo no está configurado. Avisá en tu escuela")
        u = c.execute("SELECT * FROM usuarios WHERE email=?", (d.email.strip().lower(),)).fetchone()
        if u and "@" in u["email"] and not c.execute("SELECT 1 FROM recuperaciones WHERE usuario_id=? AND vence>?",
                                                     (u["id"], time.time() + 840)).fetchone():  # 1 por minuto
            k = codigo()
            c.execute("INSERT OR REPLACE INTO recuperaciones VALUES(?,?,?,0)", (u["id"], sha(k), time.time() + 900))
            tareas.add_task(correo.enviar, u["email"], "Recuperar contraseña", f"Tu código es {k}")
        return {"mensaje": "Si el correo está registrado, te enviamos un código"}

    @app.post("/api/restablecer")
    def restablecer(d: Cambio, c=Depends(bd)):
        r = c.execute("""SELECT r.*, u.inst_id FROM recuperaciones r JOIN usuarios u ON u.id=r.usuario_id
            WHERE u.email=? AND r.vence>? AND r.intentos<5""", (d.email.strip().lower(), time.time())).fetchone()
        if not r or r["codigo"] != sha(d.codigo.strip().upper()):
            if r:
                c.execute("UPDATE recuperaciones SET intentos=intentos+1 WHERE usuario_id=?", (r["usuario_id"],))
            raise HTTPException(400, "Código incorrecto o vencido")
        uid = r["usuario_id"]
        c.execute("BEGIN")
        c.execute("UPDATE usuarios SET clave=?, fallos=0, bloqueado=0 WHERE id=?", (hashear(d.clave), uid))
        c.execute("DELETE FROM sesiones WHERE usuario_id=?", (uid,))
        c.execute("DELETE FROM recuperaciones WHERE usuario_id=?", (uid,))
        log(c, r["inst_id"], uid, "clave", "contraseña restablecida")
        c.execute("COMMIT")
        return {"mensaje": "Contraseña cambiada"}
