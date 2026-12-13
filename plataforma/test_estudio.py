"""Pruebas de materiales, consultas, evaluaciones, asistente de estudio, recuperación de contraseña y escuela de demostración."""
import pytest
from fastapi.testclient import TestClient
import demo, estudio
from app import app
from conftest import CLAVE, cliente
from db import conectar
from test_notas import deudora, mundo, planilla

CLAVE_DEMO = "Demo-clave-segura"


def con_deuda(nueva_escuela, **extra):
    """Escuela donde Ana debe Matemática y Luis y Eva la tienen aprobada."""
    e = mundo(nueva_escuela, **extra)
    deudora(e)
    return e


def textos(cli):
    return [a["texto"] for a in cli.get("/api/avisos").json()]


# ---------- Materiales ----------
def test_materiales_y_permisos(nueva_escuela):
    e = con_deuda(nueva_escuela)
    mid, p = e.mat("Matemática"), e.profesor
    tema = p.post(f"/api/materias/{mid}/temas", json={"titulo": "Ecuaciones"}).json()["id"]
    ruta = f"/api/temas/{tema}/materiales"
    assert p.post(ruta, json={"titulo": "x", "url": "javascript:alert(1)"}).status_code == 422
    assert p.post(ruta, json={"titulo": "x", "archivo": "virus.exe", "datos": "aG9sYQ=="}).status_code == 422
    assert p.post(ruta, json={"titulo": "x"}).status_code == 422
    apunte = p.post(ruta, json={"titulo": "Apunte", "archivo": "a.pdf", "datos": "aG9sYQ=="}).json()["id"]
    video = p.post(ruta, json={"titulo": "Video", "url": "https://ejemplo.test/v"}).json()["id"]
    assert {"Nuevo material en Matemática: Apunte", "Nuevo material en Matemática: Video"} <= set(textos(e.alumno("Ana Paz")))
    assert not any("Nuevo material" in t for t in textos(e.alumno("Luis Gil")))                         # avisa solo a quienes deben la materia
    r = e.alumno("Ana Paz").get(f"/api/materiales/{apunte}/archivo")
    assert r.content == b"hola" and "attachment" in r.headers["content-disposition"] and r.headers["x-content-type-options"] == "nosniff"
    assert e.alumno("Ana Paz").get(f"/api/materiales/{video}/archivo").status_code == 404                # un enlace no tiene archivo
    otro, _ = e.persona("alumno", "Sin Notas", "1.º 1.ª")
    ajeno = cliente(e.db.execute("SELECT email FROM usuarios WHERE id=?", (otro,)).fetchone()[0])
    assert ajeno.get(f"/api/materiales/{apunte}/archivo").status_code == 404 and ajeno.get(f"/api/materias/{mid}/temas").status_code == 404
    extranjero = nueva_escuela()
    assert extranjero.director.get(f"/api/materiales/{apunte}/archivo").status_code == 404
    estructura = e.alumno("Ana Paz").get(f"/api/materias/{mid}/temas").json()
    assert [(t["titulo"], [m["titulo"] for m in t["materiales"]]) for t in estructura] == [("Ecuaciones", ["Apunte", "Video"])]
    assert p.put(f"/api/temas/{tema}", json={"titulo": "Ecuaciones lineales"}).status_code == 200
    assert p.delete(f"/api/temas/{tema}").status_code == 409                                            # todavía tiene materiales
    assert p.delete(f"/api/materiales/{apunte}").status_code == 200 and p.delete(f"/api/materiales/{video}").status_code == 200
    assert p.delete(f"/api/temas/{tema}").status_code == 200
    assert e.alumno("Ana Paz").post(f"/api/materias/{mid}/temas", json={"titulo": "x"}).status_code == 403
    hist = p.post(f"/api/materias/{e.mat('Historia')}/temas", json={"titulo": "x"})
    assert hist.status_code == 404                                                                       # no es su materia


# ---------- Consultas ----------
def test_consultas_entre_alumno_y_profesor(nueva_escuela):
    e = con_deuda(nueva_escuela)
    mid, p, ana = e.mat("Matemática"), e.profesor, e.alumno("Ana Paz")
    ruta = f"/api/materias/{mid}/consultas"
    assert ana.post(ruta, json={"texto": "¿Entra la unidad 2?"}).status_code == 200
    assert "Nueva consulta en Matemática" in textos(p)
    hilo = p.get(ruta).json()
    assert hilo[0]["alumno"] == "Ana Paz" and hilo[0]["autor"] == "Ana Paz"
    assert p.post(ruta, json={"texto": "Sí, entra completa", "alumno_id": hilo[0]["alumno_id"]}).status_code == 200
    assert "Respondieron tu consulta en Matemática" in textos(ana)
    assert [x["autor"] for x in ana.get(ruta).json()] == ["Ana Paz", "Laura Gómez"]
    assert e.alumno("Luis Gil").get(ruta).status_code == 404 and e.alumno("Luis Gil").post(ruta, json={"texto": "hola"}).status_code == 404   # no la debe


# ---------- Evaluaciones y calendario ----------
def test_evaluaciones_calendario_y_avisos(nueva_escuela):
    e = con_deuda(nueva_escuela)
    mid, p, ana = e.mat("Matemática"), e.profesor, e.alumno("Ana Paz")
    ev = {"materia_id": mid, "fecha": "2099-03-01", "hora": "10:00", "temas": "Ecuaciones", "aula": "Aula 12", "indicaciones": "Traer calculadora"}
    i = p.post("/api/evaluaciones", json=ev).json()["id"]
    cal = ana.get("/api/calendario").json()
    assert cal[0]["temas"] == "Ecuaciones" and cal[0]["profesor"] == "Laura Gómez" and cal[0]["aula"] == "Aula 12"
    assert e.alumno("Luis Gil").get("/api/calendario").json() == []                                       # solo les llega a quienes deben la materia
    assert any("Nueva evaluación de Matemática: 01/03/2099 a las 10:00" in t for t in textos(ana))
    assert ana.get("/api/mis-materias").json()[0]["proxima"]["aula"] == "Aula 12"
    assert p.put(f"/api/evaluaciones/{i}", json=ev | {"fecha": "2099-03-02", "hora": "09:30"}).status_code == 200
    assert any("Cambió la evaluación de Matemática: ahora es el 02/03/2099 a las 09:30" in t for t in textos(ana))
    otro, mail = e.persona("profesor", "Otro Profe")
    assert cliente(mail).put(f"/api/evaluaciones/{i}", json=ev).status_code == 404 and cliente(mail).delete(f"/api/evaluaciones/{i}").status_code == 404
    assert p.post("/api/evaluaciones", json=ev | {"materia_id": e.mat("Historia")}).status_code == 404
    assert p.delete(f"/api/evaluaciones/{i}").status_code == 200
    assert ana.get("/api/calendario").json() == [] and any("Se canceló la evaluación" in t for t in textos(ana))
    assert len(p.get("/api/calendario").json()) == 0
    for quien in (e.director, e.preceptora):
        assert quien.get("/api/calendario").status_code == 403                                           # la dirección y la preceptoría no tienen calendario de evaluaciones
    assert p.post("/api/evaluaciones", json=ev | {"fecha": "no-es-fecha"}).status_code == 422
    # no se puede programar ni mover una evaluación a una fecha que ya pasó
    pasada = ev | {"fecha": "2020-01-10"}
    assert p.post("/api/evaluaciones", json=pasada).status_code == 400
    j = p.post("/api/evaluaciones", json=ev).json()["id"]
    assert p.put(f"/api/evaluaciones/{j}", json=pasada).status_code == 400
    assert p.get("/api/calendario").json()[0]["fecha"] == "2099-03-01"


# ---------- Asistente de estudio ----------
def test_asistente_de_estudio(nueva_escuela, monkeypatch):
    e = con_deuda(nueva_escuela)
    mid, ana = e.mat("Matemática"), e.alumno("Ana Paz")
    tema = e.profesor.post(f"/api/materias/{mid}/temas", json={"titulo": "Ecuaciones"}).json()["id"]
    e.profesor.post(f"/api/temas/{tema}/materiales", json={"titulo": "Apunte", "archivo": "apunte.txt", "datos": "ZWN1YWNpb24gZGUgcHJpbWVyIGdyYWRv"})
    ruta, pregunta = f"/api/materias/{mid}/asistente", {"pregunta": "¿Qué es una ecuación?"}
    assert e.alumno("Luis Gil").post(ruta, json=pregunta).status_code == 404                              # solo quien debe la materia
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ana.post(ruta, json=pregunta).status_code == 503
    visto = []
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(estudio, "preguntar", lambda s, m: visto.append((s, m)) or "Una ecuación es una igualdad.")
    assert ana.post(ruta, json=pregunta).json() == {"respuesta": "Una ecuación es una igualdad."}
    enviado = str(visto)
    assert "Apunte" in enviado and "ecuacion de primer grado" in enviado
    assert "Ana Paz" not in enviado and "40000001" not in enviado and "@x.test" not in enviado          # no se envían datos personales
    for _ in range(29):
        assert ana.post(ruta, json=pregunta).status_code == 200
    assert ana.post(ruta, json=pregunta).status_code == 429                                              # límite de 30 preguntas por hora
    assert e.profesor.post(ruta, json=pregunta).status_code == 403


# ---------- Contraseña olvidada ----------
def test_recuperar_contrasena(nueva_escuela, correos, monkeypatch):
    e = con_deuda(nueva_escuela)
    monkeypatch.setenv("CORREO_EN_CONSOLA", "1")
    mail = e.db.execute("SELECT email FROM usuarios WHERE id=?", (e.alumnos["Ana Paz"],)).fetchone()[0]
    ana, anon = cliente(mail), TestClient(app)
    assert anon.post("/api/recuperar", json={"email": "nadie@x.test"}).status_code == 200 and not correos     # no revela si el correo existe
    anon.post("/api/recuperar", json={"email": mail})
    anon.post("/api/recuperar", json={"email": mail})                                                       # un pedido por minuto
    assert len(correos) == 1 and correos[0][0] == mail
    datos = {"email": mail, "codigo": correos[0][2].split()[-1], "clave": "otra-clave-segura"}
    assert anon.post("/api/restablecer", json=datos | {"codigo": "MALO"}).status_code == 400
    assert anon.post("/api/restablecer", json=datos | {"clave": "corta"}).status_code == 422
    assert anon.post("/api/restablecer", json=datos).status_code == 200
    assert anon.post("/api/restablecer", json=datos).status_code == 400
    assert ana.get("/api/yo").status_code == 401                                                            # se cierran las sesiones abiertas
    assert TestClient(app).post("/api/login", json={"email": mail, "clave": "otra-clave-segura"}).status_code == 200


def test_sin_correo_configurado_no_se_finge(nueva_escuela, monkeypatch):
    for v in ("SMTP_HOST", "SMTP_FROM", "CORREO_EN_CONSOLA"):
        monkeypatch.delenv(v, raising=False)
    assert TestClient(app).post("/api/recuperar", json={"email": "alguien@x.test"}).status_code == 503


# ---------- Escuela de demostración ----------
@pytest.fixture
def con_demo(owner):
    if owner.get("/api/demo").json()["existe"]:
        owner.delete("/api/demo")
    r = owner.post("/api/demo", json={"clave": CLAVE_DEMO})
    assert r.status_code == 200, r.text
    yield r.json()
    owner.delete("/api/demo")


def test_demo_crea_una_cuenta_por_rol(owner, con_demo):
    cuentas = con_demo["cuentas"]
    por_rol = {}
    for c in cuentas:
        por_rol[c["rol"]] = por_rol.get(c["rol"], 0) + 1
        assert c["email"].endswith("@demo.test")
    assert por_rol == {"admin": 2, "preceptor": 2, "profesor": 4, "alumno": 20}
    assert [c["rol"] for c in cuentas][:2] == ["admin", "admin"]
    for mail, rol in (("director@demo.test", "admin"), ("preceptora@demo.test", "preceptor"), ("profesora@demo.test", "profesor"),
                      ("alumna.previa@demo.test", "alumno"), ("owner@x.test", "owner")):
        assert cliente(mail, CLAVE_DEMO if "demo" in mail else CLAVE).get("/api/yo").json()["rol"] == rol
    assert owner.post("/api/demo", json={"clave": CLAVE_DEMO}).status_code == 409                          # ya existe
    assert owner.post("/api/demo", json={"clave": "corta"}).status_code == 422


def test_demo_casos_armados_para_probar(con_demo):
    estado = lambda mail, materia: next(m["estado"] for m in cliente(mail, CLAVE_DEMO).get("/api/mis-materias").json() if m["materia"] == materia)
    assert estado("alumna.previa@demo.test", "Matemática") == "previa"
    assert estado("alumno.pendiente@demo.test", "Lengua y Literatura") == "pendiente"
    assert estado("alumno.recuperando@demo.test", "Matemática") == "pendiente"
    assert {m["estado"] for m in cliente("alumna.aprobada@demo.test", CLAVE_DEMO).get("/api/mis-materias").json()} == {"aprobada"}
    d = cliente("director@demo.test", CLAVE_DEMO)
    r = d.get("/api/estadisticas").json()
    assert (r["alumnos"], r["con_pendientes"], r["con_previas"], r["adeudadas"]) == (22, 5, 2, 8)      # 20 con cuenta + 2 que todavía no se registraron
    assert {x["curso"]: x["estado"] for x in d.get("/api/planillas/panel?periodo=2C").json()} == {"1.º 1.ª": "incompleta", "1.º 2.ª": "vencida", "2.º 1.ª": "cargada"}
    assert any("Falta la planilla de 1.º 2.ª" in t for t in textos(cliente("preceptora@demo.test", CLAVE_DEMO))) and textos(d)
    assert [c["nombre"] for c in d.get("/api/cursos").json()] == ["1.º 1.ª", "1.º 2.ª", "2.º 1.ª"]
    prof = cliente("profesora@demo.test", CLAVE_DEMO)
    assert [(c["nombre"], len(c["materias"])) for c in prof.get("/api/mis-cursos").json()] == [("1.º 1.ª", 1), ("1.º 2.ª", 1), ("2.º 1.ª", 1)]
    previa = cliente("alumna.previa@demo.test", CLAVE_DEMO)
    mat = next(m for m in previa.get("/api/mis-materias").json() if m["materia"] == "Matemática")
    assert mat["proxima"]["aula"] == "Aula 12" and mat["materiales"] == 2
    assert d.get("/api/calendario").status_code == 403


def test_demo_registro_de_prueba_con_y_sin_codigo(con_demo):
    sin = {s["dni"]: s for s in con_demo["registro_prueba"]}
    anon = TestClient(app)
    milagros, ezequiel = sin["999000091"], sin["999000092"]
    assert ezequiel["correo"] == "ezequiel@demo.test" and milagros["correo"] == ""
    act = lambda dni, mail, codigo="", **k: anon.post("/api/activar", json={"dni": dni, "codigo": codigo, "email": mail, "clave": CLAVE_DEMO} | k)
    r = act("999000091", "milagros@demo.test", milagros["codigo"]).json()
    assert "escuela de demostración" in r["mensaje"] and not r["listo"]
    k = r["mensaje"].split("es ")[-1].split(".")[0].split()[0]
    assert act("999000091", "milagros@demo.test", milagros["codigo"], codigo_correo=k).json()["listo"]
    r = act("999000092", "ezequiel@demo.test").json()                                                      # sin código: su correo figura en la lista
    k = r["mensaje"].split("es ")[-1].split(".")[0].split()[0]
    assert act("999000092", "ezequiel@demo.test", codigo_correo=k).json()["listo"]
    assert cliente("ezequiel@demo.test", CLAVE_DEMO).get("/api/yo").json()["curso"] == "1.º 1.ª"


def test_demo_cambiar_clave_y_borrar(owner, con_demo, nueva_escuela):
    assert owner.put("/api/demo/clave", json={"clave": "Otra-clave-demo1"}).status_code == 200
    assert TestClient(app).post("/api/login", json={"email": "director@demo.test", "clave": CLAVE_DEMO}).status_code == 401
    director = cliente("director@demo.test", "Otra-clave-demo1")
    real = nueva_escuela()
    lista = {i["nombre"]: i for i in owner.get("/api/instituciones").json()}
    assert lista[demo.NOMBRE]["demo"] and not lista[f"Escuela de prueba {real.k}"]["demo"]
    with pytest.raises(ValueError):
        demo.borrar(conectar(), real.id)                                                                    # nunca se borra una escuela real
    assert owner.delete("/api/demo").status_code == 200
    assert director.get("/api/yo").status_code == 401
    assert owner.get("/api/demo").json()["existe"] is False and owner.delete("/api/demo").status_code == 404
    db, i = conectar(), con_demo["inst_id"]
    for tabla in ("usuarios", "cursos", "materias", "catalogo", "auditoria", "plazos"):
        assert db.execute(f"SELECT COUNT(*) FROM {tabla} WHERE inst_id=?", (i,)).fetchone()[0] == 0, tabla
    assert db.execute("SELECT COUNT(*) FROM instituciones WHERE id=?", (i,)).fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM notas WHERE materia_id NOT IN (SELECT id FROM materias)").fetchone()[0] == 0
    assert real.director.get("/api/yo").status_code == 200                                                  # las demás escuelas no se tocan
    assert owner.post("/api/demo", json={"clave": CLAVE_DEMO}).status_code == 200                           # se puede volver a crear


def test_semilla_para_pruebas_en_el_plan_gratuito(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "vacia.db"))
    monkeypatch.setenv("SEMILLA_DEMO", "1")
    monkeypatch.setenv("DEMO_CLAVE", "corta")
    assert demo.semilla(conectar()) is None                                                                 # exige 12 caracteres
    monkeypatch.setenv("DEMO_CLAVE", "Semilla-segura-1")
    assert demo.semilla(conectar())["cuentas"]
    assert demo.semilla(conectar()) is None                                                                 # no repite si la base ya tiene usuarios
    assert cliente("owner@demo.test", "Semilla-segura-1").get("/api/panel").json()["demostracion"] == 1
    monkeypatch.delenv("SEMILLA_DEMO")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "otra.db"))
    assert demo.semilla(conectar()) is None                                                                 # sin la variable no hace nada
