"""Escuela de demostración: datos 100 % ficticios para probar todos los roles sin cargar nada a mano.

Los correos terminan en .test (dominio reservado, no existe en internet) y los DNI empiezan con 999 (no son reales).
"""
import os, random, secrets, time
from datetime import timedelta
from avisos import hoy, revisar
from cursos import crear_cursos
from db import hashear
from estudio import estados
from importacion import _emitir
from materias import inicializar_catalogo

NOMBRE = "Escuela Demo (datos ficticios)"
MATERIAS = ["Matemática", "Lengua y Literatura", "Historia", "Biología"]

PERSONAL = [  # (rol, nombre, correo, materia que dicta)
    ("admin", "Marta Quiroga", "director@demo.test", None),
    ("admin", "Jorge Salinas", "vicedirector@demo.test", None),
    ("preceptor", "Carla Ríos", "preceptora@demo.test", None),
    ("preceptor", "Hernán Acosta", "preceptor2@demo.test", None),
    ("profesor", "Laura Gómez", "profesora@demo.test", "Matemática"),
    ("profesor", "Silvia Núñez", "profesora3@demo.test", "Lengua y Literatura"),
    ("profesor", "Martín Pérez", "profesor2@demo.test", "Historia"),
    ("profesor", "Diego Herrera", "profesor4@demo.test", "Biología"),
]
ALUMNOS = ["Ana Paz", "Juan Soto", "Lucía Vera", "Mateo Díaz", "Valentina Cruz", "Tomás Ibarra", "Sofía Molina", "Bruno Castro",
           "Camila Rojas", "Lautaro Ferreyra", "Martina Aguirre", "Facundo Sosa", "Julieta Benítez", "Nicolás Paredes",
           "Abril Medina", "Agustín Luna", "Emilia Cabrera", "Santiago Vega", "Renata Ponce", "Joaquín Mansilla"]
CORREOS_ALUMNOS = {0: "alumna.previa@demo.test", 1: "alumno.pendiente@demo.test", 2: "alumna.aprobada@demo.test", 3: "alumno.recuperando@demo.test"}
CURSOS_ALUMNOS = [0] * 8 + [1] * 6 + [2] * 6  # 1.º 1.ª, 1.º 2.ª y 2.º 1.ª

# Situaciones armadas a propósito (alumno → materia → período → nota). El resto aprueba todo.
ESCENARIOS = {
    0: {"Matemática": {"1C": 4, "2C": 5, "DIC": 3, "FEB": 2}},                          # agotó diciembre y febrero: previa
    1: {"Lengua y Literatura": {"1C": 7, "2C": 4}},                                      # pendiente
    3: {"Matemática": {"1C": 5, "2C": 4, "DIC": 5}},                                     # rindió diciembre y desaprobó: sigue pendiente
    4: {"Historia": {"1C": 3, "2C": 6, "DIC": 7}},                                       # recuperó en diciembre: aprobada
    5: {"Biología": {"1C": 7}},                                                          # falta la nota del 2.º cuatrimestre
    8: {"Matemática": {"1C": 3}, "Historia": {"1C": 4}},                                 # 1.º 2.ª: todavía no llegó la planilla del 2.º
    9: {"Lengua y Literatura": {"1C": 5}},
    14: {"Lengua y Literatura": {"1C": 3, "2C": 4, "DIC": 2, "FEB": 4}},                 # 2.º 1.ª: previa
    15: {"Biología": {"1C": 4, "2C": 5}},
}
SOLO_PRIMER_PERIODO = {1}  # curso (índice) cuya planilla del 2.º cuatrimestre todavía no se cargó


DESCRIPCIONES = {
    "alumna.previa@demo.test": "Matemática: previa (agotó diciembre y febrero)",
    "alumno.pendiente@demo.test": "Lengua y Literatura: pendiente de recuperación",
    "alumna.aprobada@demo.test": "Todo aprobado (no debe nada)",
    "alumno.recuperando@demo.test": "Matemática: rindió diciembre y desaprobó; puede rendir en febrero",
    "director@demo.test": "Ve todo: personas, cursos, materias, estadísticas y configuración",
    "preceptora@demo.test": "Carga planillas de notas; tiene fijados 1.º 1.ª y 1.º 2.ª",
    "profesora@demo.test": "Dicta Matemática en los tres cursos",
    "vicedirector@demo.test": "Segunda cuenta de dirección, para probar con dos directores",
    "preceptor2@demo.test": "Segundo preceptor, sin cursos fijados",
}
ORDEN_ROLES = {"admin": 0, "preceptor": 1, "profesor": 2, "alumno": 3}


def sugerir_clave():
    """Contraseña de prueba fácil de dictar: sin letras ni números que se confunden."""
    return "Demo-" + "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(8))


def cuentas(c, inst):
    """Cuentas ya activadas de la escuela de demostración (la contraseña no se guarda: es la que eligió el Owner)."""
    filas = []
    for r in c.execute("""SELECT u.rol, u.nombre, u.email, k.nombre curso,
            (SELECT GROUP_CONCAT(DISTINCT m.nombre) FROM materias m WHERE m.profesor_id=u.id) dicta FROM usuarios u
            LEFT JOIN cursos k ON k.id=u.curso_id WHERE u.inst_id=? AND u.email LIKE '%@demo.test' ORDER BY u.nombre""", (inst,)):
        detalle = DESCRIPCIONES.get(r["email"]) or (f"Dicta {r['dicta']} en los tres cursos" if r["dicta"] else r["curso"] or "")
        filas.append({"rol": r["rol"], "nombre": r["nombre"], "email": r["email"], "detalle": detalle, "curso": r["curso"] or "",
                      "destacada": r["rol"] != "alumno" or r["email"] in DESCRIPCIONES})
    return sorted(filas, key=lambda f: (ORDEN_ROLES.get(f["rol"], 9), f["email"]))


def sin_activar(c, inst):
    return [{"nombre": r["nombre"], "dni": r["dni"], "curso": r["curso"]} for r in c.execute(
        """SELECT u.nombre, u.dni, k.nombre curso FROM usuarios u LEFT JOIN cursos k ON k.id=u.curso_id
        WHERE u.inst_id=? AND u.email LIKE 'sin-activar:%' ORDER BY u.nombre""", (inst,))]


def cambiar_clave(c, inst, clave):
    c.execute("UPDATE usuarios SET clave=?, fallos=0, bloqueado=0 WHERE inst_id=? AND email LIKE '%@demo.test'", (hashear(clave), inst))
    c.execute("DELETE FROM sesiones WHERE usuario_id IN (SELECT id FROM usuarios WHERE inst_id=?)", (inst,))


def crear(c, clave):
    """Crea la escuela de demostración. Todas las cuentas usan la misma contraseña."""
    if c.execute("SELECT 1 FROM instituciones WHERE demo=1").fetchone():
        raise ValueError("Ya existe una escuela de demostración. Borrala antes de crear otra")
    h, azar, dia = hashear(clave), random.Random(2026), hoy()
    c.execute("BEGIN")
    inst = c.execute("""INSERT INTO instituciones(nombre,periodos,minima,modo,demo,anios,instancias,localidad,provincia,modalidad,creada,cat_init)
        VALUES(?,?,?,?,1,3,'DIC,FEB','Localidad de ejemplo','Provincia de ejemplo','Común',datetime('now'),0)""",
                     (NOMBRE, "1C,2C", 6, "todos")).lastrowid
    inicializar_catalogo(c, inst)
    crear_cursos(c, inst, [2, 1])
    cursos = [r[0] for r in c.execute("SELECT id FROM cursos WHERE inst_id=? ORDER BY anio, division", (inst,))]
    alta = lambda rol, nombre, mail, dni, curso=None: c.execute(
        "INSERT INTO usuarios(inst_id,rol,nombre,email,clave,dni,curso_id) VALUES(?,?,?,?,?,?,?)", (inst, rol, nombre, mail, h, dni, curso)).lastrowid
    personal = {}
    for n, (rol, nombre, mail, materia) in enumerate(PERSONAL, 1):
        personal[mail] = alta(rol, nombre, mail, f"9991000{n:02d}")
    preceptora = personal["preceptora@demo.test"]
    materias = {}
    for rol, nombre, mail, materia in PERSONAL:
        if materia:
            for k in cursos:
                materias[(k, materia)] = c.execute("INSERT INTO materias(inst_id,curso_id,nombre,profesor_id) VALUES(?,?,?,?)",
                                                   (inst, k, materia, personal[mail])).lastrowid
    alumnos = []
    for i, nombre in enumerate(ALUMNOS):
        mail = CORREOS_ALUMNOS.get(i, f"alumno{i + 1}@demo.test")
        alumnos.append(alta("alumno", nombre, mail, f"9990000{i + 1:02d}", cursos[CURSOS_ALUMNOS[i]]))
    # Notas: por defecto aprueban todo; los escenarios arman los casos para probar
    for i, a in enumerate(alumnos):
        k = CURSOS_ALUMNOS[i]
        for m in MATERIAS:
            notas = ESCENARIOS.get(i, {}).get(m) or {"1C": azar.randint(7, 10), "2C": azar.randint(7, 10)}
            if k in SOLO_PRIMER_PERIODO:
                notas = {p: v for p, v in notas.items() if p == "1C"}
            for periodo, nota in notas.items():
                c.execute("INSERT INTO notas(alumno_id,materia_id,periodo,nota,fuente,cargado_por,fecha) VALUES(?,?,?,?,'planilla',?,datetime('now'))",
                          (a, materias[(cursos[k], m)], periodo, nota, preceptora))
    for k, periodo, completa in [(0, "1C", 1), (1, "1C", 1), (2, "1C", 1), (0, "2C", 0), (2, "2C", 1), (0, "DIC", 1), (2, "DIC", 1), (0, "FEB", 1), (2, "FEB", 1)]:
        c.execute("INSERT INTO planillas(curso_id,periodo,preceptor_id,completa) VALUES(?,?,?,?)", (cursos[k], periodo, preceptora, completa))
        c.execute("INSERT INTO auditoria(inst_id,usuario_id,accion,detalle) VALUES(?,?,'planilla',?)", (inst, preceptora, f"curso={cursos[k]} {periodo} completa={bool(completa)}"))
    for k in cursos[:2]:
        c.execute("INSERT INTO fijados VALUES(?,?)", (preceptora, k))
    c.execute("INSERT INTO plazos VALUES(?,?,?,?,?)", (inst, "2C", str(dia - timedelta(days=10)), 0, 3))
    # Material, evaluación y consulta de ejemplo
    mate = materias[(cursos[0], "Matemática")]
    tema = c.execute("INSERT INTO temas(materia_id,titulo) VALUES(?,?)", (mate, "Ecuaciones de primer grado")).lastrowid
    apunte = ("Apunte de ejemplo (ficticio).\nUna ecuación de primer grado con una incógnita tiene la forma ax + b = c.\n"
              "Para resolverla se despeja x: x = (c - b) / a. Ejemplo: 2x + 3 = 11 entonces x = (11 - 3) / 2 = 4.\n").encode()
    c.execute("INSERT INTO materiales(tema_id,titulo,archivo,datos) VALUES(?,?,?,?)", (tema, "Apunte de ecuaciones", "apunte_ecuaciones.txt", apunte))
    c.execute("INSERT INTO materiales(tema_id,titulo,url) VALUES(?,?,?)", (tema, "Ecuación (material de ejemplo)", "https://es.wikipedia.org/wiki/Ecuaci%C3%B3n"))
    t2 = c.execute("INSERT INTO temas(materia_id,titulo) VALUES(?,?)", (materias[(cursos[0], "Lengua y Literatura")], "El texto narrativo")).lastrowid
    c.execute("INSERT INTO materiales(tema_id,titulo,url) VALUES(?,?,?)", (t2, "Texto narrativo (material de ejemplo)", "https://es.wikipedia.org/wiki/Narraci%C3%B3n"))
    c.execute("INSERT INTO evaluaciones(materia_id,fecha,hora,temas,aula,indicaciones) VALUES(?,?,?,?,?,?)",
              (mate, str(dia + timedelta(days=14)), "10:00", "Ecuaciones de primer grado", "Aula 12", "Traer calculadora y lápiz"))
    c.execute("INSERT INTO consultas(materia_id,alumno_id,autor_id,texto) VALUES(?,?,?,?)", (mate, alumnos[0], alumnos[0], "¿Entra la unidad de ecuaciones en la evaluación?"))
    c.execute("INSERT INTO consultas(materia_id,alumno_id,autor_id,texto) VALUES(?,?,?,?)", (mate, alumnos[0], personal["profesora@demo.test"], "Sí, entra completa."))
    # Avisos para quienes adeudan
    for (k, m), mid in materias.items():
        for a, e in estados(c, mid).items():
            if e in ("pendiente", "previa"):
                c.execute("INSERT INTO avisos(usuario_id,texto,fecha) VALUES(?,?,?)",
                          (a, f"{m} figura como {'materia previa' if e == 'previa' else 'pendiente de recuperación'}.", str(dia)))
    c.execute("INSERT INTO auditoria(inst_id,usuario_id,accion,detalle) VALUES(?,NULL,'demo','Se creó la escuela de demostración con datos ficticios')", (inst,))
    revisar(c, dia)
    # Dos alumnos sin activar para probar el registro (uno con correo cargado: no necesita código)
    prueba = []
    k11 = cursos[0]
    for nombre, dni, mail in [("Milagros Ortiz", "999000091", ""), ("Ezequiel Bravo", "999000092", "ezequiel@demo.test")]:
        u = c.execute("INSERT INTO usuarios(inst_id,rol,nombre,email,clave,dni,curso_id) VALUES(?,'alumno',?,?,'00:',?,?)",
                      (inst, nombre, f"sin-activar:{inst}:{dni}", dni, k11)).lastrowid
        cod = _emitir(c, u, mail, time.time() + 30 * 86400)
        prueba.append({"nombre": nombre, "dni": dni, "codigo": cod, "correo": mail})
    c.execute("COMMIT")
    return {"inst_id": inst, "cuentas": cuentas(c, inst), "registro_prueba": prueba}


def borrar(c, inst):
    """Borra por completo una escuela de demostración (nunca una real)."""
    if not c.execute("SELECT 1 FROM instituciones WHERE id=? AND demo=1", (inst,)).fetchone():
        raise ValueError("Esa institución no es de demostración")
    c.execute("BEGIN")
    q = lambda sql: c.execute(sql, (inst,))
    mats, cur, uids = "SELECT id FROM materias WHERE inst_id=?", "SELECT id FROM cursos WHERE inst_id=?", "SELECT id FROM usuarios WHERE inst_id=?"
    q(f"DELETE FROM consultas WHERE materia_id IN ({mats})")
    q(f"DELETE FROM evaluaciones WHERE materia_id IN ({mats})")
    q(f"DELETE FROM materiales WHERE tema_id IN (SELECT id FROM temas WHERE materia_id IN ({mats}))")
    q(f"DELETE FROM temas WHERE materia_id IN ({mats})")
    q(f"DELETE FROM notas WHERE materia_id IN ({mats})")
    q(f"DELETE FROM planillas WHERE curso_id IN ({cur})")
    q(f"DELETE FROM fijados WHERE curso_id IN ({cur})")
    for t in ("avisos", "activaciones", "recuperaciones", "sesiones"):
        q(f"DELETE FROM {t} WHERE usuario_id IN ({uids})")
    for sql in ("DELETE FROM auditoria WHERE inst_id=?", "DELETE FROM plazos WHERE inst_id=?", "DELETE FROM materias WHERE inst_id=?",
                "UPDATE usuarios SET curso_id=NULL WHERE inst_id=?", "DELETE FROM usuarios WHERE inst_id=?", "DELETE FROM cursos WHERE inst_id=?",
                "DELETE FROM catalogo WHERE inst_id=?", "DELETE FROM instituciones WHERE id=?"):
        q(sql)
    c.execute("COMMIT")


def semilla(c):
    """Solo para pruebas en el plan gratuito: si SEMILLA_DEMO=1 y DEMO_CLAVE tiene 12+ caracteres y la base está vacía,
    crea un Owner de prueba y la escuela de demostración cada vez que el servidor arranca."""
    clave = os.getenv("DEMO_CLAVE", "")
    if os.getenv("SEMILLA_DEMO") != "1" or len(clave) < 12 or c.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone():
        return None
    c.execute("INSERT INTO usuarios(inst_id,rol,nombre,email,clave) VALUES(NULL,'owner','Owner de prueba','owner@demo.test',?)", (hashear(clave),))
    return crear(c, clave)
