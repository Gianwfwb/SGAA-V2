"""Núcleo del servidor: sesiones, ingreso, perfil, importación de personas y unión de todos los módulos."""
import asyncio, getpass, hashlib, logging, os, secrets, sqlite3, sys, time
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Literal
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
import configuracion, contenidos, correo, cursos, demo, estudio, gestion, importacion, instalacion, materias, notas, planillas, propietario, registro, reglas
from avisos import hoy, revisar
from db import conectar, hashear, verificar
from version import FECHA, VERSION

RAIZ = Path(__file__).parent / "static"
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".json": "application/json"}
FALSA = hashear("x")  # iguala tiempos cuando el correo no existe
CORREO = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


@asynccontextmanager
async def ciclo(_):
    try:
        c = conectar()
        if demo.semilla(c):
            logging.warning("SEMILLA_DEMO: se creó el Owner de prueba y la escuela de demostración (solo para pruebas)")
        c.close()
    except Exception:
        logging.exception("No se pudo preparar la base de datos")

    async def cada_hora():
        while True:
            try:
                c = conectar()
                revisar(c, hoy())
                c.execute("DELETE FROM sesiones WHERE expira<?", (time.time(),))
                c.close()
            except Exception:
                logging.exception("No se pudieron revisar los plazos")
            await asyncio.sleep(3600)

    tarea = asyncio.create_task(cada_hora())
    yield
    tarea.cancel()


app = FastAPI(title="Materias pendientes", lifespan=ciclo, docs_url=None, redoc_url=None, openapi_url=None)

CAMPOS = {"email": "Correo electrónico", "clave": "Contraseña", "nueva": "Contraseña nueva", "actual": "Contraseña actual", "nombre": "Nombre",
          "apellido": "Apellido", "dni": "DNI", "codigo": "Código", "curso_id": "Curso", "materia_id": "Materia", "periodo": "Período",
          "admin_nombre": "Nombre del director", "admin_email": "Correo del director", "admin_clave": "Contraseña del director",
          "limite": "Fecha límite", "fecha": "Fecha", "hora": "Hora", "temas": "Temas", "texto": "Texto", "titulo": "Título", "nota": "Nota",
          "minima": "Nota mínima", "pregunta": "Pregunta", "csv": "Planilla", "datos": "Archivo", "clave_instalacion": "Clave de instalación",
          "correo": "Correo electrónico", "anios": "Cantidad de años", "divisiones": "Divisiones", "nombres": "Materias", "curso_ids": "Cursos"}


@app.exception_handler(RequestValidationError)
async def datos_invalidos(_, e):
    partes = []
    for x in e.errors()[:3]:
        campo = CAMPOS.get(str(x["loc"][-1]), str(x["loc"][-1]))
        ctx, tipo = x.get("ctx") or {}, x["type"]
        partes.append(f"Falta completar «{campo}»" if tipo == "missing" else
                      f"«{campo}» es demasiado corto (mínimo {ctx.get('min_length')} caracteres)" if tipo in ("string_too_short", "too_short") else
                      f"«{campo}» es demasiado largo (máximo {ctx.get('max_length')} caracteres)" if tipo in ("string_too_long", "too_long") else
                      f"«{campo}» no tiene un formato válido" if tipo in ("string_pattern_mismatch", "string_type", "date_from_datetime_parsing", "time_parsing", "date_parsing") else
                      f"«{campo}» está fuera de lo permitido" if tipo in ("greater_than_equal", "less_than_equal", "greater_than", "less_than") else
                      f"Elegí una opción válida en «{campo}»" if tipo in ("literal_error", "enum") else f"Revisá «{campo}»")
    return JSONResponse({"detail": "Revisá los datos: " + "; ".join(partes) + "."}, 422)


@app.exception_handler(sqlite3.IntegrityError)
def duplicado(_, e):
    t = str(e)
    mensaje = ("Ese correo electrónico ya está registrado" if "usuarios.email" in t else
               "Ese DNI ya está cargado en la institución" if "usuarios.inst_id, usuarios.dni" in t else
               "Ese curso ya existe" if "cursos." in t else
               "Esa materia ya existe en ese curso" if "materias." in t else
               "Esa materia ya está en el catálogo" if "catalogo." in t else
               "Esa operación hace referencia a algo que no existe o que todavía se está usando" if "FOREIGN KEY" in t else
               "Ese dato ya existe")
    return JSONResponse({"detail": mensaje}, 409)


@app.exception_handler(Exception)
async def inesperado(req: Request, e):
    logging.exception("Error no controlado en %s", req.url.path)
    try:
        c = conectar()
        c.execute("INSERT INTO errores(ruta,tipo) VALUES(?,?)", (req.url.path[:200], type(e).__name__))
        c.close()
    except Exception:
        pass
    return JSONResponse({"detail": "Ocurrió un error inesperado. Probá de nuevo; si sigue pasando, avisá a quien administra la plataforma."}, 500)


def bd():
    c = conectar()
    try:
        yield c
    finally:
        c.close()


def sha(t):
    return hashlib.sha256(t.encode()).hexdigest()


def actual(req: Request, c=Depends(bd)):
    u = c.execute("""SELECT u.* FROM sesiones s JOIN usuarios u ON u.id=s.usuario_id LEFT JOIN instituciones i ON i.id=u.inst_id
        WHERE s.token=? AND s.expira>? AND u.activo=1 AND (u.inst_id IS NULL OR i.activa=1)""",
                  (sha(req.cookies.get("sesion", "")), time.time())).fetchone()
    if not u:
        raise HTTPException(401, "Iniciá sesión")
    return u


def rol(*roles):
    def dep(u=Depends(actual)):
        if u["rol"] not in roles:
            raise HTTPException(403, "No tenés permiso para hacer esto")
        return u
    return dep


def propio(c, tabla, id, u):
    """Única forma de leer por ID: siempre filtra por institución."""
    r = c.execute(f"SELECT * FROM {tabla} WHERE id=? AND inst_id=?", (id, u["inst_id"])).fetchone()
    if not r:
        raise HTTPException(404, "No existe")
    return r


def log(c, inst, usuario, accion, detalle):
    c.execute("INSERT INTO auditoria(inst_id,usuario_id,accion,detalle) VALUES(?,?,?,?)", (inst, usuario, accion, detalle))


def alta(c, inst, rol_, nombre, email, clave, dni=None, curso=None):
    return c.execute("INSERT INTO usuarios(inst_id,rol,nombre,email,clave,dni,curso_id) VALUES(?,?,?,?,?,?,?)",
                     (inst, rol_, " ".join(nombre.split()), email.strip().lower(), hashear(clave), dni, curso)).lastrowid


# --- Páginas estáticas ---------------------------------------------------------------------------
def archivo(ruta):
    f = (RAIZ / ruta).resolve()
    if RAIZ.resolve() not in f.parents or not f.is_file() or f.suffix not in TIPOS or f.name.startswith("index_viejo"):
        raise HTTPException(404, "No existe")
    return FileResponse(f, media_type=TIPOS[f.suffix], headers={"Cache-Control": "no-cache"})


@app.get("/")
def inicio():
    return archivo("index.html")


@app.get("/static/{ruta:path}")
def estatico(ruta: str):
    return archivo(ruta)


# --- Ingreso y sesión ----------------------------------------------------------------------------
class Login(BaseModel):
    email: str = Field(max_length=200)
    clave: str = Field(max_length=200)


class CambioClave(BaseModel):
    actual: str = Field(max_length=200)
    nueva: str = Field(min_length=10, max_length=200)


@app.post("/api/login")
def login(d: Login, res: Response, c=Depends(bd)):
    u = c.execute("SELECT * FROM usuarios WHERE email=?", (d.email.strip().lower(),)).fetchone()
    ok = verificar(d.clave, u["clave"] if u else FALSA)
    if not u or not ok or u["bloqueado"] > time.time():
        if u and not ok:
            n = u["fallos"] + 1
            c.execute("UPDATE usuarios SET fallos=?, bloqueado=? WHERE id=?", (n % 5, time.time() + 900 if n >= 5 else u["bloqueado"], u["id"]))
        raise HTTPException(401, "Datos incorrectos o cuenta bloqueada temporalmente")
    if not u["activo"]:
        raise HTTPException(403, "Tu cuenta está desactivada. Consultá en tu institución")
    if u["inst_id"] and not c.execute("SELECT activa FROM instituciones WHERE id=?", (u["inst_id"],)).fetchone()[0]:
        raise HTTPException(403, "La institución está suspendida. Comunicate con quien administra la plataforma")
    t = secrets.token_urlsafe(32)
    c.execute("UPDATE usuarios SET fallos=0 WHERE id=?", (u["id"],))
    c.execute("INSERT INTO sesiones VALUES(?,?,?)", (sha(t), u["id"], time.time() + 28800))
    res.set_cookie("sesion", t, httponly=True, samesite="strict", max_age=28800, secure=os.getenv("COOKIE_SECURE", "1") == "1")
    return {"ok": True}


@app.post("/api/logout")
def logout(req: Request, res: Response, c=Depends(bd)):
    """Cierra solo esta sesión (la de este navegador)."""
    c.execute("DELETE FROM sesiones WHERE token=?", (sha(req.cookies.get("sesion", "")),))
    res.delete_cookie("sesion")
    return {"ok": True}


@app.post("/api/logout-todos")
def logout_todos(res: Response, u=Depends(actual), c=Depends(bd)):
    c.execute("DELETE FROM sesiones WHERE usuario_id=?", (u["id"],))
    res.delete_cookie("sesion")
    return {"ok": True}


def datos_de(u, c):
    r = {"id": u["id"], "nombre": u["nombre"], "rol": u["rol"], "email": u["email"] if "@" in u["email"] else None, "version": VERSION, "inst": None}
    if not u["inst_id"]:
        return r
    i = c.execute("SELECT * FROM instituciones WHERE id=?", (u["inst_id"],)).fetchone()
    cfg = reglas.config(i)
    codigos = [*cfg["periodos"], *cfg["instancias"], "PREVIA", *("R" + p for p in cfg["periodos"])]
    r["curso"] = (c.execute("SELECT nombre FROM cursos WHERE id=?", (u["curso_id"],)).fetchone() or [None])[0]
    r["inst"] = {"id": i["id"], "nombre": i["nombre"], "color": i["color"], "logo": bool(i["logo"]), "demo": bool(i["demo"]), "anios": i["anios"],
                 "periodos": cfg["periodos"], "instancias": list(cfg["instancias"]), "etiquetas": {k: reglas.etiqueta(k) for k in codigos},
                 "minima": cfg["minima"], "minima_rec": cfg["minima_rec"] if cfg["minima_rec"] is not None else cfg["minima"],
                 "modo": cfg["modo"], "modo_titulo": reglas.MODOS[cfg["modo"]][0], "modo_ayuda": reglas.MODOS[cfg["modo"]][1],
                 "recupera_por_periodo": cfg["modo"] == "periodo", "dominio": i["dominio"]}
    return r


@app.get("/api/yo")
def yo(u=Depends(actual), c=Depends(bd)):
    return datos_de(u, c)


@app.get("/api/sesion")
def sesion(req: Request, c=Depends(bd)):
    """Igual que /api/yo, pero sin sesión responde con yo=null en lugar de un error: así el navegador no registra un fallo al abrir la página."""
    try:
        return {"yo": datos_de(actual(req, c), c)}
    except HTTPException:
        return {"yo": None}


@app.put("/api/clave")
def cambiar_clave(d: CambioClave, req: Request, u=Depends(actual), c=Depends(bd)):
    if not verificar(d.actual, u["clave"]):
        raise HTTPException(400, "La contraseña actual no es correcta")
    c.execute("BEGIN")
    c.execute("UPDATE usuarios SET clave=? WHERE id=?", (hashear(d.nueva), u["id"]))
    c.execute("DELETE FROM sesiones WHERE usuario_id=? AND token<>?", (u["id"], sha(req.cookies.get("sesion", ""))))
    log(c, u["inst_id"], u["id"], "clave", "Cambió su propia contraseña")
    c.execute("COMMIT")
    return {"mensaje": "Contraseña cambiada. Se cerraron tus sesiones en otros dispositivos."}


# --- Personas: importación, alta individual y activación ------------------------------------------
class Importar(BaseModel):
    tipo: Literal["alumnos", "profesores", "preceptores", "directivos"]
    archivo: str = Field(max_length=200)
    datos: str = Field(max_length=7_000_000)
    mapeo: dict[str, str] | None = None
    confirmar: bool = False
    regenerar: bool = False


class Persona(BaseModel):
    rol: Literal["alumno", "profesor", "preceptor", "admin"]
    nombre: str = Field(min_length=1, max_length=80)
    apellido: str = Field(min_length=1, max_length=80)
    dni: str = Field(max_length=20)
    correo: str = Field("", max_length=200)
    curso_id: int | None = None


class Activar(BaseModel):
    dni: str = Field(min_length=6, max_length=15)
    codigo: str = Field("", max_length=30)
    email: str = Field(pattern=CORREO, max_length=200)
    clave: str = Field(min_length=10, max_length=200)
    codigo_correo: str | None = Field(None, max_length=30)


@app.post("/api/importar")
def importar_personas(d: Importar, u=Depends(rol("admin")), c=Depends(bd)):
    try:
        cab, filas = importacion.leer_tabla(d.archivo, d.datos)
    except Exception:
        raise HTTPException(422, "No se pudo leer el archivo. Usá un Excel (.xlsx) o un CSV de hasta 3000 filas, con los títulos de las columnas en la primera fila")
    c.execute("BEGIN")
    r = importacion.importar(c, u["inst_id"], d.tipo, cab, filas, d.mapeo, d.confirmar, d.regenerar)
    if d.confirmar:
        log(c, u["inst_id"], u["id"], "importar", f"{d.tipo}: {r['nuevos']} nuevos, {len(r['errores'])} con error")
    c.execute("COMMIT")
    return r


@app.get("/api/importar/plantilla/{tipo}")
def plantilla(tipo: str, formato: str = "xlsx", u=Depends(rol("admin"))):
    if tipo not in importacion.PLANTILLAS or formato not in ("csv", "xlsx"):
        raise HTTPException(404, "No existe esa plantilla")
    mime = "text/csv; charset=utf-8" if formato == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(importacion.plantilla(tipo, formato), media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="plantilla_{tipo}.{formato}"'})


@app.post("/api/personas")
def agregar_persona(d: Persona, u=Depends(rol("admin")), c=Depends(bd)):
    """Alta de una sola persona: queda sin activar y se obtiene su código para entregárselo."""
    curso = propio(c, "cursos", d.curso_id, u)["nombre"] if d.curso_id else ""
    tipo = {"alumno": "alumnos", "profesor": "profesores", "preceptor": "preceptores", "admin": "directivos"}[d.rol]
    c.execute("BEGIN")
    r = importacion.importar(c, u["inst_id"], tipo, ["Nombre", "Apellido", "DNI", "Curso", "Correo electrónico"],
                             [[d.nombre, d.apellido, d.dni, curso, d.correo]], None, True, False)
    if r["errores"]:
        c.execute("ROLLBACK")
        raise HTTPException(422, r["errores"][0].split(": ", 1)[-1].capitalize())
    if r["codigos"]:
        log(c, u["inst_id"], u["id"], "crear_usuario", f"{d.rol} {d.apellido}, {d.nombre}")
    c.execute("COMMIT")
    return {"codigos": r["codigos"], "existentes": r["existentes"]}


@app.post("/api/activar")
def activar(d: Activar, c=Depends(bd)):
    try:
        mensaje = importacion.activar(c, d, correo.enviar, os.getenv("VERIFICAR_CORREO", "1") == "1", hashear)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except correo.SinCorreo:
        raise HTTPException(503, "El envío de correo no está configurado en este servidor. Avisá en tu institución")
    except OSError:
        raise HTTPException(502, "No se pudo enviar el correo. Probá de nuevo en unos minutos")
    if not mensaje:
        raise HTTPException(400, "Los datos no coinciden, el código venció o hubo demasiados intentos")
    return {"mensaje": mensaje, "listo": mensaje == importacion.ACTIVADA}


# --- Plazos de las planillas ---------------------------------------------------------------------
class Plazo(BaseModel):
    periodo: str = Field(max_length=10)
    limite: date
    gracia: int = Field(0, ge=0, le=60)
    cada: int = Field(3, ge=1, le=60)


@app.get("/api/plazos")
def ver_plazos(u=Depends(rol("admin", "preceptor")), c=Depends(bd)):
    return [dict(r) | {"etiqueta": reglas.etiqueta(r["periodo"])} for r in c.execute(
        "SELECT periodo, limite, gracia, cada FROM plazos WHERE inst_id=? ORDER BY limite", (u["inst_id"],))]


@app.put("/api/plazos")
def fijar_plazo(d: Plazo, u=Depends(rol("admin")), c=Depends(bd)):
    p = d.periodo.strip().upper()
    inst = c.execute("SELECT * FROM instituciones WHERE id=?", (u["inst_id"],)).fetchone()
    if p not in planillas.periodos_validos(inst):
        raise HTTPException(422, "Ese período no existe en tu institución")
    c.execute("INSERT OR REPLACE INTO plazos VALUES(?,?,?,?,?)", (u["inst_id"], p, d.limite.isoformat(), d.gracia, d.cada))
    log(c, u["inst_id"], u["id"], "plazo", f"{reglas.etiqueta(p)}: vence el {d.limite:%d/%m/%Y}")
    revisar(c, hoy())
    return {"ok": True}


@app.delete("/api/plazos/{periodo}")
def quitar_plazo(periodo: str, u=Depends(rol("admin")), c=Depends(bd)):
    c.execute("DELETE FROM plazos WHERE inst_id=? AND periodo=?", (u["inst_id"], periodo.upper()))
    log(c, u["inst_id"], u["id"], "plazo", f"Quitó el plazo de {reglas.etiqueta(periodo.upper())}")
    return {"ok": True}


# --- Alumno: sus materias ------------------------------------------------------------------------
@app.get("/api/mis-materias")
def mis_materias(u=Depends(rol("alumno")), c=Depends(bd)):
    inst = c.execute("SELECT * FROM instituciones WHERE id=?", (u["inst_id"],)).fetchone()
    salida = []
    for m in c.execute("""SELECT m.id, m.nombre, m.modo, k.nombre curso, k.anio, k.division, p.nombre profesor FROM materias m JOIN cursos k ON k.id=m.curso_id
            LEFT JOIN usuarios p ON p.id=m.profesor_id WHERE m.inst_id=? AND EXISTS(SELECT 1 FROM notas n WHERE n.materia_id=m.id AND n.alumno_id=?)
            ORDER BY m.nombre""", (u["inst_id"], u["id"])).fetchall():
        n = {r[0]: r[1] for r in c.execute("SELECT periodo, nota FROM notas WHERE materia_id=? AND alumno_id=?", (m["id"], u["id"]))}
        estado, adeudados, sin_nota = reglas.evaluar_inst(n, inst, m["modo"])
        prox = c.execute("""SELECT fecha, hora, temas, aula, indicaciones FROM evaluaciones WHERE materia_id=? AND fecha>=date('now','-3 hours')
            ORDER BY fecha, hora LIMIT 1""", (m["id"],)).fetchone()
        salida.append({"materia_id": m["id"], "materia": m["nombre"], "curso": m["curso"], "anio": m["anio"], "division": m["division"], "profesor": m["profesor"], "estado": estado, "adeudados": adeudados,
                       "sin_nota": sin_nota, "notas": n, "modo": m["modo"] or inst["modo"], "modo_ayuda": reglas.MODOS[m["modo"] or inst["modo"]][1],
                       "proxima": dict(prox) if prox else None,
                       "materiales": c.execute("SELECT COUNT(*) FROM materiales x JOIN temas t ON t.id=x.tema_id WHERE t.materia_id=?", (m["id"],)).fetchone()[0]})
    return salida


# --- Notificaciones ------------------------------------------------------------------------------
@app.get("/api/avisos")
def mis_avisos(todos: bool = False, u=Depends(actual), c=Depends(bd)):
    return [dict(r) for r in c.execute("SELECT id, texto, fecha, leido FROM avisos WHERE usuario_id=? AND (?=1 OR leido=0) ORDER BY id DESC LIMIT 100",
                                      (u["id"], int(todos)))]


@app.put("/api/avisos/leidos")
def avisos_leidos(u=Depends(actual), c=Depends(bd)):
    c.execute("UPDATE avisos SET leido=1 WHERE usuario_id=?", (u["id"],))
    return {"ok": True}


@app.put("/api/avisos/{aid}/leido")
def aviso_leido(aid: int, u=Depends(actual), c=Depends(bd)):
    c.execute("UPDATE avisos SET leido=1 WHERE id=? AND usuario_id=?", (aid, u["id"]))
    return {"ok": True}


# --- Unión de módulos ----------------------------------------------------------------------------
for modulo in (cursos, materias, notas, planillas, gestion, estudio, contenidos, registro, configuracion):
    modulo.registrar(app, bd, rol, propio, log)
propietario.registrar(app, bd, rol, propio, log, alta)
instalacion.registrar(app, bd, alta)


if __name__ == "__main__":  # crea la cuenta Owner o le cambia la contraseña desde la consola
    c = conectar()
    u = c.execute("SELECT * FROM usuarios WHERE rol='owner'").fetchone()
    if u:
        print("La cuenta Owner es:", u["email"])
        if "--si-falta" in sys.argv or input("¿Cambiar su contraseña? (s/N) ").lower() != "s":
            sys.exit(0)
    email = u["email"] if u else input("Creá la cuenta Owner. Tu correo: ").strip().lower()
    clave = getpass.getpass("Contraseña (12 caracteres o más; no se ve al escribir): ")
    while len(clave) < 12 or clave != getpass.getpass("Repetila: "):
        clave = getpass.getpass("Tienen que coincidir y tener 12 o más. Contraseña: ")
    if u:
        c.execute("UPDATE usuarios SET clave=?, fallos=0, bloqueado=0 WHERE id=?", (hashear(clave), u["id"]))
    else:
        alta(c, None, "owner", "Owner", email, clave)
    print("Listo. Iniciá sesión con", email)
