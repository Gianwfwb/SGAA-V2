"""Pruebas de lo que necesita la interfaz: alumnos por curso, filtros por rol, detección del curso, integraciones y archivos estáticos."""
import base64, io
from fastapi.testclient import TestClient
from openpyxl import Workbook
import textos
from app import app
from test_notas import COMPLETA, mundo, planilla


def en_excel(filas):
    libro, buf = Workbook(), io.BytesIO()
    for f in filas:
        libro.active.append(f)
    libro.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


def test_detectar_el_curso_dentro_de_un_texto():
    assert textos.detectar_curso("Planilla de 1°1 - 1.er cuatrimestre") == (1, "1")
    assert textos.detectar_curso("Curso: 2º B") == (2, "B")
    assert textos.detectar_curso("4.º 9.ª") == (4, "9")
    assert textos.detectar_curso("Listado del 12/12/2026") is None                      # una fecha no es un curso
    assert textos.detectar_curso("Sin datos") is None and textos.detectar_curso(None) is None


def test_alumnos_de_un_curso_segun_el_rol(nueva_escuela, owner):
    e = mundo(nueva_escuela)
    planilla(e, "1C", COMPLETA)
    planilla(e, "2C", COMPLETA)                                                         # Ana Paz queda pendiente en Matemática (4 y 4)
    k = e.cursos["1.º 1.ª"]
    r = e.director.get(f"/api/cursos/{k}/alumnos").json()
    assert [m["nombre"] for m in r["materias"]] == ["Historia", "Matemática"] and r["curso"]["nombre"] == "1.º 1.ª"
    assert [a["nombre"] for a in r["alumnos"]] == ["Ana Paz", "Eva Sol", "Luis Gil"] and r["alumnos"][0]["dni"] == "40000001"
    mate = str(e.mat("Matemática"))
    assert r["alumnos"][0]["estados"][mate] == "pendiente" and r["alumnos"][1]["estados"][mate] == "aprobada"
    # la preceptora ve el mismo listado; la profesora solo su materia y sin DNI
    assert e.preceptora.get(f"/api/cursos/{k}/alumnos").status_code == 200
    p = e.profesor.get(f"/api/cursos/{k}/alumnos").json()
    assert [m["nombre"] for m in p["materias"]] == ["Matemática"] and all(a["dni"] is None for a in p["alumnos"])
    assert set(p["alumnos"][0]["estados"]) == {mate}
    # una profesora que no dicta en ese curso, un alumno y otra escuela no pueden verlo
    assert e.profesor.get(f"/api/cursos/{e.cursos['1.º 2.ª']}/alumnos").status_code == 404
    assert e.alumno("Ana Paz").get(f"/api/cursos/{k}/alumnos").status_code == 403
    otra = nueva_escuela()
    assert otra.director.get(f"/api/cursos/{k}/alumnos").status_code == 404


def test_datos_con_los_que_la_interfaz_arma_enlaces_y_filtros(nueva_escuela):
    """Año y división de cada materia del alumno, curso de cada deuda, planillas ya recibidas por materia y opciones para el profesor."""
    e = mundo(nueva_escuela)
    planilla(e, "1C", COMPLETA)
    planilla(e, "2C", COMPLETA)                                                          # Ana Paz queda pendiente en Matemática (4 y 4)
    k, mid = e.cursos["1.º 1.ª"], e.mat("Matemática")
    mate = next(m for m in e.alumno("Ana Paz").get("/api/mis-materias").json() if m["materia"] == "Matemática")
    assert (mate["curso"], mate["anio"], str(mate["division"])) == ("1.º 1.ª", 1, "1")
    for quien in (e.preceptora, e.profesor):                                             # cada deuda trae el curso del alumno
        deudas = quien.get("/api/adeudadas").json()
        assert [(d["alumno"], d["curso_id"], d["estado"]) for d in deudas] == [("Ana Paz", k, "pendiente")], deudas
    assert e.profesor.get(f"/api/materias/{mid}/planillas").json() == {"1C": True, "2C": True}
    assert e.preceptora.get(f"/api/materias/{mid}/planillas").status_code == 200
    assert e.profesor.get(f"/api/materias/{e.mat('Historia')}/planillas").status_code in (403, 404)    # no es su materia
    assert e.alumno("Ana Paz").get(f"/api/materias/{mid}/planillas").status_code == 403
    assert nueva_escuela().director.get(f"/api/materias/{mid}/planillas").status_code == 404           # otra escuela
    assert e.profesor.get("/api/opciones").status_code == 200 and e.director.get("/api/opciones").status_code == 200
    assert e.alumno("Ana Paz").get("/api/opciones").status_code == 403


def test_filtrar_personas_por_curso_segun_el_rol_buscado(nueva_escuela):
    e = mundo(nueva_escuela)
    primero, segundo = e.cursos["1.º 1.ª"], e.cursos["1.º 2.ª"]
    r = e.director.get(f"/api/usuarios?r=profesor&curso_id={primero}").json()
    assert [f["nombre"] for f in r["filas"]] == ["Laura Gómez"] and r["filas"][0]["materias"] == "Matemática"
    assert e.director.get(f"/api/usuarios?r=profesor&curso_id={segundo}").json()["total"] == 0
    assert e.director.get("/api/usuarios?r=profesor&materia=Matemática").json()["total"] == 1
    assert e.director.get("/api/usuarios?r=profesor&materia=Historia").json()["total"] == 0
    e.preceptora.put(f"/api/cursos/{segundo}/fijar")
    assert [f["nombre"] for f in e.director.get(f"/api/usuarios?r=preceptor&curso_id={segundo}").json()["filas"]] == ["Carla Ríos"]
    assert e.director.get(f"/api/usuarios?r=preceptor&curso_id={primero}").json()["total"] == 0
    assert e.director.get(f"/api/usuarios?r=alumno&curso_id={primero}").json()["total"] == 3
    assert e.director.get("/api/usuarios?r=alumno&anio=1").json()["total"] == 3 and e.director.get("/api/usuarios?r=alumno&anio=2").json()["total"] == 0


def test_la_planilla_en_excel_o_csv_informa_el_curso_del_titulo(nueva_escuela):
    e = mundo(nueva_escuela)
    datos = en_excel([["Planilla de calificaciones"], ["Curso: 1°2"], [], ["DNI", "Alumno", "Matemática", "Historia"], [40000001, "Ana Paz", 7, 8]])
    r = e.preceptora.post("/api/planillas/excel", json={"datos": datos}).json()
    assert r["csv"] == "DNI;Alumno;Matemática;Historia\n40000001;Ana Paz;7;8"
    assert r["curso_detectado"] == {"id": e.cursos["1.º 2.ª"], "nombre": "1.º 2.ª"}
    # un CSV de Excel en español (punto y coma, tildes en Windows-1252) con un título arriba
    texto = "Notas de 1°1 - 1.er cuatrimestre\nDNI;Alumno;Matemática\n40000001;Ana Paz;7\n"
    r = e.preceptora.post("/api/planillas/excel", json={"datos": base64.b64encode(texto.encode("cp1252")).decode(), "archivo": "notas.csv"}).json()
    assert r["csv"] == "DNI;Alumno;Matemática\n40000001;Ana Paz;7" and r["curso_detectado"]["nombre"] == "1.º 1.ª"
    # sin título que lo diga no inventa nada
    sin = en_excel([["DNI", "Alumno", "Matemática"], [40000001, "Ana Paz", 7]])
    assert e.preceptora.post("/api/planillas/excel", json={"datos": sin}).json()["curso_detectado"] is None
    # un curso que la escuela no tiene tampoco se inventa
    otro = en_excel([["Curso 5°1"], ["DNI", "Alumno", "Matemática"], [40000001, "Ana Paz", 7]])
    assert e.preceptora.post("/api/planillas/excel", json={"datos": otro}).json()["curso_detectado"] is None
    assert e.preceptora.post("/api/planillas/excel", json={"datos": "no es un archivo"}).status_code == 422


def test_si_la_planilla_no_dice_el_curso_se_deduce_de_los_alumnos_que_figuran_en_ella(nueva_escuela):
    e = mundo(nueva_escuela)                                                           # 1°1: Ana, Luis y Eva (DNI 40000001 al 40000003)
    e.persona("alumno", "Dora Luna", "1.º 2.ª", dni="40000004")
    e.persona("alumno", "Raúl Vega", "1.º 2.ª", dni="40000005")
    leer = lambda filas: e.preceptora.post("/api/planillas/excel", json={"datos": en_excel(filas)}).json()
    cab = ["DNI", "Alumno", "Matemática"]
    primero = {"id": e.cursos["1.º 1.ª"], "nombre": "1.º 1.ª"}
    # sin título, pero todos los DNI son de 1°1: se deduce de los alumnos y la pantalla puede decirlo
    r = leer([cab, [40000001, "Ana Paz", 7], [40000002, "Luis Gil", 8], [40000003, "Eva Sol", 9]])
    assert r["curso_detectado"] == primero and r["curso_por"] == "alumnos"
    assert leer([cab, [40000004, "Dora Luna", 6], [40000005, "Raúl Vega", 7]])["curso_detectado"]["nombre"] == "1.º 2.ª"
    # alcanza con que casi todos sean del curso: un alumno nuevo que todavía no está cargado no lo impide (8 de 9), pero 8 de 11 ya es dudoso
    for i in range(5):
        e.persona("alumno", f"Alumno Extra{i}", "1.º 1.ª", dni=f"4000001{i}")
    ocho = [[40000001 + i, f"Alumno {i}", 7] for i in range(3)] + [[40000010 + i, f"Extra {i}", 7] for i in range(5)]
    assert leer([cab] + ocho + [[49999991, "Nuevo", 7]])["curso_detectado"] == primero
    assert leer([cab] + ocho + [[49999991, "Nuevo", 7], [49999992, "Otro", 7], [49999993, "Otro más", 7]])["curso_detectado"] is None
    # si no hay certeza no se inventa: un solo alumno, alumnos de dos cursos, DNI que nadie tiene o sin columna de DNI
    assert leer([cab, [40000001, "Ana Paz", 7]])["curso_detectado"] is None
    assert leer([cab, [40000001, "Ana Paz", 7], [40000002, "Luis Gil", 8], [40000004, "Dora Luna", 6]])["curso_detectado"] is None
    assert leer([cab, [40000001, "Ana Paz", 7], [40000002, "Luis Gil", 8], [49999991, "A", 5], [49999992, "B", 5], [49999993, "C", 5]])["curso_detectado"] is None
    assert leer([["Alumno", "Matemática"], ["Ana Paz", 7], ["Luis Gil", 8], ["Eva Sol", 9]])["curso_detectado"] is None
    sin = leer([cab, [49999991, "A", 5], [49999992, "B", 5]])
    assert sin["curso_detectado"] is None and sin["curso_por"] is None
    # si el título nombra un curso, manda el título (aunque los alumnos sean de otro) y uno que no existe no se reemplaza por otro
    titulo = leer([["Curso 1°2"], cab, [40000001, "Ana Paz", 7], [40000002, "Luis Gil", 8], [40000003, "Eva Sol", 9]])
    assert titulo["curso_detectado"]["nombre"] == "1.º 2.ª" and titulo["curso_por"] == "titulo"
    inexistente = leer([["Curso 5°1"], cab, [40000001, "Ana Paz", 7], [40000002, "Luis Gil", 8], [40000003, "Eva Sol", 9]])
    assert inexistente["curso_detectado"] is None and inexistente["curso_por"] is None
    # los alumnos de otra escuela no cuentan: cada escuela solo ve a los suyos
    otra = nueva_escuela()
    otra.persona("alumno", "Ajena Uno", "1.º 1.ª", dni="50000001")
    otra.persona("alumno", "Ajena Dos", "1.º 1.ª", dni="50000002")
    assert leer([cab, [50000001, "Ajena Uno", 7], [50000002, "Ajena Dos", 8]])["curso_detectado"] is None


def test_la_lectura_con_ia_informa_el_curso_del_documento(nueva_escuela, monkeypatch):
    import lectura
    e = mundo(nueva_escuela)
    cuerpo = {"curso_id": e.cursos["1.º 1.ª"], "periodo": "1C", "tipo": "image/png", "datos": "eA=="}
    monkeypatch.setattr(lectura, "pedir_modelo", lambda *a: '{"curso":"1° 2","periodo":"1C","filas":[]}')
    r = e.preceptora.post("/api/planillas/leer", json=cuerpo).json()
    assert r["curso_detectado"] == {"id": e.cursos["1.º 2.ª"], "nombre": "1.º 2.ª"} and "curso_documento" not in r
    monkeypatch.setattr(lectura, "pedir_modelo", lambda *a: '{"filas":[]}')
    assert e.preceptora.post("/api/planillas/leer", json=cuerpo).json()["curso_detectado"] is None


def test_integraciones_dice_lo_que_hay_conectado(nueva_escuela, monkeypatch, owner):
    e = mundo(nueva_escuela)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("CORREO_EN_CONSOLA", raising=False)
    assert e.director.get("/api/integraciones").json() == {"ia": False, "correo": None, "classroom": False}
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("CORREO_EN_CONSOLA", "1")
    r = owner.get("/api/integraciones").json()
    assert r == {"ia": True, "correo": "consola", "classroom": False}                  # nunca muestra la clave
    assert e.profesor.get("/api/integraciones").status_code == 403


def test_archivos_de_la_interfaz_y_cabeceras_de_seguridad():
    c = TestClient(app)
    r = c.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html") and "Materias Pendientes" in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"] and r.headers["x-frame-options"] == "DENY"
    tipos = {"/static/app.js": "text/javascript", "/static/base.js": "text/javascript", "/static/estilos.css": "text/css", "/static/icono.svg": "image/svg+xml"}
    for ruta, tipo in tipos.items():
        r = c.get(ruta)
        assert r.status_code == 200 and r.headers["content-type"].startswith(tipo), ruta
        assert r.headers["cache-control"] == "no-cache"
    assert c.get("/static/index_viejo.html").status_code == 404
    assert c.get("/static/%2e%2e/app.py").status_code == 404 and c.get("/static/../app.py").status_code == 404
    assert c.get("/static/no-existe.js").status_code == 404
    assert c.get("/api/estado").headers["cache-control"] == "no-store"
