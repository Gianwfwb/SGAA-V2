"""Ajustes de cada institución. Los edita el director (y el Owner, que además puede suspenderla)."""
import base64, re
from typing import Literal
from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, Field
import reglas

COLOR_BASE = "#0b2559"
FIRMAS = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff", "image/webp": b"RIFF"}


class Ajustes(BaseModel):
    nombre: str | None = Field(None, min_length=2, max_length=120)
    localidad: str | None = Field(None, max_length=80)
    provincia: str | None = Field(None, max_length=60)
    modalidad: str | None = Field(None, max_length=60)
    contacto: str | None = Field(None, max_length=120)
    anios: int | None = Field(None, ge=1, le=8)
    regimen: str | None = None
    minima: float | None = Field(None, ge=1, le=10)
    minima_rec: float | None = Field(None, ge=0, le=10)  # 0 = usar la misma nota mínima
    modo: str | None = None
    instancias: str | None = None
    dominio: str | None = Field(None, max_length=100)
    exigir_dominio: bool | None = None
    color: str | None = Field(None, max_length=7)
    activa: bool | None = None


class Logo(BaseModel):
    tipo: Literal["image/png", "image/jpeg", "image/webp"]
    datos: str = Field(max_length=700_000)


def opciones():
    """Opciones que se ofrecen en los formularios: régimen de períodos, criterio de recuperación e instancias."""
    return {"regimenes": [{"clave": k, "titulo": v["titulo"], "ayuda": v["ayuda"], "periodos": v["periodos"]} for k, v in reglas.REGIMENES.items()],
            "modos": [{"clave": k, "titulo": t, "ayuda": a} for k, (t, a) in reglas.MODOS.items()],
            "instancias": [{"clave": k, "titulo": v} for k, v in reglas.CONJUNTOS_INSTANCIAS.items()]}


def luminancia(color):
    f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (f(int(color[i:i + 2], 16) / 255) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste_con_blanco(color):
    return 1.05 / (luminancia(color) + 0.05)


def describir(c, inst_id):
    i = c.execute("SELECT * FROM instituciones WHERE id=?", (inst_id,)).fetchone()
    cfg = reglas.config(i)
    return {"id": i["id"], "nombre": i["nombre"], "localidad": i["localidad"], "provincia": i["provincia"], "modalidad": i["modalidad"],
            "contacto": i["contacto"], "anios": i["anios"], "regimen": reglas.regimen_de(i["periodos"]), "periodos": i["periodos"],
            "periodos_etiquetas": [{"codigo": p, "etiqueta": reglas.etiqueta(p)} for p in cfg["periodos"]],
            "minima": i["minima"], "minima_rec": i["minima_rec"], "modo": i["modo"], "instancias": i["instancias"] or "DIC,FEB",
            "dominio": i["dominio"], "exigir_dominio": bool(i["exigir_dominio"]), "color": i["color"], "tiene_logo": bool(i["logo"]),
            "activa": bool(i["activa"]), "demo": bool(i["demo"]), "creada": i["creada"],
            "tiene_notas": bool(c.execute("SELECT 1 FROM notas n JOIN materias m ON m.id=n.materia_id WHERE m.inst_id=? LIMIT 1", (inst_id,)).fetchone()),
            "anio_maximo_en_uso": c.execute("SELECT COALESCE(MAX(anio),0) FROM cursos WHERE inst_id=?", (inst_id,)).fetchone()[0]}


def aplicar(c, inst_id, d, usuario, es_owner, log):
    """Valida y guarda los cambios. Devuelve la lista de cambios, escrita para leerse en el registro."""
    i = c.execute("SELECT * FROM instituciones WHERE id=?", (inst_id,)).fetchone()
    valores, cambios = {}, []

    def poner(campo, nuevo, titulo, mostrar=lambda x: str(x)):
        if nuevo != i[campo]:
            valores[campo] = nuevo
            antes = "—" if i[campo] is None else mostrar(i[campo])
            cambios.append(f"{titulo}: {antes} → {'—' if nuevo is None else mostrar(nuevo)}")

    texto = lambda v: " ".join((v or "").split()) or None
    if d.nombre is not None:
        poner("nombre", texto(d.nombre), "Nombre")
    for campo, titulo in (("localidad", "Localidad"), ("provincia", "Provincia"), ("modalidad", "Modalidad"), ("contacto", "Contacto")):
        if getattr(d, campo) is not None:
            poner(campo, texto(getattr(d, campo)), titulo)
    if d.anios is not None:
        mayor = c.execute("SELECT COALESCE(MAX(anio),0) FROM cursos WHERE inst_id=?", (inst_id,)).fetchone()[0]
        if d.anios < mayor:
            raise HTTPException(422, f"Hay cursos de {mayor}.º año. Borralos antes de reducir la cantidad de años")
        poner("anios", d.anios, "Cantidad de años")
    if d.regimen is not None:
        if d.regimen not in reglas.REGIMENES:
            raise HTTPException(422, "Régimen de períodos desconocido")
        nuevo = reglas.REGIMENES[d.regimen]["periodos"]
        if nuevo != i["periodos"]:
            if c.execute("SELECT 1 FROM notas n JOIN materias m ON m.id=n.materia_id WHERE m.inst_id=? LIMIT 1", (inst_id,)).fetchone():
                raise HTTPException(409, "Ya hay notas cargadas con el régimen actual. Cambiarlo las dejaría sin sentido; hacelo al empezar un ciclo nuevo")
            poner("periodos", nuevo, "Períodos", lambda x: ", ".join(reglas.etiqueta(p) for p in x.split(",")))
    if d.minima is not None:
        poner("minima", d.minima, "Nota mínima", lambda x: f"{x:g}")
    if d.minima_rec is not None:
        poner("minima_rec", d.minima_rec or None, "Nota mínima en recuperaciones", lambda x: f"{x:g}")
    if d.modo is not None:
        if d.modo not in reglas.MODOS:
            raise HTTPException(422, "Criterio de recuperación desconocido")
        poner("modo", d.modo, "Criterio de recuperación", lambda x: reglas.MODOS[x][0])
    if d.instancias is not None:
        if d.instancias not in reglas.CONJUNTOS_INSTANCIAS:
            raise HTTPException(422, "Instancias de recuperación desconocidas")
        if d.instancias != (i["instancias"] or "DIC,FEB") and "DIC" not in d.instancias and c.execute(
                "SELECT 1 FROM notas n JOIN materias m ON m.id=n.materia_id WHERE m.inst_id=? AND n.periodo='DIC' LIMIT 1", (inst_id,)).fetchone():
            raise HTTPException(409, "Ya hay notas de diciembre cargadas")
        poner("instancias", d.instancias, "Instancias de recuperación", lambda x: reglas.CONJUNTOS_INSTANCIAS[x])
    if d.dominio is not None:
        dominio = d.dominio.strip().lower().lstrip("@") or None
        if dominio and not re.fullmatch(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}", dominio):
            raise HTTPException(422, "Escribí el dominio así: escuela.edu.ar")
        poner("dominio", dominio, "Dominio de correo")
    if d.exigir_dominio is not None:
        nuevo = valores.get("dominio", i["dominio"])
        if d.exigir_dominio and not nuevo:
            raise HTTPException(422, "Para exigir el dominio primero escribí cuál es")
        poner("exigir_dominio", int(d.exigir_dominio), "Exigir dominio de correo", lambda x: "sí" if x else "no")
    if d.color is not None:
        color = d.color.strip().lower() or None
        if color:
            if not re.fullmatch(r"#[0-9a-f]{6}", color):
                raise HTTPException(422, "El color tiene que ser como #0b2559")
            if contraste_con_blanco(color) < 4.5:
                raise HTTPException(422, "Ese color es demasiado claro: el texto blanco no se leería bien. Elegí uno más oscuro")
        poner("color", color, "Color de la institución")
    if d.activa is not None:
        if not es_owner:
            raise HTTPException(403, "Solo el Owner puede suspender una institución")
        poner("activa", int(d.activa), "Institución activa", lambda x: "sí" if x else "suspendida")
    if valores:
        c.execute(f"UPDATE instituciones SET {', '.join(f'{k}=?' for k in valores)} WHERE id=?", (*valores.values(), inst_id))
        if "activa" in valores and not valores["activa"]:
            c.execute("DELETE FROM sesiones WHERE usuario_id IN (SELECT id FROM usuarios WHERE inst_id=?)", (inst_id,))
        log(c, inst_id, usuario, "configuracion", "; ".join(cambios))
    return cambios


def registrar(app, bd, rol, propio, log):
    admin = rol("admin")
    todos = rol("admin", "profesor", "preceptor", "alumno")

    @app.get("/api/configuracion")
    def ver(u=Depends(admin), c=Depends(bd)):
        return describir(c, u["inst_id"]) | {"opciones": opciones()}

    @app.put("/api/configuracion")
    def guardar(d: Ajustes, u=Depends(admin), c=Depends(bd)):
        if d.activa is not None or d.nombre is not None:
            raise HTTPException(403, "Solo el Owner puede cambiar el nombre o suspender la institución")
        c.execute("BEGIN")
        cambios = aplicar(c, u["inst_id"], d, u["id"], False, log)
        c.execute("COMMIT")
        return {"cambios": cambios, "mensaje": "Se guardaron los cambios." if cambios else "No había nada para cambiar."}

    @app.put("/api/configuracion/logo")
    def subir_logo(d: Logo, u=Depends(admin), c=Depends(bd)):
        try:
            datos = base64.b64decode(d.datos, validate=True)
        except ValueError:
            raise HTTPException(422, "No se pudo leer la imagen")
        if len(datos) > 400_000:
            raise HTTPException(422, "El logo pesa demasiado: el máximo es 400 KB")
        if not datos.startswith(FIRMAS[d.tipo]) or (d.tipo == "image/webp" and datos[8:12] != b"WEBP"):
            raise HTTPException(422, "El archivo no es una imagen del tipo indicado")
        c.execute("UPDATE instituciones SET logo=?, logo_tipo=? WHERE id=?", (datos, d.tipo, u["inst_id"]))
        log(c, u["inst_id"], u["id"], "configuracion", "Cambió el logo de la institución")
        return {"mensaje": "Logo guardado."}

    @app.delete("/api/configuracion/logo")
    def quitar_logo(u=Depends(admin), c=Depends(bd)):
        c.execute("UPDATE instituciones SET logo=NULL, logo_tipo=NULL WHERE id=?", (u["inst_id"],))
        log(c, u["inst_id"], u["id"], "configuracion", "Quitó el logo de la institución")
        return {"mensaje": "Logo quitado."}

    @app.get("/api/logo")
    def logo(u=Depends(todos), c=Depends(bd)):
        i = c.execute("SELECT logo, logo_tipo FROM instituciones WHERE id=?", (u["inst_id"],)).fetchone()
        if not i or not i["logo"]:
            raise HTTPException(404, "Sin logo")
        return Response(i["logo"], media_type=i["logo_tipo"], headers={"X-Content-Type-Options": "nosniff"})
