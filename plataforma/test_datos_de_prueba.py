"""Recorrido completo con los archivos de la carpeta datos_de_prueba/: son los mismos que usa quien prueba la plataforma a mano.

Si alguno de estos archivos deja de funcionar, la guía de pruebas dejaría de ser cierta: por eso se prueban acá.
"""
import base64
from pathlib import Path
import pytest
from conftest import cliente

CARPETA = Path(__file__).parent / "datos_de_prueba"


def archivo(nombre):
    return base64.b64encode((CARPETA / nombre).read_bytes()).decode()


def importar(e, tipo, nombre, confirmar=True, **extra):
    r = e.director.post("/api/importar", json={"tipo": tipo, "archivo": nombre, "datos": archivo(nombre), "confirmar": confirmar, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def cargar_planilla(e, preceptora, nombre, periodo, curso=None, confirmar=True):
    """Hace lo mismo que la pantalla: lee el archivo, detecta el curso y analiza la planilla."""
    leida = preceptora.post("/api/planillas/excel", json={"datos": archivo(nombre), "archivo": nombre})
    assert leida.status_code == 200, leida.text
    leida = leida.json()
    detectado = leida["curso_detectado"]
    k = e.cursos[curso] if curso else detectado["id"]
    r = preceptora.post("/api/planillas", json={"curso_id": k, "periodo": periodo, "csv": leida["csv"], "confirmar": confirmar})
    assert r.status_code == 200, r.text
    return detectado, r.json()


def estados(e, materia, curso):
    mid = next(m["id"] for m in e.director.get("/api/materias").json() if m["nombre"] == materia and m["curso"] == curso)
    return {f["nombre"]: f["estado"] for f in e.director.get(f"/api/materias/{mid}/alumnos").json()}


@pytest.fixture
def piloto(nueva_escuela):
    """La Escuela Piloto de la guía: dos años con dos divisiones cada uno (1°1, 1°2, 2°1, 2°2)."""
    e = nueva_escuela(anios=2, divisiones=[2, 2])
    assert sorted(e.cursos) == ["1.º 1.ª", "1.º 2.ª", "2.º 1.ª", "2.º 2.ª"]
    return e


def test_importar_todas_las_personas_de_la_escuela_piloto(piloto):
    e = piloto
    # 1. Alumnos con el curso en una sola columna («1°1»). Ya se ve cómo quedará cada uno antes de confirmar.
    vista = importar(e, "alumnos", "01_alumnos_curso_junto.csv", confirmar=False)
    assert (vista["nuevos"], vista["errores"], vista["existentes"]) == (16, [], 0) and vista["mapeo"]["curso"] == "Curso"
    assert {f["curso"] for f in vista["filas"]} == {"1.º 1.ª", "1.º 2.ª", "2.º 1.ª", "2.º 2.ª"}
    assert e.director.get("/api/usuarios?r=alumno").json()["total"] == 0                                    # la vista previa no guarda nada
    hecho = importar(e, "alumnos", "01_alumnos_curso_junto.csv")
    assert hecho["nuevos"] == 16 and len(hecho["codigos"]) == 16
    # 2. Alumnos en Excel: títulos arriba, «Apellido y nombre» junto y Año / División en columnas separadas.
    hecho = importar(e, "alumnos", "02_alumnos_anio_y_division.xlsx")
    assert (hecho["nuevos"], hecho["errores"]) == (8, []) and hecho["mapeo"].keys() >= {"completo", "dni", "anio", "division"}
    por_curso = {k: e.director.get(f"/api/usuarios?r=alumno&curso_id={i}").json()["total"] for k, i in e.cursos.items()}
    assert por_curso == {"1.º 1.ª": 6, "1.º 2.ª": 6, "2.º 1.ª": 6, "2.º 2.ª": 6}
    # 3. Profesores: la materia y los cursos que dicta dejan todo asignado, sin crear las materias a mano.
    hecho = importar(e, "profesores", "03_profesores.xlsx")
    assert (hecho["nuevos"], hecho["asignaciones"], hecho["errores"]) == (7, 20, [])
    materias = e.director.get("/api/materias").json()
    assert len(materias) == 20 and all(m["profesor_id"] for m in materias)
    ingles = {m["curso"]: m["profesor"] for m in materias if m["nombre"] == "Inglés"}
    assert ingles == {"1.º 1.ª": "Paula Sánchez", "1.º 2.ª": "Marcos Torres", "2.º 1.ª": "Paula Sánchez", "2.º 2.ª": "Marcos Torres"}
    # 4. Preceptores (quedan con sus cursos fijados) y directivos.
    hecho = importar(e, "preceptores", "04_preceptores.csv")
    assert (hecho["nuevos"], hecho["errores"]) == (2, [])
    rios = e.director.get("/api/usuarios?r=preceptor&q=Ríos").json()["filas"][0]
    assert sorted(rios["cursos_fijados"].split(",")) == ["1.º 1.ª", "1.º 2.ª"]
    assert importar(e, "directivos", "05_directivos.csv")["nuevos"] == 1
    # Volver a importar el mismo archivo no duplica a nadie.
    otra_vez = importar(e, "alumnos", "01_alumnos_curso_junto.csv")
    assert (otra_vez["nuevos"], otra_vez["existentes"]) == (0, 16)


def test_importar_un_archivo_con_errores_y_un_cambio_de_curso(piloto):
    e = piloto
    importar(e, "alumnos", "01_alumnos_curso_junto.csv")
    nombre = "06_alumnos_con_errores_y_un_cambio_de_curso.csv"
    vista = importar(e, "alumnos", nombre, confirmar=False)
    estados_fila = [f["estado"] for f in vista["filas"]]
    assert estados_fila == ["nuevo", "nuevo", "error", "error", "error", "error", "error", "error", "cambia"]
    assert (vista["nuevos"], vista["cambian"], len(vista["errores"])) == (2, 1, 6)
    motivos = " | ".join(vista["errores"])
    for texto in ("DNI falta o no es válido", "no existe el curso", "DNI repetido", "correo no es válido", "falta el nombre"):
        assert texto in motivos
    hecho = importar(e, "alumnos", nombre)                                    # lo correcto se importa y lo dudoso queda afuera
    assert (hecho["nuevos"], hecho["cambian"]) == (2, 1)
    assert e.director.get("/api/usuarios?r=alumno&q=990000101").json()["total"] == 1
    assert e.director.get("/api/usuarios?r=alumno&q=990000001").json()["filas"][0]["curso"] == "2.º 2.ª"


def test_planillas_de_la_escuela_piloto_de_punta_a_punta(piloto):
    e = piloto
    for tipo, nombre in (("alumnos", "01_alumnos_curso_junto.csv"), ("alumnos", "02_alumnos_anio_y_division.xlsx"), ("profesores", "03_profesores.xlsx")):
        importar(e, tipo, nombre)
    pre = cliente(e.persona("preceptor", "Preceptora de prueba")[1])
    # 1.er cuatrimestre de 1°1: se detecta el curso por el título, hay una nota sin cargar (no es un aplazo)
    detectado, vista = cargar_planilla(e, pre, "07_planilla_1er_cuatrimestre_1-1.xlsx", "1C", confirmar=False)
    assert detectado["nombre"] == "1.º 1.ª"
    assert (vista["errores"], vista["leidas"], vista["guardada"]) == ([], 29, False) and len(vista["faltantes"]) == 1 and "Biología" in vista["faltantes"][0]
    detectado, hecho = cargar_planilla(e, pre, "07_planilla_1er_cuatrimestre_1-1.xlsx", "1C")
    assert hecho["guardada"] and hecho["completa"] is False                    # falta una nota: queda «incompleta» hasta que llegue
    # Las otras tres planillas: CSV con título, Excel y CSV sin DNI ni título de curso (se elige el curso a mano)
    for nombre, curso in (("08_planilla_1er_cuatrimestre_1-2.csv", None), ("09_planilla_1er_cuatrimestre_2-1.xlsx", None), ("10_planilla_1er_cuatrimestre_2-2_sin_dni.csv", "2.º 2.ª")):
        detectado, hecho = cargar_planilla(e, pre, nombre, "1C", curso)
        assert (detectado is None) == (curso is not None), nombre
        assert hecho["errores"] == [] and hecho["guardada"] and hecho["completa"] and hecho["leidas"] == 30, nombre
    panel = {f["curso"]: f["estado"] for f in pre.get("/api/planillas/panel?periodo=1C").json()}
    assert panel == {"1.º 1.ª": "incompleta", "1.º 2.ª": "cargada", "2.º 1.ª": "cargada", "2.º 2.ª": "cargada"}
    mate = estados(e, "Matemática", "1.º 1.ª")
    assert sorted(v for v in mate.values()) == ["pendiente", "sin_datos", "sin_datos", "sin_datos", "sin_datos", "sin_datos"]
    # Ciclo completo de una alumna de 1°1: 2.º cuatrimestre, diciembre y febrero
    cargar_planilla(e, pre, "11_planilla_2do_cuatrimestre_1-1.xlsx", "2C")
    assert sorted(estados(e, "Matemática", "1.º 1.ª").values()) == ["aprobada"] * 5 + ["pendiente"]
    cargar_planilla(e, pre, "12_planilla_diciembre_1-1.xlsx", "DIC")
    assert sorted(estados(e, "Matemática", "1.º 1.ª").values()) == ["aprobada"] * 6                       # recuperó Matemática en diciembre
    assert "pendiente" in estados(e, "Historia", "1.º 1.ª").values()                                       # Historia: 4, todavía puede rendir en febrero
    cargar_planilla(e, pre, "13_planilla_febrero_1-1.xlsx", "FEB")
    assert "previa" in estados(e, "Historia", "1.º 1.ª").values()                                          # desaprobó febrero: pasa a previa
    estadisticas = e.director.get("/api/estadisticas").json()
    assert estadisticas["con_previas"] == 1 and estadisticas["alumnos"] == 24


def test_planillas_para_la_escuela_de_demostracion(owner):
    """Las dos planillas «demo_» las carga la preceptora de la escuela de demostración."""
    from db import conectar
    import demo
    c = conectar()
    if c.execute("SELECT 1 FROM instituciones WHERE demo=1").fetchone():
        pytest.skip("Ya hay una escuela de demostración en esta base de pruebas")
    inst = demo.crear(c, "clave-segura-123")["inst_id"]
    try:
        pre = cliente("preceptora@demo.test", "clave-segura-123")
        panel = lambda: {f["curso"]: f["estado"] for f in pre.get("/api/planillas/panel?periodo=2C").json()}
        assert panel() == {"1.º 1.ª": "incompleta", "1.º 2.ª": "vencida", "2.º 1.ª": "cargada"}
        detectado, hecho = cargar_planilla(None, pre, "demo_01_planilla_2do_cuatrimestre_1-2.xlsx", "2C")
        assert detectado["nombre"] == "1.º 2.ª" and hecho["errores"] == [] and hecho["guardada"] and hecho["completa"] and hecho["cambios"] == []
        detectado, hecho = cargar_planilla(None, pre, "demo_02_planilla_2do_cuatrimestre_1-1_completa.xlsx", "2C")
        assert detectado["nombre"] == "1.º 1.ª" and hecho["errores"] == [] and hecho["guardada"] and hecho["completa"] and hecho["cambios"] == []
        assert panel() == {"1.º 1.ª": "cargada", "1.º 2.ª": "cargada", "2.º 1.ª": "cargada"}
    finally:
        demo.borrar(c, inst)
