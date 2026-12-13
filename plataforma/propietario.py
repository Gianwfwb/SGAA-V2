"""Panel del Owner: ve y administra todas las instituciones, sus directores y la escuela de demostración."""
import os, time
from typing import Literal
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
import configuracion, demo, reglas, registro
from db import hashear
from configuracion import Ajustes
from cursos import crear_cursos, listar as listar_cursos
from estudio import resumen
from materias import inicializar_catalogo
from version import FECHA, VERSION

CORREO = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class NuevaInstitucion(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    localidad: str | None = Field(None, max_length=80)
    provincia: str | None = Field(None, max_length=60)
    modalidad: str | None = Field(None, max_length=60)
    contacto: str | None = Field(None, max_length=120)
    anios: int = Field(6, ge=1, le=8)
    divisiones: list[int] = Field(default_factory=list, max_length=8)
    nombres: Literal["numeros", "letras"] = "numeros"
    regimen: str = "cuatrimestral"
    minima: float = Field(6, ge=1, le=10)
    minima_rec: float | None = Field(None, ge=0, le=10)
    modo: str = "todos"
    instancias: str = "DIC,FEB"
    dominio: str | None = Field(None, max_length=100)
    exigir_dominio: bool = False
    admin_nombre: str = Field(min_length=2, max_length=100)
    admin_email: str = Field(pattern=CORREO)
    admin_clave: str = Field(min_length=10)


class NuevoDirector(BaseModel):
    nombre: str = Field(min_length=2, max_length=100)
    email: str = Field(pattern=CORREO)
    clave: str = Field(min_length=10)


class Estado(BaseModel):
    activo: bool


class Clave(BaseModel):
    clave: str = Field(min_length=10)


def servicios():
    """Qué está configurado en este servidor. Nada se simula: si falta algo, se dice."""
    smtp = bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM"))
    ruta = os.getenv("DB_PATH")
    return {"ia": bool(os.getenv("ANTHROPIC_API_KEY")),
            "correo": "smtp" if smtp else "consola" if os.getenv("CORREO_EN_CONSOLA") == "1" else None,
            "almacenamiento": "disco" if ruta else "temporal" if os.getenv("RENDER") else "local",
            "ruta_base": ruta or "escuela.db", "classroom": False,
            "cookie_segura": os.getenv("COOKIE_SECURE", "1") == "1", "version": VERSION, "fecha": FECHA}


def registrar(app, bd, rol, propio, log, alta):
    owner = rol("owner")

    def institucion(c, iid):
        if not c.execute("SELECT 1 FROM instituciones WHERE id=?", (iid,)).fetchone():
            raise HTTPException(404, "No existe esa institución")

    @app.get("/api/panel")
    def panel(u=Depends(owner), c=Depends(bd)):
        uno = lambda sql, *a: c.execute(sql, a).fetchone()[0]
        ahora = time.time()
        return {"instituciones": uno("SELECT COUNT(*) FROM instituciones WHERE demo=0"), "demostracion": uno("SELECT COUNT(*) FROM instituciones WHERE demo=1"),
                "suspendidas": uno("SELECT COUNT(*) FROM instituciones WHERE activa=0"),
                "personas": {r["rol"]: r["n"] for r in c.execute("SELECT u.rol, COUNT(*) n FROM usuarios u JOIN instituciones i ON i.id=u.inst_id WHERE u.activo=1 AND i.demo=0 GROUP BY u.rol")},
                "sin_activar": uno("SELECT COUNT(*) FROM activaciones a JOIN usuarios u ON u.id=a.usuario_id JOIN instituciones i ON i.id=u.inst_id WHERE i.demo=0"),
                "cuentas_bloqueadas": uno("SELECT COUNT(*) FROM usuarios WHERE bloqueado>?", ahora), "sesiones_activas": uno("SELECT COUNT(*) FROM sesiones WHERE expira>?", ahora),
                "servicios": servicios(), "actividad": registro.listar(c, None, None, "", "", 0)["filas"][:12],
                "errores": [dict(r) | {"fecha": r["fecha"].replace(" ", "T") + "Z"} for r in c.execute("SELECT fecha, ruta, tipo FROM errores ORDER BY id DESC LIMIT 10")]}

    @app.get("/api/integraciones")
    def integraciones(u=Depends(rol("owner", "admin"))):
        """Qué servicios externos están conectados en este servidor (sin mostrar claves ni rutas)."""
        s = servicios()
        return {"ia": s["ia"], "correo": s["correo"], "classroom": False}

    @app.get("/api/opciones")
    def opciones(u=Depends(rol("owner", "admin", "profesor"))):
        return configuracion.opciones()

    @app.get("/api/instituciones")
    def listar(u=Depends(owner), c=Depends(bd)):
        return [dict(r) | {"activa": bool(r["activa"]), "demo": bool(r["demo"])} for r in c.execute("""SELECT i.id, i.nombre, i.localidad, i.provincia, i.activa, i.demo, i.creada, i.periodos,
            (SELECT COUNT(*) FROM usuarios WHERE inst_id=i.id AND rol='alumno' AND activo=1) alumnos,
            (SELECT COUNT(*) FROM usuarios WHERE inst_id=i.id AND rol='profesor' AND activo=1) profesores,
            (SELECT COUNT(*) FROM usuarios WHERE inst_id=i.id AND rol='preceptor' AND activo=1) preceptores,
            (SELECT COUNT(*) FROM usuarios WHERE inst_id=i.id AND rol='admin' AND activo=1) directores,
            (SELECT COUNT(*) FROM cursos WHERE inst_id=i.id) cursos, (SELECT COUNT(*) FROM materias WHERE inst_id=i.id) materias
            FROM instituciones i ORDER BY i.demo, i.nombre COLLATE NOCASE""")]

    @app.get("/api/instituciones/{iid}")
    def detalle(iid: int, u=Depends(owner), c=Depends(bd)):
        institucion(c, iid)
        por_anio = {}
        for k in listar_cursos(c, iid, 0):
            por_anio.setdefault(k["anio"], []).append({"id": k["id"], "nombre": k["nombre"], "alumnos": k["alumnos"], "materias": k["materias"]})
        return {"ajustes": configuracion.describir(c, iid),
                "personas": {r["rol"]: r["n"] for r in c.execute("SELECT rol, COUNT(*) n FROM usuarios WHERE inst_id=? AND activo=1 GROUP BY rol", (iid,))},
                "sin_activar": c.execute("SELECT COUNT(*) FROM activaciones a JOIN usuarios u ON u.id=a.usuario_id WHERE u.inst_id=?", (iid,)).fetchone()[0],
                "directores": [dict(r) | {"activo": bool(r["activo"])} for r in c.execute(
                    "SELECT id, nombre, CASE WHEN instr(email,'@')>0 THEN email END email, activo FROM usuarios WHERE inst_id=? AND rol='admin' ORDER BY nombre", (iid,))],
                "cursos_por_anio": [{"anio": a, "cursos": ks} for a, ks in por_anio.items()],
                "estadisticas": resumen(c, iid),
                "actividad": registro.listar(c, iid, None, "", "", 0)["filas"][:15]}

    @app.post("/api/instituciones")
    def crear(d: NuevaInstitucion, u=Depends(owner), c=Depends(bd)):
        if d.regimen not in reglas.REGIMENES or d.modo not in reglas.MODOS or d.instancias not in reglas.CONJUNTOS_INSTANCIAS:
            raise HTTPException(422, "Elegí un régimen, un criterio y unas instancias de la lista")
        c.execute("BEGIN")
        i = c.execute("INSERT INTO instituciones(nombre,periodos,minima,modo,anios,instancias,creada,cat_init) VALUES(?,?,?,?,?,?,datetime('now'),0)",
                      (" ".join(d.nombre.split()), reglas.REGIMENES[d.regimen]["periodos"], d.minima, d.modo, d.anios, d.instancias)).lastrowid
        configuracion.aplicar(c, i, Ajustes(localidad=d.localidad, provincia=d.provincia, modalidad=d.modalidad, contacto=d.contacto,
                                            minima_rec=d.minima_rec, dominio=d.dominio, exigir_dominio=d.exigir_dominio or None), u["id"], True, log)
        alta(c, i, "admin", d.admin_nombre, d.admin_email, d.admin_clave)
        n = crear_cursos(c, i, d.divisiones, d.nombres) if d.divisiones else 0
        inicializar_catalogo(c, i)
        log(c, i, u["id"], "crear_institucion", f"{d.nombre}: {n} cursos")
        c.execute("COMMIT")
        return {"id": i, "cursos": n}

    @app.put("/api/instituciones/{iid}")
    def editar(iid: int, d: Ajustes, u=Depends(owner), c=Depends(bd)):
        institucion(c, iid)
        c.execute("BEGIN")
        cambios = configuracion.aplicar(c, iid, d, u["id"], True, log)
        c.execute("COMMIT")
        return {"cambios": cambios, "mensaje": "Se guardaron los cambios." if cambios else "No había nada para cambiar."}

    @app.post("/api/instituciones/{iid}/director")
    def agregar_director(iid: int, d: NuevoDirector, u=Depends(owner), c=Depends(bd)):
        institucion(c, iid)
        n = alta(c, iid, "admin", d.nombre, d.email, d.clave)
        log(c, iid, u["id"], "owner_admin", f"Se agregó a {d.nombre} como director")
        return {"id": n}

    @app.get("/api/owner/usuarios")
    def usuarios(q: str = "", r: str = "", inst_id: int | None = None, pagina: int = 0, u=Depends(owner), c=Depends(bd)):
        donde = "x.rol<>'owner' AND (x.nombre LIKE ? OR COALESCE(x.dni,'') LIKE ? OR x.email LIKE ?) AND (?='' OR x.rol=?) AND (? IS NULL OR x.inst_id=?)"
        args = (f"%{q}%", f"%{q}%", f"%{q}%", r, r, inst_id, inst_id)
        total = c.execute(f"SELECT COUNT(*) FROM usuarios x WHERE {donde}", args).fetchone()[0]
        filas = [dict(f) | {"activo": bool(f["activo"])} for f in c.execute(f"""SELECT x.id, x.nombre, x.rol, x.activo, x.inst_id, i.nombre institucion, k.nombre curso,
            CASE WHEN instr(x.email,'@')>0 THEN x.email END email FROM usuarios x LEFT JOIN instituciones i ON i.id=x.inst_id
            LEFT JOIN cursos k ON k.id=x.curso_id WHERE {donde} ORDER BY i.nombre, x.rol, x.nombre COLLATE NOCASE LIMIT 50 OFFSET ?""", (*args, max(0, pagina) * 50))]
        return {"total": total, "pagina": max(0, pagina), "por_pagina": 50, "filas": filas}

    def persona(c, uid):
        x = c.execute("SELECT * FROM usuarios WHERE id=?", (uid,)).fetchone()
        if not x or x["rol"] == "owner":
            raise HTTPException(404, "No existe")
        return x

    @app.put("/api/owner/usuarios/{uid}")
    def activar_cuenta(uid: int, d: Estado, u=Depends(owner), c=Depends(bd)):
        x = persona(c, uid)
        c.execute("UPDATE usuarios SET activo=? WHERE id=?", (d.activo, uid))
        if not d.activo:
            c.execute("DELETE FROM sesiones WHERE usuario_id=?", (uid,))
        log(c, x["inst_id"], u["id"], "owner_cuenta", f"id={uid} {'activa=True' if d.activo else 'activa=False'}")
        return {"ok": True}

    @app.put("/api/owner/usuarios/{uid}/clave")
    def clave_provisoria(uid: int, d: Clave, u=Depends(owner), c=Depends(bd)):
        """Para cuando una persona perdió el acceso y el correo todavía no está configurado en el servidor."""
        x = persona(c, uid)
        if "@" not in x["email"]:
            raise HTTPException(422, "Esa persona todavía no activó su cuenta: dale un código de activación")
        c.execute("UPDATE usuarios SET clave=?, fallos=0, bloqueado=0 WHERE id=?", (hashear(d.clave), uid))
        c.execute("DELETE FROM sesiones WHERE usuario_id=?", (uid,))
        log(c, x["inst_id"], u["id"], "owner_clave", f"id={uid}")
        return {"mensaje": "Contraseña cambiada. Pedile que la cambie al ingresar, en «Mi perfil»."}

    # --- Escuela de demostración -------------------------------------------------------------
    @app.get("/api/demo")
    def ver_demo(u=Depends(owner), c=Depends(bd)):
        i = c.execute("SELECT id FROM instituciones WHERE demo=1").fetchone()
        if not i:
            return {"existe": False, "sugerida": demo.sugerir_clave()}
        return {"existe": True, "inst_id": i[0], "cuentas": demo.cuentas(c, i[0]), "sin_activar": demo.sin_activar(c, i[0])}

    @app.post("/api/demo")
    def crear_demo(d: Clave, u=Depends(owner), c=Depends(bd)):
        try:
            r = demo.crear(c, d.clave)
        except ValueError as e:
            raise HTTPException(409, str(e))
        log(c, r["inst_id"], u["id"], "demo", "Se creó la escuela de demostración")
        return r | {"sin_activar": demo.sin_activar(c, r["inst_id"])}

    @app.put("/api/demo/clave")
    def clave_demo(d: Clave, u=Depends(owner), c=Depends(bd)):
        i = c.execute("SELECT id FROM instituciones WHERE demo=1").fetchone()
        if not i:
            raise HTTPException(404, "No hay escuela de demostración")
        demo.cambiar_clave(c, i[0], d.clave)
        log(c, i[0], u["id"], "demo", "Se cambió la contraseña de las cuentas de demostración")
        return {"mensaje": "Listo: todas las cuentas de demostración usan la contraseña nueva."}

    @app.delete("/api/demo")
    def borrar_demo(u=Depends(owner), c=Depends(bd)):
        i = c.execute("SELECT id FROM instituciones WHERE demo=1").fetchone()
        if not i:
            raise HTTPException(404, "No hay escuela de demostración")
        demo.borrar(c, i[0])
        log(c, None, u["id"], "demo", "Se borró la escuela de demostración")
        return {"mensaje": "La escuela de demostración se borró por completo."}
