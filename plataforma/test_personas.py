"""Pruebas de estructura (cursos, materias), importación por tipo de persona, activación de cuentas y gestión de personas."""
import base64, io
from fastapi.testclient import TestClient
from openpyxl import Workbook
from app import app
from conftest import CLAVE, cliente


def b64(x):
    return base64.b64encode(x if isinstance(x, bytes) else x.encode("utf-8")).decode()


def subir(d, tipo, contenido, nombre="lista.csv", **extra):
    r = d.post("/api/importar", json={"tipo": tipo, "archivo": nombre, "datos": b64(contenido)} | extra)
    assert r.status_code == 200, r.text
    return r.json()


def excel(*filas):
    libro, buf = Workbook(), io.BytesIO()
    for f in filas:
        libro.active.append(list(f))
    libro.save(buf)
    return buf.getvalue()


# ---------- Cursos ----------
def test_generar_cursos_por_anio(nueva_escuela):
    d = nueva_escuela(anios=6, divisiones=[]).director
    assert d.get("/api/cursos").json() == []
    assert d.post("/api/cursos/generar", json={"divisiones": [7, 3, 2]}).json()["mensaje"] == "Se crearon 12 cursos nuevos."
    cursos = d.get("/api/cursos").json()
    assert [c["anio"] for c in cursos] == [1] * 7 + [2] * 3 + [3] * 2
    assert [c["nombre"] for c in cursos][:2] == ["1.º 1.ª", "1.º 2.ª"] and cursos[6]["nombre"] == "1.º 7.ª" and cursos[7]["nombre"] == "2.º 1.ª"
    assert d.post("/api/cursos/generar", json={"divisiones": [7, 3, 2]}).json()["mensaje"].startswith("No había")
    assert d.post("/api/cursos/generar", json={"divisiones": [11]}).json()["mensaje"] == "Se crearon 4 cursos nuevos."
    assert [c["nombre"] for c in d.get("/api/cursos").json()][7:11] == ["1.º 8.ª", "1.º 9.ª", "1.º 10.ª", "1.º 11.ª"]   # orden natural
    assert d.post("/api/cursos/generar", json={"divisiones": [0, 0, 0, 2], "nombres": "letras"}).json()["mensaje"] == "Se crearon 2 cursos nuevos."
    assert [c["nombre"] for c in d.get("/api/cursos").json()][-2:] == ["4.º A", "4.º B"]
    assert d.post("/api/cursos/generar", json={"divisiones": [1] * 7}).status_code == 422       # la institución tiene 6 años
    assert d.post("/api/cursos/generar", json={"divisiones": []}).status_code == 422


def test_curso_individual_y_borrado(nueva_escuela):
    e = nueva_escuela(divisiones=[], anios=6)
    d = e.director
    nuevo = d.post("/api/cursos", json={"nombre": "4º 9ª"}).json()["id"]
    assert d.post("/api/cursos", json={"anio": 5, "division": "b"}).status_code == 200
    assert {c["nombre"] for c in d.get("/api/cursos").json()} == {"4.º 9.ª", "5.º B"}
    assert d.post("/api/cursos", json={"nombre": "4 9"}).status_code == 409                       # ya existe, aunque se escriba distinto
    assert d.post("/api/cursos", json={"nombre": "cualquier cosa"}).status_code == 422
    assert d.post("/api/cursos", json={"anio": 7, "division": "1"}).status_code == 422             # más años de los que tiene la escuela
    e.cursos = {c["nombre"]: c["id"] for c in d.get("/api/cursos").json()}
    e.persona("alumno", "Ana Paz", "4.º 9.ª")
    assert d.delete(f"/api/cursos/{nuevo}").status_code == 409                                      # tiene alumnos
    assert d.delete(f"/api/cursos/{e.cursos['5.º B']}").status_code == 200


# ---------- Materias ----------
def test_una_materia_en_muchos_cursos_a_la_vez(nueva_escuela):
    e = nueva_escuela(divisiones=[8])
    d = e.director
    ids = list(e.cursos.values())
    assert len(ids) == 8
    r = d.post("/api/materias/asignar", json={"nombres": ["Matemática"], "curso_ids": ids}).json()
    assert (r["creadas"], r["existentes"]) == (8, 0) and r["mensaje"] == "Se crearon 8 materias."
    r = d.post("/api/materias/asignar", json={"nombres": ["Matemática", "Taller de Robótica"], "curso_ids": ids[:2]}).json()
    assert (r["creadas"], r["existentes"]) == (2, 2)
    assert "Taller de Robótica" in [x["nombre"] for x in d.get("/api/catalogo").json()]            # una materia nueva se suma al catálogo
    assert len(d.get("/api/materias").json()) == 10


def test_catalogo_editable(nueva_escuela):
    d = nueva_escuela().director
    cat = d.get("/api/catalogo").json()
    assert len(cat) >= 20 and "Matemática" in [x["nombre"] for x in cat]
    nuevo = d.post("/api/catalogo", json={"nombre": "Teatro"}).json()["id"]
    assert d.post("/api/catalogo", json={"nombre": "teatro"}).status_code == 409                    # sin distinguir mayúsculas
    assert d.delete(f"/api/catalogo/{nuevo}").status_code == 200
    quitada = next(x["id"] for x in cat if x["nombre"] == "Música")
    d.delete(f"/api/catalogo/{quitada}")
    assert "Música" not in [x["nombre"] for x in d.get("/api/catalogo").json()]
    assert d.post("/api/catalogo/restaurar").json()["mensaje"] == "Se agregaron 1 materias sugeridas."
    assert d.post("/api/catalogo/restaurar").json()["mensaje"] == "Ya estaban todas las materias sugeridas."


def test_profesor_en_lote_y_borrado_de_materias(nueva_escuela):
    e = nueva_escuela()
    mats = e.asignar_materias()
    d = e.director
    prof, _ = e.persona("profesor", "Laura Gómez")
    ids = [v for (curso, nombre), v in mats.items() if nombre == "Matemática"]
    assert d.post("/api/materias/profesor", json={"materia_ids": ids, "profesor_id": prof}).status_code == 200
    assert {m["profesor"] for m in d.get("/api/materias").json() if m["nombre"] == "Matemática"} == {"Laura Gómez"}
    alumno, _ = e.persona("alumno", "Ana Paz", "1.º 1.ª")
    assert d.post("/api/materias/profesor", json={"materia_ids": ids, "profesor_id": alumno}).status_code == 422   # no es profesor
    h = mats[("1.º 1.ª", "Historia")]
    e.db.execute("INSERT INTO notas(alumno_id,materia_id,periodo,nota) VALUES(?,?,'1C',8)", (alumno, h))
    assert d.delete(f"/api/materias/{h}").status_code == 409                                         # tiene notas
    assert d.delete(f"/api/materias/{mats[('2.º 1.ª', 'Historia')]}").status_code == 200


def test_criterio_de_recuperacion_por_materia(nueva_escuela):
    e = nueva_escuela()
    mats = e.asignar_materias()
    m = mats[("1.º 1.ª", "Matemática")]
    prof, mail = e.persona("profesor", "Laura Gómez")
    e.director.post("/api/materias/profesor", json={"materia_ids": [m], "profesor_id": prof})
    p = cliente(mail)
    assert p.put(f"/api/materias/{m}/regla", json={"modo": "ultimo"}).status_code == 200
    assert next(x for x in p.get("/api/materias").json() if x["id"] == m)["modo_propio"] == "ultimo"
    assert p.put(f"/api/materias/{m}/regla", json={"modo": "raro"}).status_code == 422
    assert p.put(f"/api/materias/{mats[('1.º 1.ª', 'Historia')]}/regla", json={"modo": "ultimo"}).status_code == 403   # no es su materia
    assert p.put(f"/api/materias/{m}/regla", json={"modo": None}).status_code == 200
    assert next(x for x in p.get("/api/materias").json() if x["id"] == m)["modo_propio"] is None


# ---------- Importación por tipo ----------
def test_importar_alumnos_con_curso_en_una_columna(nueva_escuela):
    e = nueva_escuela()
    d = e.director
    texto = ("Apellido;Nombre;DNI;Curso;Correo electrónico\nPaz;Ana;99900001;1°1;\nSoto;Juan;99900002;1.º 2.ª;juan@ejemplo.test\n"
             "Vera;Lucía;99900003;2°1;\nMal;Dato;abc;1°1;\nSin;Curso;99900004;9°9;\nPaz;Ana;99900001;1°1;\n")
    vista = subir(d, "alumnos", texto.encode("cp1252"))                                              # vista previa: no guarda nada
    assert (vista["nuevos"], len(vista["errores"]), vista["codigos"]) == (3, 3, [])
    assert [f["curso"] for f in vista["filas"][:3]] == ["1.º 1.ª", "1.º 2.ª", "2.º 1.ª"]
    assert [f["estado"] for f in vista["filas"]] == ["nuevo", "nuevo", "nuevo", "error", "error", "error"]
    assert "no existe el curso «9°9»" in vista["filas"][4]["motivo"] and "repetido" in vista["filas"][5]["motivo"]
    assert [c["clave"] for c in vista["campos"]] == ["nombre", "apellido", "dni", "curso", "correo"]    # solo los campos de un alumno
    assert d.get("/api/usuarios?r=alumno").json()["total"] == 0
    hecho = subir(d, "alumnos", texto, confirmar=True)
    assert hecho["nuevos"] == 3 and len(hecho["codigos"]) == 3 and {c[0] for c in hecho["codigos"]} == {"99900001", "99900002", "99900003"}
    assert all(len(c[3]) == 10 for c in hecho["codigos"])
    lista = d.get("/api/usuarios?r=alumno").json()
    assert lista["total"] == 3 and {f["curso"] for f in lista["filas"]} == {"1.º 1.ª", "1.º 2.ª", "2.º 1.ª"}
    assert [f["correo_cargado"] for f in lista["filas"] if f["nombre"].startswith("Juan")] == ["juan@ejemplo.test"]
    otra = subir(d, "alumnos", texto, confirmar=True)                                                # repetir no duplica
    assert otra["nuevos"] == 0 and otra["existentes"] == 3 and otra["codigos"] == []


def test_importar_alumnos_con_anio_y_division_separados(nueva_escuela):
    d = nueva_escuela().director
    r = subir(d, "alumnos", "Nombre,Apellido,Documento,Año,División\nAna,Paz,41.000.011,1,1\nLuis,Gil,41.000.012,2,1\n", confirmar=True)
    assert r["nuevos"] == 2 and r["mapeo"]["anio"] == "Año" and r["mapeo"]["division"] == "División"
    assert {f["curso"] for f in d.get("/api/usuarios?r=alumno").json()["filas"]} == {"1.º 1.ª", "2.º 1.ª"}


def test_importar_excel_con_titulos_arriba_y_apellido_y_nombre_juntos(nueva_escuela):
    d = nueva_escuela().director
    libro = excel(["Listado oficial 2026", "", ""], ["", "", ""], ["Apellido y nombre", "DNI", "Curso"],
                  ["Paz, Ana", 41000021, "1°1"], ["Gil Luis", 41000022, "1°2"])
    r = subir(d, "alumnos", libro, "lista.xlsx", confirmar=True)
    assert r["nuevos"] == 2 and not r["errores"]
    assert r["mapeo"] == {"completo": "Apellido y nombre", "dni": "DNI", "curso": "Curso"}
    assert [f["nombre"] for f in d.get("/api/usuarios?r=alumno").json()["filas"]] == ["Ana Paz", "Gil Luis"]   # «Paz, Ana» se da vuelta; sin coma se respeta lo escrito


def test_columnas_que_faltan_y_ajuste_manual(nueva_escuela):
    d = nueva_escuela().director
    r = subir(d, "alumnos", "Nombre;Apellido;Documento\nAna;Paz;41000031\n")
    assert r["nuevos"] == 0 and "Curso" in r["errores"][0] and r["faltan"]
    otro = subir(d, "alumnos", "Alumno;Documento;Aula\nPaz, Ana;41000031;1°1\n", mapeo={"completo": "Alumno", "dni": "Documento", "curso": "Aula"})
    assert otro["nuevos"] == 1 and otro["filas"][0]["nombre"] == "Ana Paz"
    assert d.post("/api/importar", json={"tipo": "alumnos", "archivo": "x.xlsx", "datos": b64("no es un excel")}).status_code == 422


def test_importar_profesores_con_materia_y_varios_cursos(nueva_escuela):
    e = nueva_escuela()
    d = e.director
    texto = ("Apellido;Nombre;DNI;Materia;Curso\nGómez;Laura;99900021;Matemática;1°1, 1°2\nNúñez;Silvia;99900022;Historia;1°1 y 2°1\n"
             "Raro;Pedro;99900023;Matemática;\nOtro;Juan;99900024;Biología;7°7\n")
    vista = subir(d, "profesores", texto)
    assert (vista["nuevos"], vista["asignaciones"], len(vista["errores"])) == (2, 4, 2)
    assert "indicá en qué curso dicta esa materia" in vista["errores"][0] and "no existe el curso «7°7»" in vista["errores"][1]
    assert [c["clave"] for c in vista["campos"]] == ["nombre", "apellido", "dni", "materia", "curso", "correo"]    # profesor: sin año ni división
    hecho = subir(d, "profesores", texto, confirmar=True)
    assert hecho["nuevos"] == 2
    mats = d.get("/api/materias").json()
    assert {(m["curso"], m["nombre"], m["profesor"]) for m in mats} == {("1.º 1.ª", "Matemática", "Laura Gómez"), ("1.º 2.ª", "Matemática", "Laura Gómez"),
                                                                        ("1.º 1.ª", "Historia", "Silvia Núñez"), ("2.º 1.ª", "Historia", "Silvia Núñez")}
    ya = subir(d, "profesores", "Apellido;Nombre;DNI;Materia;Curso\nOtro;Pablo;99900025;Matemática;1°1\n", confirmar=True)
    assert any("ya tiene otro profesor" in a for a in ya["avisos"])


def test_importar_preceptores_y_directivos(nueva_escuela):
    e = nueva_escuela()
    d = e.director
    r = subir(d, "preceptores", "Apellido;Nombre;DNI;Curso\nRíos;Carla;99900031;1°1\n", confirmar=True)
    assert r["nuevos"] == 1 and [c["clave"] for c in r["campos"]] == ["nombre", "apellido", "dni", "curso", "correo"]
    assert e.db.execute("SELECT COUNT(*) FROM fijados f JOIN usuarios u ON u.id=f.usuario_id WHERE u.inst_id=?", (e.id,)).fetchone()[0] == 1
    r = subir(d, "directivos", "Apellido;Nombre;DNI\nSalinas;Jorge;99900032\n", confirmar=True)
    assert r["nuevos"] == 1 and [c["clave"] for c in r["campos"]] == ["nombre", "apellido", "dni", "correo"]
    assert d.get("/api/usuarios?r=admin").json()["total"] == 2
    dni_alumno, _ = e.persona("alumno", "Ana Paz", "1.º 1.ª", dni="99900033")
    err = subir(d, "profesores", "Apellido;Nombre;DNI\nPaz;Ana;99900033\n", confirmar=True)
    assert "ya existe como alumno" in err["errores"][0]


def test_plantillas_descargables(nueva_escuela):
    d = nueva_escuela().director
    for tipo, columnas in (("alumnos", "Curso"), ("profesores", "Materia"), ("preceptores", "Curso"), ("directivos", "DNI")):
        r = d.get(f"/api/importar/plantilla/{tipo}?formato=csv")
        assert r.status_code == 200 and columnas in r.content.decode("utf-8-sig") and "attachment" in r.headers["content-disposition"]
        x = d.get(f"/api/importar/plantilla/{tipo}?formato=xlsx")
        assert x.status_code == 200 and x.content[:2] == b"PK"
    assert d.get("/api/importar/plantilla/otra").status_code == 404
    assert "Año" not in d.get("/api/importar/plantilla/profesores?formato=csv").content.decode("utf-8-sig")


def test_dominio_exigido_en_la_importacion(nueva_escuela):
    d = nueva_escuela(dominio="colegio.edu.ar", exigir_dominio=True).director
    r = subir(d, "alumnos", "Apellido;Nombre;DNI;Curso;Correo\nPaz;Ana;99900041;1°1;ana@gmail.com\nGil;Luis;99900042;1°1;luis@colegio.edu.ar\n")
    assert r["nuevos"] == 1 and "debe terminar en @colegio.edu.ar" in r["errores"][0]


# ---------- Activación de cuentas ----------
def activar(anon, dni, email, codigo="", **extra):
    return anon.post("/api/activar", json={"dni": dni, "codigo": codigo, "email": email, "clave": CLAVE} | extra)


def test_activacion_con_codigo_y_correo_verificado(nueva_escuela, correos):
    d = nueva_escuela().director
    codigo = subir(d, "alumnos", "Apellido;Nombre;DNI;Curso\nPaz;Ana;99900051;1°1\n", confirmar=True)["codigos"][0][3]
    anon = TestClient(app)
    assert activar(anon, "99900051", "ana@ejemplo.test", "CODIGOMALO").status_code == 400
    r = activar(anon, "99.900.051", "ana@ejemplo.test", codigo.lower())                               # tolera puntos del DNI y minúsculas
    assert r.status_code == 200 and not r.json()["listo"] and correos[0][0] == "ana@ejemplo.test"
    k = correos[0][2].split()[-1]
    assert activar(anon, "99900051", "ana@ejemplo.test", codigo, codigo_correo="MALO").status_code == 400
    r = activar(anon, "99900051", "ana@ejemplo.test", codigo, codigo_correo=k)
    assert r.json() == {"mensaje": "Cuenta activada. Ya podés ingresar.", "listo": True}
    assert cliente("ana@ejemplo.test").get("/api/yo").json()["curso"] == "1.º 1.ª"
    assert activar(anon, "99900051", "ana@ejemplo.test", codigo, codigo_correo=k).status_code == 400      # el código es de un solo uso


def test_activacion_sin_codigo_si_el_correo_esta_en_la_lista(nueva_escuela, correos):
    d = nueva_escuela().director
    subir(d, "alumnos", "Apellido;Nombre;DNI;Curso;Correo\nGil;Luis;99900061;1°1;luis@ejemplo.test\nSoto;Eva;99900062;1°1;\n", confirmar=True)
    anon = TestClient(app)
    ok = activar(anon, "99900061", "luis@ejemplo.test")                                                  # el correo coincide con la lista
    assert ok.status_code == 200 and len(correos) == 1 and correos[0][0] == "luis@ejemplo.test"
    mal = activar(anon, "99900061", "otro@ejemplo.test")                                                 # otro correo: misma respuesta, no se envía nada
    assert mal.status_code == 200 and mal.json()["mensaje"] == ok.json()["mensaje"] and len(correos) == 1
    sin_correo = activar(anon, "99900062", "eva@ejemplo.test")                                           # sin correo en la lista hace falta el código
    assert sin_correo.json()["mensaje"] == ok.json()["mensaje"] and len(correos) == 1
    assert activar(anon, "99900061", "luis@ejemplo.test").status_code == 200 and len(correos) == 1        # un envío por minuto
    k = correos[0][2].split()[-1]
    assert activar(anon, "99900061", "luis@ejemplo.test", codigo_correo=k).json()["listo"]
    assert cliente("luis@ejemplo.test").get("/api/yo").json()["rol"] == "alumno"


def test_bloqueo_de_activacion_por_intentos(nueva_escuela, correos):
    d = nueva_escuela().director
    codigo = subir(d, "alumnos", "Apellido;Nombre;DNI;Curso\nPaz;Ana;99900071;1°1\n", confirmar=True)["codigos"][0][3]
    anon = TestClient(app)
    for _ in range(5):
        assert activar(anon, "99900071", "ana@ejemplo.test", "INCORRECTO1").status_code == 400
    assert activar(anon, "99900071", "ana@ejemplo.test", codigo).status_code == 400                       # bloqueado temporalmente


def test_activacion_con_dominio_exigido(nueva_escuela, correos):
    d = nueva_escuela(dominio="colegio.edu.ar", exigir_dominio=True).director
    codigo = subir(d, "alumnos", "Apellido;Nombre;DNI;Curso\nPaz;Ana;99900081;1°1\n", confirmar=True)["codigos"][0][3]
    r = activar(TestClient(app), "99900081", "ana@gmail.com", codigo)
    assert r.status_code == 422 and "@colegio.edu.ar" in r.json()["detail"] and not correos


def test_codigo_nuevo_para_quien_lo_perdio(nueva_escuela, correos):
    e = nueva_escuela()
    d = e.director
    codigo = subir(d, "alumnos", "Apellido;Nombre;DNI;Curso\nPaz;Ana;99900091;1°1\n", confirmar=True)["codigos"][0][3]
    uid = d.get("/api/usuarios?q=Paz").json()["filas"][0]["id"]
    nuevo = d.post(f"/api/usuarios/{uid}/codigo").json()["codigo"]
    assert nuevo != codigo
    assert activar(TestClient(app), "99900091", "ana@ejemplo.test", codigo).status_code == 400
    assert activar(TestClient(app), "99900091", "ana@ejemplo.test", nuevo).status_code == 200


def test_activacion_de_demostracion_muestra_el_codigo(nueva_escuela, correos):
    e = nueva_escuela()
    e.db.execute("UPDATE instituciones SET demo=1 WHERE id=?", (e.id,))
    codigo = subir(e.director, "alumnos", "Apellido;Nombre;DNI;Curso;Correo\nPaz;Ana;99900101;1°1;ana@demo.test\n", confirmar=True)["codigos"][0][3]
    r = activar(TestClient(app), "99900101", "ana@demo.test", codigo).json()
    assert "escuela de demostración" in r["mensaje"] and not correos
    k = r["mensaje"].split("es ")[-1].split(".")[0].split()[0]
    assert activar(TestClient(app), "99900101", "ana@demo.test", codigo, codigo_correo=k).json()["listo"]


# ---------- Gestión de personas ----------
def test_personas_filtros_y_paginas(nueva_escuela):
    e = nueva_escuela()
    d = e.director
    for i in range(55):
        e.persona("alumno", f"Alumno {i:02d}", "1.º 1.ª" if i % 2 else "2.º 1.ª")
    e.persona("profesor", "Laura Gómez")
    r = d.get("/api/usuarios?r=alumno").json()
    assert r["total"] == 55 and len(r["filas"]) == 50 and len(d.get("/api/usuarios?r=alumno&pagina=1").json()["filas"]) == 5
    assert d.get("/api/usuarios?anio=2").json()["total"] == 28 and d.get("/api/usuarios?anio=1").json()["total"] == 27
    assert d.get(f"/api/usuarios?curso_id={e.cursos['1.º 1.ª']}").json()["total"] == 27
    assert d.get("/api/usuarios?q=Gómez").json()["filas"][0]["rol"] == "profesor"
    assert [f["yo"] for f in d.get("/api/usuarios?r=admin").json()["filas"]] == [True]


def test_el_director_no_puede_desactivarse_ni_dejar_la_escuela_sin_direccion(nueva_escuela):
    e = nueva_escuela()
    d = e.director
    mi_id = d.get("/api/usuarios?r=admin").json()["filas"][0]["id"]
    r = d.put(f"/api/usuarios/{mi_id}", json={"activo": False})
    assert r.status_code == 422 and "propia cuenta" in r.json()["detail"]
    otro, mail = e.persona("admin", "Vice Director")
    assert d.put(f"/api/usuarios/{otro}", json={"activo": False}).status_code == 200
    assert d.put(f"/api/usuarios/{otro}", json={"activo": True}).status_code == 200
    segundo = cliente(mail)
    assert segundo.put(f"/api/usuarios/{mi_id}", json={"activo": False}).status_code == 200
    assert segundo.put(f"/api/usuarios/{otro}", json={"activo": False}).status_code == 422


def test_pasar_un_alumno_de_curso(nueva_escuela):
    e = nueva_escuela()
    d = e.director
    al, _ = e.persona("alumno", "Ana Paz", "1.º 1.ª")
    prof, _ = e.persona("profesor", "Laura Gómez")
    assert d.put(f"/api/usuarios/{al}", json={"curso_id": e.cursos["2.º 1.ª"]}).status_code == 200
    assert d.get("/api/usuarios?r=alumno").json()["filas"][0]["curso"] == "2.º 1.ª"
    assert d.put(f"/api/usuarios/{prof}", json={"curso_id": e.cursos["2.º 1.ª"]}).status_code == 422
    assert "cambio_curso" in [a["clave"] for a in d.get("/api/auditoria").json()["acciones"]]


def test_alta_individual_de_una_persona(nueva_escuela):
    e = nueva_escuela()
    d = e.director
    r = d.post("/api/personas", json={"rol": "alumno", "nombre": "Ana", "apellido": "Paz", "dni": "41.000.101", "curso_id": e.cursos["1.º 1.ª"]})
    assert r.status_code == 200 and r.json()["codigos"][0][0] == "41000101"
    assert d.post("/api/personas", json={"rol": "alumno", "nombre": "Ana", "apellido": "Paz", "dni": "41000101", "curso_id": e.cursos["1.º 1.ª"]}).json() == {"codigos": [], "existentes": 1}
    mal = d.post("/api/personas", json={"rol": "alumno", "nombre": "Luis", "apellido": "Gil", "dni": "12"})
    assert mal.status_code == 422
    assert d.post("/api/personas", json={"rol": "profesor", "nombre": "Eva", "apellido": "Sol", "dni": "41000102"}).json()["codigos"]


def test_nuevo_ciclo(nueva_escuela):
    d = nueva_escuela().director
    assert d.post("/api/ciclo", json={"confirmacion": "si"}).status_code == 422
    assert d.post("/api/ciclo", json={"confirmacion": "nuevo ciclo"}).status_code == 200


# ---------- Aislamiento entre escuelas ----------
def test_una_escuela_no_ve_ni_toca_a_la_otra(nueva_escuela):
    a, b = nueva_escuela(), nueva_escuela()
    mats = a.asignar_materias()
    b.asignar_materias()
    al, _ = a.persona("alumno", "Ana Paz", "1.º 1.ª")
    m = mats[("1.º 1.ª", "Historia")]
    c = a.cursos["1.º 1.ª"]
    _, mail_pre = b.persona("preceptor", "Pre B")
    _, mail_prof = b.persona("profesor", "Prof B")
    db, pre, prof = b.director, cliente(mail_pre), cliente(mail_prof)
    assert db.put(f"/api/materias/{m}/regla", json={"modo": "ultimo"}).status_code == 404
    assert db.delete(f"/api/materias/{m}").status_code == 404
    assert db.delete(f"/api/cursos/{c}").status_code == 404
    assert db.put(f"/api/usuarios/{al}", json={"activo": False}).status_code == 404
    assert db.post(f"/api/usuarios/{al}/codigo").status_code == 404
    assert db.post("/api/materias/asignar", json={"nombres": ["X"], "curso_ids": [c]}).status_code == 404
    assert db.post("/api/materias/profesor", json={"materia_ids": [m], "profesor_id": None}).status_code == 404
    assert db.get(f"/api/materias/{m}/alumnos").status_code == 404 and pre.get(f"/api/materias/{m}/alumnos").status_code == 404
    assert pre.get(f"/api/planillas/modelo/{c}").status_code == 404
    assert pre.post("/api/planillas", json={"curso_id": c, "periodo": "1C", "csv": "dni;Historia\n1;7"}).status_code == 404
    assert pre.put(f"/api/cursos/{c}/fijar").status_code == 404
    assert prof.get(f"/api/materias/{m}/temas").status_code == 404 and prof.put(f"/api/materias/{m}/notas", json={"periodo": "1C", "notas": {}}).status_code == 404
    assert db.get(f"/api/estadisticas?curso_id={c}").json()["alumnos"] == 0
    assert db.put("/api/usuarios/%d" % al, json={"curso_id": b.cursos["1.º 1.ª"]}).status_code == 404
    assert al not in [f["id"] for f in db.get("/api/usuarios").json()["filas"]]
    assert all(f["institucion"] is None or f["institucion"] == b.director.get("/api/yo").json()["inst"]["nombre"] for f in db.get("/api/auditoria").json()["filas"])


def test_el_director_no_tiene_calendario_de_evaluaciones(nueva_escuela):
    e = nueva_escuela()
    _, mail = e.persona("preceptor", "Pre")
    assert e.director.get("/api/calendario").status_code == 403 and cliente(mail).get("/api/calendario").status_code == 403
    _, mail = e.persona("profesor", "Prof")
    assert cliente(mail).get("/api/calendario").status_code == 200
