"""Pruebas de planillas de notas, estados académicos, recuperación, carga del profesor, avisos, registro de cambios y estadísticas."""
from datetime import timedelta
from fastapi.testclient import TestClient
from app import app
from avisos import hoy
from conftest import CLAVE, cliente

COMPLETA = "DNI;Alumno;Matemática;Historia\n40000001;Ana Paz;4;8\n40000002;Luis Gil;9;9\n40000003;Eva Sol;7;7\n"


def mundo(nueva_escuela, **extra):
    """Una escuela con tres alumnos en 1.º 1.ª, un profesor de Matemática y una preceptora."""
    e = nueva_escuela(**extra)
    e.mats = e.asignar_materias()
    e.alumnos = {n: e.persona("alumno", n, "1.º 1.ª", dni=d)[0] for n, d in (("Ana Paz", "40000001"), ("Luis Gil", "40000002"), ("Eva Sol", "40000003"))}
    prof, mail = e.persona("profesor", "Laura Gómez")
    e.director.post("/api/materias/profesor", json={"materia_ids": [e.mats[("1.º 1.ª", "Matemática")]], "profesor_id": prof})
    e.profesor = cliente(mail)
    e.preceptora = cliente(e.persona("preceptor", "Carla Ríos")[1])
    e.alumno = lambda nombre: cliente(e.db.execute("SELECT email FROM usuarios WHERE id=?", (e.alumnos[nombre],)).fetchone()[0])
    e.mat = lambda nombre, curso="1.º 1.ª": e.mats[(curso, nombre)]
    return e


def planilla(e, periodo, texto, curso="1.º 1.ª", confirmar=True, cliente_=None):
    r = (cliente_ or e.preceptora).post("/api/planillas", json={"curso_id": e.cursos[curso], "periodo": periodo, "csv": texto, "confirmar": confirmar})
    assert r.status_code == 200, r.text
    return r.json()


def estados(e, materia):
    return {f["nombre"]: f["estado"] for f in e.director.get(f"/api/materias/{e.mat(materia)}/alumnos").json()}


# ---------- Planillas ----------
def test_planilla_vista_previa_y_guardado(nueva_escuela):
    e = mundo(nueva_escuela)
    vista = planilla(e, "1C", COMPLETA, confirmar=False)
    assert (vista["leidas"], vista["guardada"], vista["errores"], vista["faltantes"]) == (6, False, [], [])
    assert set(estados(e, "Matemática").values()) == {"sin_datos"}                                               # la vista previa no guarda nada
    hecho = planilla(e, "1C", COMPLETA)
    assert hecho["guardada"] and hecho["completa"]
    assert estados(e, "Matemática") == {"Ana Paz": "pendiente", "Luis Gil": "sin_datos", "Eva Sol": "sin_datos"}   # falta el 2.º cuatrimestre
    planilla(e, "2C", "DNI;Alumno;Matemática;Historia\n40000001;Ana Paz;7;8\n40000002;Luis Gil;9;9\n40000003;Eva Sol;7;7\n")
    assert estados(e, "Matemática") == {"Ana Paz": "pendiente", "Luis Gil": "aprobada", "Eva Sol": "aprobada"}
    assert estados(e, "Historia") == {"Ana Paz": "aprobada", "Luis Gil": "aprobada", "Eva Sol": "aprobada"}


def test_una_nota_faltante_no_es_un_aplazo(nueva_escuela):
    e = mundo(nueva_escuela)
    texto = "DNI;Alumno;Matemática;Historia\n40000001;Ana Paz;4;8\n40000002;Luis Gil;9;\n"
    r = planilla(e, "1C", texto)
    assert r["guardada"] and not r["completa"]
    assert "Luis Gil: Historia" in r["faltantes"] and "Eva Sol: no está en la planilla" in r["faltantes"]
    assert [m["materia"] for m in e.alumno("Luis Gil").get("/api/mis-materias").json()] == ["Matemática"]      # Historia no figura: no tiene nota
    assert e.alumno("Eva Sol").get("/api/mis-materias").json() == []
    assert set(estados(e, "Historia").values()) == {"sin_datos"}                                              # sin nota no es desaprobado


def test_planilla_con_errores_no_se_guarda(nueva_escuela):
    e = mundo(nueva_escuela)
    cab = "DNI;Alumno;Matemática;Historia\n"
    casos = {
        "40000001;Luis Gil;4;8": "el DNI 40000001 es de Ana Paz, pero la fila dice «Luis Gil»",
        "49999999;Zoe Nadie;4;8": "el DNI 49999999 no figura entre los alumnos de este curso",
        "?40000001;Ana Paz;4;8": "hay un dato dudoso (?)",
        "40000001;Ana Paz;11;8": "fuera de la escala 1 a 10",
        "40000001;Ana Paz;abc;8": "ilegible",
    }
    for fila, mensaje in casos.items():
        r = planilla(e, "1C", cab + fila)
        assert not r["guardada"] and mensaje in " ".join(r["errores"]), (fila, r)
    r = planilla(e, "1C", cab + "40000001;Ana Paz;4;8\n40000001;Ana Paz;4;8")
    assert not r["guardada"] and "aparece dos veces" in r["errores"][0]
    r = planilla(e, "1C", "DNI;Alumno;Matemática;Física\n40000001;Ana Paz;4;8")
    assert not r["guardada"] and "No reconozco la columna «Física»" in r["errores"][0] and "Matemática" in r["errores"][0]
    assert e.director.get(f"/api/materias/{e.mat('Matemática')}/alumnos").json()[0]["notas"] == {}
    r = e.preceptora.post("/api/planillas", json={"curso_id": e.cursos["1.º 1.ª"], "periodo": "3B", "csv": cab, "confirmar": True})
    assert r.status_code == 422 and "Período" in r.json()["detail"]


def test_identificar_alumnos_por_nombre_sin_dni(nueva_escuela):
    e = mundo(nueva_escuela)
    r = planilla(e, "1C", "Apellido y nombre;Matemática;Historia\nPaz, Ana;4;8\nGil Luis;9;9\nSol, Eva;7;7\n")
    assert r["guardada"] and r["completa"] and r["leidas"] == 6
    r = planilla(e, "2C", "Alumno;Matemática\nPaz Ana;5\nZ Y;6\n")
    assert not r["guardada"] and "no pude identificar a «Z Y»" in r["errores"][0]
    r = planilla(e, "2C", "N°;Alumno;Matemática;Promedio\n1;Paz Ana;5;5\n")                      # ignora N.º y promedio
    assert r["guardada"] and not r["errores"]


def test_planilla_en_excel_y_modelo_vacio(nueva_escuela):
    import base64, io
    from openpyxl import Workbook
    e = mundo(nueva_escuela)
    modelo = e.preceptora.get(f"/api/planillas/modelo/{e.cursos['1.º 1.ª']}").json()["csv"].splitlines()
    assert modelo[0] == "DNI;Alumno;Historia;Matemática" and modelo[1].startswith("40000001;Ana Paz")
    libro, buf = Workbook(), io.BytesIO()
    libro.active.append(["DNI", "Alumno", "Matemática", "Historia"])
    libro.active.append([40000001, "Ana Paz", 7, 8])
    libro.save(buf)
    csv = e.preceptora.post("/api/planillas/excel", json={"datos": base64.b64encode(buf.getvalue()).decode()}).json()["csv"]
    r = planilla(e, "1C", csv)
    assert r["guardada"] and r["leidas"] == 2


def test_panel_de_planillas_plazos_y_avisos(nueva_escuela):
    e = mundo(nueva_escuela)
    ids = e.cursos
    assert [x["estado"] for x in e.preceptora.get("/api/planillas/panel?periodo=1C").json()] == ["pendiente"] * 3
    assert e.director.put("/api/plazos", json={"periodo": "1C", "limite": str(hoy() - timedelta(days=5))}).status_code == 200
    panel = e.preceptora.get("/api/planillas/panel?periodo=1C").json()
    assert [x["estado"] for x in panel] == ["vencida"] * 3 and panel[0]["dias_demora"] == 5 and panel[0]["responsables"] == ["Todos los preceptores"]
    assert [x["curso"] for x in panel] == ["1.º 1.ª", "1.º 2.ª", "2.º 1.ª"]
    assert any("Falta la planilla de 1.º 1.ª" in a["texto"] for a in e.preceptora.get("/api/avisos").json())
    planilla(e, "1C", COMPLETA)
    estados_ = {x["curso"]: x["estado"] for x in e.preceptora.get("/api/planillas/panel?periodo=1C").json()}
    assert estados_ == {"1.º 1.ª": "cargada", "1.º 2.ª": "vencida", "2.º 1.ª": "vencida"}
    planilla(e, "2C", "DNI;Alumno;Matemática\n40000001;Ana Paz;7\n", confirmar=True)
    assert {x["curso"]: x["estado"] for x in e.director.get("/api/planillas/panel?periodo=2C").json()}["1.º 1.ª"] == "incompleta"
    assert e.preceptora.get("/api/planillas/faltantes/2C").json()[0] == {"nombre": "1.º 1.ª", "estado": "Incompleta"}
    assert e.director.put("/api/plazos", json={"periodo": "3B", "limite": "2030-01-01"}).status_code == 422
    assert [p["etiqueta"] for p in e.director.get("/api/plazos").json()] == ["1.er cuatrimestre"]
    assert e.director.delete("/api/plazos/1C").status_code == 200 and e.director.get("/api/plazos").json() == []


def test_lectura_con_ia_simulada(nueva_escuela, monkeypatch):
    import lectura
    e = mundo(nueva_escuela)
    cuerpo = {"curso_id": e.cursos["1.º 1.ª"], "periodo": "1C", "tipo": "image/png", "datos": "eA=="}
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert e.preceptora.post("/api/planillas/leer", json=cuerpo).status_code == 503
    falso = ('{"curso":"1°2","periodo":"1C","filas":[{"dni":"40000001","nombre":"Paz, Ana","notas":{"Matemática":"8","Historia":"7"}},'
             '{"dni":"40000001","nombre":"Gil Luis","notas":{"Matemática":"?"}}]}')
    monkeypatch.setattr(lectura, "pedir_modelo", lambda *a: falso)
    r = e.preceptora.post("/api/planillas/leer", json=cuerpo).json()
    filas = r["csv"].split("\n")
    assert filas[0] == "dni;Historia;Matemática" and filas[1].endswith(";7;8") and filas[2].startswith("?40000001")
    assert any("otro curso" in a for a in r["avisos"])                               # el documento dice 1°2 y se eligió 1.º 1.ª
    assert not planilla(e, "1C", r["csv"])["guardada"]                               # la duda bloquea la carga
    assert planilla(e, "1C", "\n".join(filas[:2]))["guardada"]


# ---------- Carga opcional del profesor y revisión ----------
def test_el_profesor_completa_solo_lo_que_falta(nueva_escuela):
    e = mundo(nueva_escuela)
    mid, p = e.mat("Matemática"), e.profesor
    ana, luis = e.alumnos["Ana Paz"], e.alumnos["Luis Gil"]
    r = p.put(f"/api/materias/{mid}/notas", json={"periodo": "1C", "notas": {str(ana): 4, str(luis): 9}}).json()
    assert (r["guardadas"], r["iguales"], r["conflictos"]) == (2, 0, [])
    assert {f["nombre"]: f["fuentes"] for f in p.get(f"/api/materias/{mid}/alumnos").json()} == {"Ana Paz": {"1C": "profesor"}, "Eva Sol": {}, "Luis Gil": {"1C": "profesor"}}
    r = p.put(f"/api/materias/{mid}/notas", json={"periodo": "1C", "notas": {str(ana): 4, str(luis): 5}}).json()
    assert (r["guardadas"], r["iguales"], r["conflictos"]) == (0, 1, [{"alumno_id": luis, "cargada": 9, "tuya": 5}])    # nunca pisa
    assert p.put(f"/api/materias/{mid}/notas", json={"periodo": "1C", "notas": {str(ana): 11}}).status_code == 422
    assert p.put(f"/api/materias/{mid}/notas", json={"periodo": "DIC", "notas": {}}).status_code == 422
    assert p.put(f"/api/materias/{e.mat('Historia')}/notas", json={"periodo": "1C", "notas": {}}).status_code == 404   # no es su materia
    assert e.alumno("Ana Paz").get("/api/mis-materias").json()[0]["estado"] == "pendiente"
    # la preceptora carga la planilla y corrige una nota que el profesor había cargado
    r = planilla(e, "1C", "DNI;Alumno;Matemática;Historia\n40000001;Ana Paz;5;8\n40000002;Luis Gil;9;9\n40000003;Eva Sol;7;7\n", confirmar=False)
    assert r["cambios"] == [{"alumno": "Ana Paz", "materia": "Matemática", "antes": 4, "ahora": 5, "fuente": "profesor"}]
    planilla(e, "1C", "DNI;Alumno;Matemática;Historia\n40000001;Ana Paz;5;8\n40000002;Luis Gil;9;9\n40000003;Eva Sol;7;7\n")
    assert any("La planilla del curso cambió notas de Matemática" in a["texto"] for a in p.get("/api/avisos").json())
    assert p.put(f"/api/materias/{mid}/notas", json={"periodo": "1C", "notas": {}}).status_code == 409     # ya llegó la planilla completa


# ---------- Exámenes de recuperación ----------
def deudora(e):
    planilla(e, "1C", "DNI;Alumno;Matemática\n40000001;Ana Paz;4\n40000002;Luis Gil;9\n40000003;Eva Sol;7\n")
    planilla(e, "2C", "DNI;Alumno;Matemática\n40000001;Ana Paz;5\n40000002;Luis Gil;9\n40000003;Eva Sol;7\n")


def test_recuperar_en_diciembre_y_febrero(nueva_escuela):
    e = mundo(nueva_escuela)
    deudora(e)
    mid, ana = e.mat("Matemática"), e.alumnos["Ana Paz"]
    assert estados(e, "Matemática")["Ana Paz"] == "pendiente"
    examen = lambda inst, nota, c=None: (c or e.preceptora).post("/api/examenes", json={"alumno_id": ana, "materia_id": mid, "instancia": inst, "nota": nota})
    assert examen("DIC", 3).json() == {"estado": "pendiente"}
    assert examen("FEB", 2).json() == {"estado": "previa"}
    avisos = [a["texto"] for a in e.alumno("Ana Paz").get("/api/avisos").json()]
    assert any("pasó a materia previa" in a for a in avisos) and any("Se cargó tu nota de Matemática (Diciembre): 3" in a for a in avisos)
    assert examen("PREVIA", 7).json() == {"estado": "aprobada"}
    assert any("¡Aprobaste Matemática!" in a["texto"] for a in e.alumno("Ana Paz").get("/api/avisos").json())
    assert examen("PREVIA", 7).status_code == 404                                       # ya no la debe
    assert e.profesor.post("/api/examenes", json={"alumno_id": e.alumnos["Luis Gil"], "materia_id": mid, "instancia": "DIC", "nota": 7}).status_code == 404
    assert e.alumno("Ana Paz").post("/api/examenes", json={"alumno_id": ana, "materia_id": mid, "instancia": "DIC", "nota": 10}).status_code == 403


def test_la_escuela_elige_sus_instancias_y_la_nota_de_recuperacion(nueva_escuela):
    e = mundo(nueva_escuela, instancias="FEB", minima_rec=4)
    deudora(e)
    mid, ana = e.mat("Matemática"), e.alumnos["Ana Paz"]
    examen = lambda inst, nota: e.preceptora.post("/api/examenes", json={"alumno_id": ana, "materia_id": mid, "instancia": inst, "nota": nota})
    assert examen("DIC", 7).status_code == 422                                          # esa escuela no tiene diciembre
    assert examen("FEB", 3).json() == {"estado": "previa"}
    assert examen("FEB", 4).json() == {"estado": "aprobada"}                            # con 4 alcanza en la instancia de recuperación
    assert e.director.get("/api/estadisticas").json()["recuperaciones"] == {"FEB": {"rindieron": 1, "aprobaron": 1}}


def test_recuperar_cada_periodo_por_separado(nueva_escuela):
    e = mundo(nueva_escuela, modo="periodo")
    planilla(e, "1C", "DNI;Alumno;Matemática\n40000001;Ana Paz;4\n40000002;Luis Gil;9\n40000003;Eva Sol;7\n")
    planilla(e, "2C", "DNI;Alumno;Matemática\n40000001;Ana Paz;5\n40000002;Luis Gil;9\n40000003;Eva Sol;7\n")
    mid, ana = e.mat("Matemática"), e.alumnos["Ana Paz"]
    examen = lambda inst, nota: e.preceptora.post("/api/examenes", json={"alumno_id": ana, "materia_id": mid, "instancia": inst, "nota": nota})
    assert examen("R1C", 7).json() == {"estado": "pendiente"}                           # recuperó el 1.er cuatrimestre pero debe el 2.º
    f = next(x for x in e.director.get(f"/api/materias/{mid}/alumnos").json() if x["nombre"] == "Ana Paz")
    assert f["adeudados"] == ["2C"]
    assert examen("R2C", 6).json() == {"estado": "aprobada"}
    assert e.preceptora.post("/api/planillas", json={"curso_id": e.cursos["1.º 1.ª"], "periodo": "R1C", "csv": "DNI;Matemática\n40000001;8", "confirmar": True}).json()["guardada"]


def test_avisos_automaticos_y_registro_de_cambios_legible(nueva_escuela):
    e = mundo(nueva_escuela)
    planilla(e, "1C", COMPLETA)
    assert [a["texto"] for a in e.alumno("Ana Paz").get("/api/avisos").json()] == ["Matemática quedó pendiente de recuperación."]
    assert e.alumno("Luis Gil").get("/api/avisos").json() == []
    r = e.director.get("/api/auditoria").json()
    assert r["total"] >= 6 and all("=" not in f["detalle"] or f["accion"] == "configuracion" for f in r["filas"])
    notas = [f for f in r["filas"] if f["accion"] == "nota"]
    assert "Ana Paz — Matemática (1.º 1.ª) — 1.er cuatrimestre: sin nota → 4" in [f["detalle"] for f in notas]
    auto = next(f for f in r["filas"] if f["accion"] == "automatico")
    assert auto["usuario"] == "Sistema" and "actualizó automáticamente" in auto["detalle"]
    pre = e.preceptora.get("/api/auditoria").json()
    assert pre["total"] > 0 and {f["accion"] for f in pre["filas"]} <= {a["clave"] for a in pre["acciones"]}
    assert all(f["accion"] in ("nota", "planilla", "automatico") for f in pre["filas"])                   # la preceptora ve solo lo académico
    assert {f["usuario"] for f in e.director.get("/api/auditoria?q=Ana").json()["filas"]} >= {"Carla Ríos"}   # buscar por alumno
    assert e.alumno("Ana Paz").get("/api/auditoria").status_code == 403 and e.profesor.get("/api/auditoria").status_code == 403


def test_estadisticas_con_filtros(nueva_escuela):
    e = mundo(nueva_escuela)
    planilla(e, "1C", COMPLETA)
    planilla(e, "2C", "DNI;Alumno;Matemática;Historia\n40000001;Ana Paz;5;3\n40000002;Luis Gil;9;9\n40000003;Eva Sol;7;7\n")
    d = e.director
    r = d.get("/api/estadisticas").json()
    assert (r["alumnos"], r["con_pendientes"], r["con_previas"], r["adeudadas"]) == (3, 1, 0, 2)
    assert {x["nombre"]: x["alumnos"] for x in r["por_materia"]} == {"Matemática (1.º 1.ª)": 1, "Historia (1.º 1.ª)": 1}
    assert r["por_anio"] == [{"nombre": "1.º año", "alumnos": 1}] and r["por_curso"] == [{"nombre": "1.º 1.ª", "alumnos": 1}]
    assert [(p["periodo"], p["cargadas"]) for p in r["planillas"]] == [("1C", 1), ("2C", 1)] and r["planillas"][0]["total"] == 3
    assert d.get("/api/estadisticas?anio=2").json()["adeudadas"] == 0
    assert d.get("/api/estadisticas?materia=Historia").json()["adeudadas"] == 1
    assert d.get("/api/estadisticas?estado=previa").json()["adeudadas"] == 0
    assert d.get(f"/api/estadisticas?curso_id={e.cursos['1.º 1.ª']}").json()["con_pendientes"] == 1
    assert d.get(f"/api/estadisticas?curso_id={e.cursos['2.º 1.ª']}").json()["alumnos"] == 0
    assert d.get("/api/estadisticas?periodo=1C").json()["planillas"] == [{"periodo": "1C", "etiqueta": "1.er cuatrimestre", "total": 3, "cargadas": 1}]
    assert e.profesor.get("/api/estadisticas").status_code == 403


def test_materias_adeudadas_y_mis_materias(nueva_escuela):
    e = mundo(nueva_escuela)
    deudora(e)
    deben = e.preceptora.get("/api/adeudadas").json()
    assert [(x["alumno"], x["materia"], x["estado"]) for x in deben] == [("Ana Paz", "Matemática (1.º 1.ª)", "pendiente")]
    assert [x["alumno"] for x in e.profesor.get("/api/adeudadas").json()] == ["Ana Paz"]
    mm = e.alumno("Ana Paz").get("/api/mis-materias").json()[0]
    assert (mm["materia"], mm["curso"], mm["profesor"], mm["estado"], mm["adeudados"], mm["notas"]) == ("Matemática", "1.º 1.ª", "Laura Gómez", "pendiente", ["1C", "2C"], {"1C": 4, "2C": 5})
    assert "Se deben todos los períodos desaprobados" in mm["modo_ayuda"] and mm["proxima"] is None
    assert e.alumno("Ana Paz").get("/api/adeudadas").status_code == 403
    cambio = e.profesor.get(f"/api/materias/{e.mat('Matemática')}/alumnos").json()
    assert [(f["nombre"], f["estado"], f["promedio"]) for f in cambio] == [("Ana Paz", "pendiente", 4.5), ("Eva Sol", "aprobada", 7), ("Luis Gil", "aprobada", 9)]
    assert e.profesor.get("/api/mis-cursos").json()[0]["materias"][0] == {"id": e.mat("Matemática"), "nombre": "Matemática", "modo_propio": None, "pendientes": 1, "previas": 0, "sin_datos": 0}
    assert e.profesor.get("/api/mis-cursos").json()[0]["alumnos"] == 3
