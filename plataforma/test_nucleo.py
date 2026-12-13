"""Pruebas del núcleo: textos, reglas académicas, ingreso, sesiones, instalación y panel del Owner."""
import time
import pytest
from fastapi.testclient import TestClient
from app import app
from conftest import CLAVE, cliente
from db import conectar
from reglas import evaluar, etiqueta, regimen_de
from textos import firma_nombre, nombre_curso, partes_curso, separar_cursos


# ---------- Textos ----------
@pytest.mark.parametrize("texto,esperado", [
    ("1°1", (1, "1")), ("1º 1ª", (1, "1")), ("1.º 1.ª", (1, "1")), ("1 1", (1, "1")), ("1ro 1ra", (1, "1")), ("Curso: 1°1", (1, "1")),
    ("1°A", (1, "A")), ("4to 9na", (4, "9")), ("1/1", (1, "1")), ("Año 3 División 2", (3, "2")), ("6°9", (6, "9")), ("2° b", (2, "B")),
    ("11", None), ("1°", None), ("13 1", None), ("1 AB", None), ("", None), (None, None)])
def test_partes_curso(texto, esperado):
    assert partes_curso(texto) == esperado


def test_nombres_y_cursos():
    assert nombre_curso(1, "1") == "1.º 1.ª" and nombre_curso(4, "A") == "4.º A"
    assert separar_cursos("1°1, 1°2 y 2°1") == ["1°1", "1°2", "2°1"]
    assert firma_nombre("Paz, Ana") == firma_nombre("Ana Paz") == firma_nombre("ANA  PAZ")


# ---------- Reglas académicas ----------
def test_reglas_modos_y_recuperacion():
    ev = lambda n, modo="todos", periodos=("1C", "2C"), **k: evaluar(n, list(periodos), 6, modo, **k)[0]
    assert ev({"1C": 8}) == "sin_datos"                      # falta una nota: no se supone desaprobado
    assert ev({"1C": 4, "2C": 8}) == "pendiente"
    assert ev({"1C": 4, "2C": 8}, "ultimo") == "aprobada"
    assert ev({"1C": 4, "2C": 4, "DIC": 3}) == "pendiente"
    assert ev({"1C": 4, "2C": 4, "DIC": 3, "FEB": 2}) == "previa"
    assert ev({"1C": 4, "2C": 4, "DIC": 7}) == "aprobada"
    assert ev({"1C": 4, "2C": 4, "FEB": 3}, instancias=("FEB",)) == "previa"            # solo febrero/marzo
    assert ev({"1C": 4, "2C": 4, "DIC": 5}, minima_rec=4) == "aprobada"                 # en intensificación alcanza con 4
    assert ev({"1C": 4, "2C": 7}, "promedio") == "pendiente" and ev({"1C": 5, "2C": 8}, "promedio") == "aprobada"
    assert ev({"1C": 5}, "promedio") == "sin_datos"
    assert ev({"1C": 4, "2C": 8, "R1C": 6}, "periodo") == "aprobada" and ev({"1C": 4, "2C": 8, "R1C": 5}, "periodo") == "pendiente"
    assert evaluar({"1C": 4, "2C": 4}, ["1C", "2C"], 6, "todos")[1] == ["1C", "2C"]


def test_etiquetas_y_regimen():
    assert etiqueta("1C") == "1.er cuatrimestre" and etiqueta("2B") == "2.º bimestre" and etiqueta("DIC") == "Diciembre"
    assert etiqueta("R1C") == "Recuperación del 1.er cuatrimestre" and etiqueta("FEB") == "Febrero/marzo"
    assert regimen_de("1C,2C") == "cuatrimestral" and regimen_de("1B,2B,3B,4B") == "bimestral" and regimen_de("1T,2T,3T") == "trimestral"


# ---------- Ingreso y sesiones ----------
def test_login_logout_y_sesiones(owner, escuela):
    anon = TestClient(app)
    assert anon.get("/api/yo").status_code == 401
    assert anon.post("/api/login", json={"email": escuela.mail, "clave": "incorrecta-123"}).status_code == 401
    assert anon.post("/api/login", json={"email": "nadie@x.test", "clave": CLAVE}).status_code == 401
    a, b = cliente(escuela.mail), cliente(escuela.mail)
    yo = a.get("/api/yo").json()
    assert yo["rol"] == "admin" and yo["inst"]["nombre"].startswith("Escuela de prueba") and yo["inst"]["periodos"] == ["1C", "2C"]
    assert yo["inst"]["etiquetas"]["1C"] == "1.er cuatrimestre" and yo["inst"]["modo_titulo"]
    assert a.get("/api/sesion").json()["yo"]["rol"] == "admin"
    assert anon.get("/api/sesion").status_code == 200 and anon.get("/api/sesion").json() == {"yo": None}   # sin sesión no es un error
    a.post("/api/logout")
    assert a.get("/api/yo").status_code == 401 and a.get("/api/sesion").json() == {"yo": None}
    assert b.get("/api/yo").status_code == 200          # cerrar sesión solo cierra la de este navegador
    b.post("/api/logout-todos")
    assert b.get("/api/yo").status_code == 401


def test_bloqueo_por_intentos(escuela):
    for _ in range(5):
        assert TestClient(app).post("/api/login", json={"email": escuela.mail, "clave": "mala-clave-123"}).status_code == 401
    assert TestClient(app).post("/api/login", json={"email": escuela.mail, "clave": CLAVE}).status_code == 401  # bloqueada 15 minutos
    escuela.db.execute("UPDATE usuarios SET bloqueado=0, fallos=0 WHERE email=?", (escuela.mail,))
    assert TestClient(app).post("/api/login", json={"email": escuela.mail, "clave": CLAVE}).status_code == 200


def test_cambiar_contrasena(escuela):
    a, otra = cliente(escuela.mail), cliente(escuela.mail)
    assert a.put("/api/clave", json={"actual": "mala-clave-123", "nueva": "nueva-clave-segura"}).status_code == 400
    assert a.put("/api/clave", json={"actual": CLAVE, "nueva": "corta"}).status_code == 422
    assert a.put("/api/clave", json={"actual": CLAVE, "nueva": "nueva-clave-segura"}).status_code == 200
    assert a.get("/api/yo").status_code == 200 and otra.get("/api/yo").status_code == 401
    assert TestClient(app).post("/api/login", json={"email": escuela.mail, "clave": CLAVE}).status_code == 401
    assert TestClient(app).post("/api/login", json={"email": escuela.mail, "clave": "nueva-clave-segura"}).status_code == 200


def test_mensajes_de_validacion_en_espanol(escuela):
    r = TestClient(app).post("/api/login", json={"email": "x@x.test"})
    assert r.status_code == 422 and "Falta completar «Contraseña»" in r.json()["detail"]
    r = cliente(escuela.mail).put("/api/clave", json={"actual": CLAVE, "nueva": "corta"})
    assert "«Contraseña nueva» es demasiado corto (mínimo 10 caracteres)" in r.json()["detail"]


def test_error_inesperado_se_registra_sin_datos_personales(escuela, monkeypatch):
    import estudio
    monkeypatch.setattr(estudio, "resumen", lambda *a, **k: 1 / 0)
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/api/login", json={"email": escuela.mail, "clave": CLAVE})
    r = c.get("/api/estadisticas")
    assert r.status_code == 500 and "error inesperado" in r.json()["detail"] and "division" not in r.text.lower()
    fila = conectar().execute("SELECT ruta, tipo FROM errores ORDER BY id DESC LIMIT 1").fetchone()
    assert (fila["ruta"], fila["tipo"]) == ("/api/estadisticas", "ZeroDivisionError")


# ---------- Instalación (primera configuración del Owner) ----------
def test_instalacion_web(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "nueva.db"))
    monkeypatch.setenv("CLAVE_INSTALACION", "secreto-de-instalacion")
    web = TestClient(app)
    estado = web.get("/api/estado").json()
    assert estado["instalar"] and estado["version"] and estado["fecha"]
    datos = {"clave_instalacion": "incorrecta-123", "email": "yo@x.test", "clave": CLAVE + "-larga"}
    assert web.post("/api/instalar", json=datos).status_code == 400
    assert web.post("/api/instalar", json=datos | {"clave_instalacion": "secreto-de-instalacion", "clave": "corta"}).status_code == 422
    assert web.post("/api/instalar", json=datos | {"clave_instalacion": "secreto-de-instalacion"}).status_code == 200
    assert web.post("/api/instalar", json=datos | {"clave_instalacion": "secreto-de-instalacion"}).status_code == 409
    assert not web.get("/api/estado").json()["instalar"]
    assert web.get("/docs").status_code == 404


def test_cabeceras_de_seguridad(escuela):
    r = cliente(escuela.mail).get("/api/yo")
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"
    assert "script-src 'self'" in r.headers["content-security-policy"] and "unsafe-inline'" not in r.headers["content-security-policy"].split("style-src")[0]
    assert "HttpOnly" in TestClient(app).post("/api/login", json={"email": escuela.mail, "clave": CLAVE}).headers["set-cookie"]


# ---------- Owner: instituciones ----------
def test_owner_crea_y_ve_el_detalle_de_cada_escuela(owner, nueva_escuela):
    e = nueva_escuela(divisiones=[3, 2, 1], localidad="Una ciudad", provincia="Una provincia", dominio="@Escuela.edu.ar", regimen="bimestral")
    lista = {i["id"]: i for i in owner.get("/api/instituciones").json()}
    assert lista[e.id]["cursos"] == 6 and lista[e.id]["directores"] == 1 and lista[e.id]["alumnos"] == 0
    d = owner.get(f"/api/instituciones/{e.id}").json()
    assert d["ajustes"]["dominio"] == "escuela.edu.ar" and d["ajustes"]["periodos"] == "1B,2B,3B,4B" and d["ajustes"]["regimen"] == "bimestral"
    assert [(g["anio"], len(g["cursos"])) for g in d["cursos_por_anio"]] == [(1, 3), (2, 2), (3, 1)]
    assert d["directores"][0]["email"] == e.mail and d["personas"] == {"admin": 1}
    assert d["estadisticas"]["alumnos"] == 0 and d["actividad"]
    panel = owner.get("/api/panel").json()
    assert panel["servicios"]["classroom"] is False and panel["servicios"]["version"] and panel["instituciones"] >= 1
    assert e.director.get("/api/instituciones").status_code == 403 and e.director.get("/api/panel").status_code == 403


def test_owner_suspende_y_reactiva(owner, escuela):
    d = escuela.director
    assert owner.put(f"/api/instituciones/{escuela.id}", json={"activa": False}).status_code == 200
    assert d.get("/api/yo").status_code == 401                                       # la sesión se cierra al suspender
    r = TestClient(app).post("/api/login", json={"email": escuela.mail, "clave": CLAVE})
    assert r.status_code == 403 and "suspendida" in r.json()["detail"]
    assert owner.put(f"/api/instituciones/{escuela.id}", json={"activa": True}).status_code == 200
    assert cliente(escuela.mail).get("/api/yo").status_code == 200


def test_owner_gestiona_usuarios_y_directores(owner, escuela):
    nuevo = {"nombre": "Segundo Director", "email": f"seg{escuela.k}@x.test", "clave": CLAVE}
    uid = owner.post(f"/api/instituciones/{escuela.id}/director", json=nuevo).json()["id"]
    assert cliente(nuevo["email"]).get("/api/yo").json()["rol"] == "admin"
    lista = owner.get(f"/api/owner/usuarios?inst_id={escuela.id}").json()
    assert lista["total"] == 2 and {f["rol"] for f in lista["filas"]} == {"admin"}
    assert owner.put(f"/api/owner/usuarios/{uid}", json={"activo": False}).status_code == 200
    assert TestClient(app).post("/api/login", json={"email": nuevo["email"], "clave": CLAVE}).status_code == 403
    assert owner.put(f"/api/owner/usuarios/{uid}/clave", json={"clave": "provisoria-segura"}).status_code == 200
    assert TestClient(app).post("/api/login", json={"email": nuevo["email"], "clave": "provisoria-segura"}).status_code == 403  # sigue desactivado
    assert escuela.director.put(f"/api/owner/usuarios/{uid}", json={"activo": True}).status_code == 403


def test_owner_validaciones_al_crear(owner, nueva_escuela):
    base = {"nombre": "Otra", "admin_nombre": "X Y", "admin_email": "otro@x.test", "admin_clave": CLAVE}
    assert owner.post("/api/instituciones", json=base | {"regimen": "semanal"}).status_code == 422
    assert owner.post("/api/instituciones", json=base | {"modo": "inventado"}).status_code == 422
    assert owner.post("/api/instituciones", json=base | {"dominio": "sin punto"}).status_code == 422
    assert owner.post("/api/instituciones", json=base | {"divisiones": [1, 1, 1], "anios": 2}).status_code == 422
    e = nueva_escuela()
    assert owner.post("/api/instituciones", json=base | {"admin_email": e.mail}).status_code == 409   # correo repetido


def test_configuracion_del_director(owner, nueva_escuela):
    e = nueva_escuela()
    d = e.director
    cfg = d.get("/api/configuracion").json()
    assert cfg["regimen"] == "cuatrimestral" and not cfg["tiene_notas"] and len(cfg["opciones"]["regimenes"]) == 3 and len(cfg["opciones"]["modos"]) == 4
    r = d.put("/api/configuracion", json={"minima": 7, "minima_rec": 4, "modo": "periodo", "instancias": "FEB", "regimen": "trimestral",
                                          "dominio": "colegio.edu.ar", "exigir_dominio": True, "color": "#123456"}).json()
    assert len(r["cambios"]) == 8
    cfg = d.get("/api/configuracion").json()
    assert (cfg["minima"], cfg["minima_rec"], cfg["modo"], cfg["instancias"], cfg["periodos"]) == (7, 4, "periodo", "FEB", "1T,2T,3T")
    yo = d.get("/api/yo").json()["inst"]
    assert yo["recupera_por_periodo"] and yo["etiquetas"]["R1T"] == "Recuperación del 1.er trimestre" and yo["color"] == "#123456"
    assert d.put("/api/configuracion", json={"color": "#ffff00"}).status_code == 422          # el texto blanco no se leería
    assert d.put("/api/configuracion", json={"color": "azul"}).status_code == 422
    assert d.put("/api/configuracion", json={"modo": "inventado"}).status_code == 422
    assert d.put("/api/configuracion", json={"activa": False}).status_code == 403             # solo el Owner suspende
    assert d.put("/api/configuracion", json={"nombre": "Otro nombre"}).status_code == 403
    assert d.put("/api/configuracion", json={"dominio": "mal dominio"}).status_code == 422
    assert d.put("/api/configuracion", json={"anios": 1}).status_code == 422                  # hay cursos de 2.º año
    assert d.put("/api/configuracion", json={"minima_rec": 0}).status_code == 200
    assert d.get("/api/configuracion").json()["minima_rec"] is None
    assert d.get("/api/auditoria?accion=configuracion").json()["filas"][0]["titulo"] == "Cambió la configuración"


def test_no_se_cambia_el_regimen_con_notas(nueva_escuela):
    e = nueva_escuela()
    mats = e.asignar_materias()
    al, _ = e.persona("alumno", "Ana Paz", "1.º 1.ª")
    e.db.execute("INSERT INTO notas(alumno_id,materia_id,periodo,nota) VALUES(?,?,'1C',7)", (al, mats[("1.º 1.ª", "Historia")]))
    r = e.director.put("/api/configuracion", json={"regimen": "bimestral"})
    assert r.status_code == 409 and "notas cargadas" in r.json()["detail"]
    assert e.director.put("/api/configuracion", json={"regimen": "cuatrimestral"}).json()["cambios"] == []   # sin cambios reales


def test_logo_con_validaciones(nueva_escuela):
    import base64
    d = nueva_escuela().director
    png = b"\x89PNG\r\n\x1a\n" + b"\0" * 50
    ok = lambda b, t="image/png": d.put("/api/configuracion/logo", json={"tipo": t, "datos": base64.b64encode(b).decode()})
    assert ok(png).status_code == 200
    r = d.get("/api/logo")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content == png
    assert ok(b"<svg onload=alert(1)></svg>").status_code == 422                 # no es una imagen
    assert ok(png, "image/jpeg").status_code == 422                               # el tipo declarado no coincide
    assert ok(png + b"\0" * 500_000).status_code == 422                           # demasiado pesado
    assert d.delete("/api/configuracion/logo").status_code == 200 and d.get("/api/logo").status_code == 404
