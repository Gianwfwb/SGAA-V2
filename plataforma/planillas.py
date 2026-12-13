"""Planillas de NOTAS: una por curso y período, con todas las materias del curso.

No es la lista de personas (eso se importa en «Alumnos», «Profesores»…): acá van las calificaciones.
"""
import csv, io
from datetime import date
from typing import Literal
import httpx
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
import importacion, lectura, reglas
from avisos import hoy
from notas import avisar_cambios, foto, guardar_nota
from textos import detectar_curso, firma_nombre, norm, solo_digitos

COLUMNAS_DNI = set(importacion.SINONIMOS["dni"])
COLUMNAS_NOMBRE = {"alumno", "alumna", "estudiante", "apellido y nombre", "apellidos y nombres", "apellido y nombres", "nombre y apellido",
                   "nombres y apellidos", "nombre completo", "nombre", "nombres", "apellido", "apellidos"}
COLUMNAS_IGNORADAS = {"n", "no", "nro", "numero", "orden", "legajo", "curso", "division", "ano", "anio", "promedio", "observaciones", "obs"}


class Planilla(BaseModel):
    curso_id: int
    periodo: str
    csv: str = Field(max_length=300_000)
    confirmar: bool = False


class Archivo(BaseModel):
    curso_id: int
    periodo: str
    tipo: Literal["image/jpeg", "image/png", "image/webp", "application/pdf"]
    datos: str = Field(max_length=14_000_000)


class Excel(BaseModel):
    datos: str = Field(max_length=7_000_000)
    archivo: str = Field("planilla.xlsx", max_length=200)  # el nombre decide si se lee como Excel o como CSV


def periodos_validos(inst):
    cfg = reglas.config(inst)
    return cfg["periodos"] + list(cfg["instancias"]) + (["R" + p for p in cfg["periodos"]] if inst["modo"] == "periodo" else [])


def curso_de(c, inst, partes):
    """El curso de la institución que corresponde a (año, división), o None."""
    if not partes:
        return None
    k = c.execute("SELECT id, nombre FROM cursos WHERE inst_id=? AND anio=? AND division=?", (inst, *partes)).fetchone()
    return {"id": k["id"], "nombre": k["nombre"]} if k else None


def curso_por_alumnos(c, inst, encabezados, filas):
    """Si la planilla no dice de qué curso es, se deduce de sus alumnos: el curso que reúne a casi todos los DNI que figuran en ella.

    Hace falta una columna de DNI, al menos 2 alumnos reconocidos y que sean el 80 % o más de los DNI de la planilla; si no, no se inventa nada.
    """
    col = next((i for i, t in enumerate(encabezados) if norm(t) in COLUMNAS_DNI), None)
    if col is None:
        return None
    dnis = {solo_digitos(f[col]) for f in filas if col < len(f)} - {""}
    if len(dnis) < 2:
        return None
    por_curso = {}
    for r in c.execute("SELECT dni, curso_id FROM usuarios WHERE inst_id=? AND rol='alumno' AND activo=1 AND curso_id IS NOT NULL", (inst,)):
        if solo_digitos(r["dni"]) in dnis:
            por_curso[r["curso_id"]] = por_curso.get(r["curso_id"], 0) + 1
    if not por_curso:
        return None
    curso_id, cantidad = max(por_curso.items(), key=lambda x: x[1])
    if cantidad < 2 or cantidad < 0.8 * len(dnis):
        return None
    k = c.execute("SELECT id, nombre FROM cursos WHERE id=?", (curso_id,)).fetchone()
    return {"id": k["id"], "nombre": k["nombre"]}


def leer_csv(texto):
    texto = texto.lstrip("﻿").strip()
    primera = texto.split("\n")[0] if texto else ""
    return list(csv.reader(io.StringIO(texto), delimiter=";" if ";" in primera else "\t" if "\t" in primera else ","))


def analizar(c, inst, curso_id, periodo, texto):
    """Lee una planilla y la cruza con los alumnos y materias del curso. No guarda nada."""
    mats = {norm(r["nombre"]): r for r in c.execute("SELECT * FROM materias WHERE curso_id=?", (curso_id,))}
    alumnos = c.execute("SELECT id,nombre,dni FROM usuarios WHERE curso_id=? AND rol='alumno' AND activo=1", (curso_id,)).fetchall()
    por_dni = {solo_digitos(a["dni"]): a for a in alumnos}
    por_nombre = {}
    for a in alumnos:
        por_nombre.setdefault(firma_nombre(a["nombre"]), []).append(a)
    filas = leer_csv(texto)
    r = {"errores": [], "faltantes": [], "avisos": [], "leidas": 0, "alumnos": len(alumnos), "notas": []}
    if not filas or len(filas) < 2:
        r["errores"].append("La planilla está vacía")
        return r
    if not mats:
        r["errores"].append("Este curso todavía no tiene materias. Cargalas en «Materias»")
        return r
    cab, tipos, vistas = [x.strip() for x in filas[0]], [], set()
    for h in cab:
        n = norm(h)
        if n in COLUMNAS_DNI:
            tipos.append("dni")
        elif n in COLUMNAS_NOMBRE:
            tipos.append("nombre")
        elif n in COLUMNAS_IGNORADAS:
            tipos.append("ignorar")
        elif n in mats and n not in vistas:
            vistas.add(n)
            tipos.append(mats[n])
        else:
            tipos.append(None)
            r["errores"].append(f"Columna repetida: {h}" if n in vistas else f"No reconozco la columna «{h}». Las materias de este curso son: {', '.join(m['nombre'] for m in mats.values())}")
    if "dni" not in tipos and "nombre" not in tipos:
        r["errores"].append("La planilla necesita una columna DNI o una columna con el nombre del alumno")
    sin_columna = [m["nombre"] for k, m in mats.items() if k not in vistas]
    if sin_columna and periodo not in reglas.INSTANCIAS and periodo != "PREVIA":
        r["avisos"].append("La planilla no tiene columna para: " + ", ".join(sin_columna))
    identificados = set()
    for n, f in enumerate(filas[1:], 2):
        if not any(x.strip() for x in f):
            continue
        celdas = {i: (f[i].strip() if i < len(f) else "") for i in range(len(cab))}
        dni_txt = next((v for i, v in celdas.items() if tipos[i] == "dni"), "")
        nombre_txt = " ".join(v for i, v in celdas.items() if tipos[i] == "nombre" and v)
        if "?" in dni_txt or "?" in nombre_txt:
            r["errores"].append(f"Fila {n}: hay un dato dudoso (?). Revisá la identidad del alumno y borrá el signo")
            continue
        dni = solo_digitos(dni_txt)
        a = por_dni.get(dni) if dni else None
        if dni and not a:
            r["errores"].append(f"Fila {n}: el DNI {dni} no figura entre los alumnos de este curso")
            continue
        if a and nombre_txt and firma_nombre(nombre_txt) != firma_nombre(a["nombre"]):
            r["errores"].append(f"Fila {n}: el DNI {dni} es de {a['nombre']}, pero la fila dice «{nombre_txt}»")
            continue
        if not a:
            candidatos = por_nombre.get(firma_nombre(nombre_txt), []) if nombre_txt else []
            if len(candidatos) != 1:
                r["errores"].append(f"Fila {n}: no pude identificar a «{nombre_txt or 'sin nombre'}»" + (" (hay más de un alumno con ese nombre: usá el DNI)" if len(candidatos) > 1 else ""))
                continue
            a = candidatos[0]
        if a["id"] in identificados:
            r["errores"].append(f"Fila {n}: {a['nombre']} aparece dos veces")
            continue
        identificados.add(a["id"])
        for i, t in enumerate(tipos):
            if t is None or isinstance(t, str):
                continue
            v = celdas[i].replace(",", ".")
            if v in ("", "-"):
                r["faltantes"].append(f"{a['nombre']}: {t['nombre']}")
                continue
            try:
                x = float(v)
            except ValueError:
                x = -1
            if 1 <= x <= 10:
                r["notas"].append((a["id"], t["id"], periodo, x, a["nombre"], t["nombre"]))
            else:
                r["errores"].append(f"Fila {n}: nota ilegible o fuera de la escala 1 a 10 en {t['nombre']}")
        for k, m in mats.items():
            if k not in vistas:
                r["faltantes"].append(f"{a['nombre']}: {m['nombre']}")
    if periodo in reglas.INSTANCIAS or periodo == "PREVIA":
        r["faltantes"] = []  # en diciembre y febrero solo rinde quien adeuda
    else:
        r["faltantes"] += [f"{a['nombre']}: no está en la planilla" for a in alumnos if a["id"] not in identificados]
    r["leidas"] = len(r["notas"])
    return r


def registrar(app, bd, rol, propio, log):
    @app.post("/api/planillas")
    def planilla(d: Planilla, u=Depends(rol("preceptor")), c=Depends(bd)):
        curso = propio(c, "cursos", d.curso_id, u)["id"]
        inst = c.execute("SELECT * FROM instituciones WHERE id=?", (u["inst_id"],)).fetchone()
        if d.periodo not in periodos_validos(inst):
            raise HTTPException(422, "Período no configurado")
        r = analizar(c, inst, curso, d.periodo, d.csv)
        notas = r.pop("notas")
        res = {k: r[k] for k in ("errores", "faltantes", "avisos", "leidas", "alumnos")} | {"guardada": False, "cambios": []}
        for a, m, p, x, alumno, materia in notas:
            ant = c.execute("SELECT nota, fuente FROM notas WHERE alumno_id=? AND materia_id=? AND periodo=?", (a, m, p)).fetchone()
            if ant and ant["nota"] != x:
                res["cambios"].append({"alumno": alumno, "materia": materia, "antes": ant["nota"], "ahora": x, "fuente": ant["fuente"]})
        if r["errores"] or not notas or not d.confirmar:
            return res
        materias = [m for _, m, *_ in notas]
        previo = foto(c, set(materias))
        c.execute("BEGIN")
        profesores_avisados = set()
        for a, m, p, x, alumno, materia in notas:
            ant = c.execute("SELECT nota, fuente FROM notas WHERE alumno_id=? AND materia_id=? AND periodo=?", (a, m, p)).fetchone()
            if not ant or ant["nota"] != x:
                guardar_nota(c, a, m, p, x, "planilla", u["id"])
                log(c, u["inst_id"], u["id"], "nota", f"alumno={a} materia={m} {p}: {ant['nota'] if ant else '-'} → {x:g}")
                if ant and ant["fuente"] == "profesor":
                    profesores_avisados.add(m)
        for m in profesores_avisados:
            prof = c.execute("SELECT profesor_id, nombre FROM materias WHERE id=?", (m,)).fetchone()
            if prof["profesor_id"]:
                c.execute("INSERT INTO avisos(usuario_id,texto,fecha) VALUES(?,?,date('now','-3 hours'))",
                          (prof["profesor_id"], f"La planilla del curso cambió notas de {prof['nombre']} que habías cargado vos. Revisalas en «Revisión de notas»"))
        avisar_cambios(c, u["inst_id"], previo, foto(c, set(materias)))
        total = c.execute("SELECT COUNT(*) FROM materias WHERE curso_id=?", (curso,)).fetchone()[0]
        alumnos = c.execute("SELECT COUNT(*) FROM usuarios WHERE curso_id=? AND rol='alumno' AND activo=1", (curso,)).fetchone()[0]
        hay = c.execute("""SELECT COUNT(*) FROM notas n JOIN materias m ON m.id=n.materia_id JOIN usuarios a ON a.id=n.alumno_id
            WHERE m.curso_id=? AND a.curso_id=? AND a.activo=1 AND n.periodo=?""", (curso, curso, d.periodo)).fetchone()[0]
        completa = d.periodo in reglas.INSTANCIAS or d.periodo == "PREVIA" or d.periodo.startswith("R") or hay >= total * alumnos
        c.execute("INSERT OR REPLACE INTO planillas(curso_id,periodo,preceptor_id,completa) VALUES(?,?,?,?)", (curso, d.periodo, u["id"], completa))
        log(c, u["inst_id"], u["id"], "planilla", f"curso={curso} {d.periodo} completa={completa}")
        if completa:
            c.execute("UPDATE avisos SET leido=1 WHERE curso_id=? AND periodo=?", (curso, d.periodo))
        c.execute("COMMIT")
        return res | {"guardada": True, "completa": bool(completa)}

    @app.get("/api/planillas/modelo/{cid}")
    def modelo(cid: int, u=Depends(rol("preceptor")), c=Depends(bd)):
        """Planilla vacía del curso: una fila por alumno y una columna por materia."""
        propio(c, "cursos", cid, u)
        mats = [r[0] for r in c.execute("SELECT nombre FROM materias WHERE curso_id=? ORDER BY nombre", (cid,))]
        alumnos = c.execute("SELECT dni,nombre FROM usuarios WHERE curso_id=? AND rol='alumno' AND activo=1 ORDER BY nombre", (cid,)).fetchall()
        salida = io.StringIO()
        w = csv.writer(salida, delimiter=";")
        w.writerow(["DNI", "Alumno", *mats])
        for a in alumnos:
            w.writerow([a["dni"], a["nombre"], *[""] * len(mats)])
        return {"csv": salida.getvalue()}

    @app.get("/api/planillas/panel")
    def panel(periodo: str, u=Depends(rol("preceptor", "admin")), c=Depends(bd)):
        """Estado de la planilla de cada curso en un período: cargada, incompleta, vencida o pendiente."""
        inst = c.execute("SELECT * FROM instituciones WHERE id=?", (u["inst_id"],)).fetchone()
        if periodo not in periodos_validos(inst):
            raise HTTPException(422, "Período no configurado")
        plazo = c.execute("SELECT * FROM plazos WHERE inst_id=? AND periodo=?", (u["inst_id"], periodo)).fetchone()
        salida = []
        for k in c.execute("SELECT id,nombre,anio FROM cursos WHERE inst_id=? ORDER BY anio IS NULL, anio, division, nombre", (u["inst_id"],)).fetchall():
            p = c.execute("SELECT * FROM planillas WHERE curso_id=? AND periodo=?", (k["id"], periodo)).fetchone()
            demora = max(0, (hoy() - date.fromisoformat(plazo["limite"])).days - plazo["gracia"]) if plazo else None
            estado = "cargada" if p and p["completa"] else "incompleta" if p else "vencida" if demora else "pendiente"
            if estado in ("cargada",):
                demora = None
            resp = [r[0] for r in c.execute("SELECT u.nombre FROM fijados f JOIN usuarios u ON u.id=f.usuario_id WHERE f.curso_id=? AND u.activo=1", (k["id"],))]
            ultimo = c.execute("SELECT MAX(fecha) FROM avisos WHERE curso_id=? AND periodo=?", (k["id"], periodo)).fetchone()[0]
            salida.append({"curso_id": k["id"], "curso": k["nombre"], "anio": k["anio"], "estado": estado, "limite": plazo["limite"] if plazo else None,
                           "dias_demora": demora or None, "responsables": resp or ["Todos los preceptores"], "ultimo_aviso": ultimo,
                           "cargada_el": p["fecha"] if p else None})
        return salida

    @app.get("/api/planillas/faltantes/{periodo}")
    def faltantes(periodo: str, u=Depends(rol("preceptor", "admin")), c=Depends(bd)):
        return [{"nombre": x["curso"], "estado": "Incompleta" if x["estado"] == "incompleta" else "Pendiente"}
                for x in panel(periodo, u, c) if x["estado"] != "cargada"]

    @app.post("/api/planillas/excel")
    def excel(d: Excel, u=Depends(rol("preceptor")), c=Depends(bd)):
        """Lee un Excel o CSV de notas: salta los títulos de arriba y, si en ellos figura el curso, lo informa."""
        try:
            filas = importacion.leer_filas(d.archivo, d.datos)
            inicio = importacion.fila_de_encabezados(filas)
        except Exception:
            raise HTTPException(422, "No se pudo leer el archivo. Usá un Excel (.xlsx) o un CSV de hasta 3000 filas, con los títulos de las columnas en una fila")
        detectado = next((p for p in (detectar_curso(x) for f in filas[:inicio] for x in f) if p), None)
        curso, por = curso_de(c, u["inst_id"], detectado), "titulo"
        if detectado is None:  # el archivo no nombra ningún curso: se prueba con los alumnos que figuran en él
            curso, por = curso_por_alumnos(c, u["inst_id"], filas[inicio], filas[inicio + 1:]), "alumnos"
        return {"csv": "\n".join(";".join(x.replace(";", " ") for x in f) for f in filas[inicio:]),
                "curso_detectado": curso, "curso_por": por if curso else None}

    @app.post("/api/planillas/leer")
    def leer(d: Archivo, u=Depends(rol("preceptor")), c=Depends(bd)):
        k = propio(c, "cursos", d.curso_id, u)
        curso = k["id"]
        materias = [r["nombre"] for r in c.execute("SELECT nombre FROM materias WHERE curso_id=?", (curso,))]
        alumnos = c.execute("SELECT nombre,dni FROM usuarios WHERE curso_id=? AND rol='alumno'", (curso,)).fetchall()
        try:
            r = lectura.leer(d.datos, d.tipo, d.periodo, materias, alumnos, k["nombre"])
        except lectura.SinConfigurar:
            raise HTTPException(503, "La lectura con IA todavía no está activada: falta ANTHROPIC_API_KEY en el servidor. Podés cargar un Excel o CSV")
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(502, "No se pudo leer el archivo. Probá con una foto más nítida o cargá un Excel o CSV")
        log(c, u["inst_id"], u["id"], "lectura_ia", f"curso={curso} {d.periodo}")
        documento = r.pop("curso_documento", None)
        return r | {"curso_detectado": curso_de(c, u["inst_id"], detectar_curso(documento))}
