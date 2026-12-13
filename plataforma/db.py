import hashlib, hmac, os, secrets, sqlite3
from textos import partes_curso

ESQUEMA = """
CREATE TABLE IF NOT EXISTS instituciones(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, periodos TEXT NOT NULL, minima REAL NOT NULL, modo TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cursos(id INTEGER PRIMARY KEY, inst_id INTEGER NOT NULL REFERENCES instituciones, nombre TEXT NOT NULL, UNIQUE(inst_id,nombre));
CREATE TABLE IF NOT EXISTS usuarios(id INTEGER PRIMARY KEY, inst_id INTEGER REFERENCES instituciones, curso_id INTEGER REFERENCES cursos,
 rol TEXT NOT NULL CHECK(rol IN ('owner','admin','profesor','preceptor','alumno')), nombre TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
 dni TEXT, clave TEXT NOT NULL, fallos INTEGER DEFAULT 0, bloqueado REAL DEFAULT 0, UNIQUE(inst_id,dni));
CREATE TABLE IF NOT EXISTS sesiones(token TEXT PRIMARY KEY, usuario_id INTEGER NOT NULL REFERENCES usuarios, expira REAL NOT NULL);
CREATE TABLE IF NOT EXISTS materias(id INTEGER PRIMARY KEY, inst_id INTEGER NOT NULL, curso_id INTEGER NOT NULL REFERENCES cursos,
 profesor_id INTEGER REFERENCES usuarios, nombre TEXT NOT NULL, modo TEXT, UNIQUE(curso_id,nombre));
CREATE TABLE IF NOT EXISTS notas(alumno_id INTEGER REFERENCES usuarios, materia_id INTEGER REFERENCES materias, periodo TEXT, nota REAL NOT NULL, PRIMARY KEY(alumno_id,materia_id,periodo));
CREATE TABLE IF NOT EXISTS planillas(curso_id INTEGER REFERENCES cursos, periodo TEXT, preceptor_id INTEGER, completa INTEGER, fecha TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(curso_id,periodo));
CREATE TABLE IF NOT EXISTS auditoria(id INTEGER PRIMARY KEY, inst_id INTEGER, usuario_id INTEGER, accion TEXT, detalle TEXT, fecha TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS plazos(inst_id INTEGER REFERENCES instituciones, periodo TEXT, limite TEXT NOT NULL, gracia INTEGER NOT NULL, cada INTEGER NOT NULL, PRIMARY KEY(inst_id,periodo));
CREATE TABLE IF NOT EXISTS fijados(usuario_id INTEGER REFERENCES usuarios, curso_id INTEGER REFERENCES cursos, PRIMARY KEY(usuario_id,curso_id));
CREATE TABLE IF NOT EXISTS avisos(id INTEGER PRIMARY KEY, usuario_id INTEGER REFERENCES usuarios, curso_id INTEGER, periodo TEXT, texto TEXT, fecha TEXT, leido INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS activaciones(usuario_id INTEGER PRIMARY KEY REFERENCES usuarios, codigo TEXT NOT NULL, vence REAL NOT NULL, correo_esperado TEXT NOT NULL, correo_nuevo TEXT, codigo_correo TEXT);
CREATE TABLE IF NOT EXISTS temas(id INTEGER PRIMARY KEY, materia_id INTEGER NOT NULL REFERENCES materias, titulo TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS materiales(id INTEGER PRIMARY KEY, tema_id INTEGER NOT NULL REFERENCES temas, titulo TEXT NOT NULL, url TEXT, archivo TEXT, datos BLOB);
CREATE TABLE IF NOT EXISTS recuperaciones(usuario_id INTEGER PRIMARY KEY REFERENCES usuarios, codigo TEXT NOT NULL, vence REAL NOT NULL, intentos INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS evaluaciones(id INTEGER PRIMARY KEY, materia_id INTEGER NOT NULL REFERENCES materias, fecha TEXT NOT NULL, hora TEXT NOT NULL, temas TEXT NOT NULL, aula TEXT, indicaciones TEXT);
CREATE TABLE IF NOT EXISTS consultas(id INTEGER PRIMARY KEY, materia_id INTEGER NOT NULL REFERENCES materias, alumno_id INTEGER NOT NULL REFERENCES usuarios,
 autor_id INTEGER NOT NULL REFERENCES usuarios, texto TEXT NOT NULL, fecha TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS catalogo(id INTEGER PRIMARY KEY, inst_id INTEGER NOT NULL REFERENCES instituciones, nombre TEXT NOT NULL COLLATE NOCASE, UNIQUE(inst_id,nombre));
CREATE TABLE IF NOT EXISTS errores(id INTEGER PRIMARY KEY, fecha TEXT DEFAULT CURRENT_TIMESTAMP, ruta TEXT, tipo TEXT);
"""

# Columnas que se agregaron después de la primera versión: así una base vieja se actualiza sola.
COLUMNAS = {
    "usuarios": [("activo", "INTEGER NOT NULL DEFAULT 1")],
    "instituciones": [("activa", "INTEGER NOT NULL DEFAULT 1"), ("demo", "INTEGER NOT NULL DEFAULT 0"),
                      ("anios", "INTEGER NOT NULL DEFAULT 6"), ("instancias", "TEXT NOT NULL DEFAULT 'DIC,FEB'"),
                      ("minima_rec", "REAL"), ("dominio", "TEXT"), ("exigir_dominio", "INTEGER NOT NULL DEFAULT 0"),
                      ("localidad", "TEXT"), ("provincia", "TEXT"), ("modalidad", "TEXT"), ("contacto", "TEXT"),
                      ("color", "TEXT"), ("logo", "BLOB"), ("logo_tipo", "TEXT"), ("cat_init", "INTEGER NOT NULL DEFAULT 0"),
                      ("creada", "TEXT")],
    "cursos": [("anio", "INTEGER"), ("division", "TEXT")],
    "activaciones": [("enviado", "REAL")],
    "notas": [("fuente", "TEXT NOT NULL DEFAULT 'planilla'"), ("cargado_por", "INTEGER"), ("fecha", "TEXT")],
}

_listas = set()


def _migrar(c):
    for tabla, cols in COLUMNAS.items():
        existentes = {r[1] for r in c.execute(f"PRAGMA table_info({tabla})")}
        for nombre, definicion in cols:
            if nombre not in existentes:
                c.execute(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {definicion}")
    # Cursos viejos: deducir año y división desde el nombre, sin pisar un curso que ya los tenga.
    usados = {(r[0], r[1], r[2]) for r in c.execute("SELECT inst_id,anio,division FROM cursos WHERE anio IS NOT NULL")}
    for r in c.execute("SELECT id,inst_id,nombre FROM cursos WHERE anio IS NULL").fetchall():
        p = partes_curso(r["nombre"])
        if p and (r["inst_id"], *p) not in usados:
            usados.add((r["inst_id"], *p))
            c.execute("UPDATE cursos SET anio=?, division=? WHERE id=?", (*p, r["id"]))
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_curso ON cursos(inst_id,anio,division)")
    c.execute("CREATE INDEX IF NOT EXISTS ix_notas_materia ON notas(materia_id)")
    c.execute("CREATE INDEX IF NOT EXISTS ix_usuarios_curso ON usuarios(curso_id)")


def conectar():
    ruta = os.getenv("DB_PATH", "escuela.db")
    c = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    if ruta not in _listas:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(ESQUEMA)
        _migrar(c)
        _listas.add(ruta)
    return c


def hashear(clave, sal=None):
    sal = sal or secrets.token_bytes(16)
    return sal.hex() + ":" + hashlib.scrypt(clave.encode(), salt=sal, n=2**14, r=8, p=1).hex()


def verificar(clave, guardado):
    return hmac.compare_digest(hashear(clave, bytes.fromhex(guardado.split(":")[0])), guardado)
