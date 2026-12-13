"""Importación masiva de PERSONAS (CSV/Excel) y activación de cuentas.

Esto NO es la planilla de notas: acá se cargan nombre, apellido, DNI, correo y curso. Las notas se cargan en «Planillas de notas».
"""
import base64, csv, hashlib, io, re, secrets, time
from openpyxl import Workbook, load_workbook
from textos import nombre_curso, norm, partes_curso, separar_cursos, solo_digitos

ROLES = {"alumnos": "alumno", "profesores": "profesor", "preceptores": "preceptor", "directivos": "admin"}

# (clave, título que ve la persona, obligatorio). Cada tipo muestra solamente sus campos.
CAMPOS = {
    "alumnos": [("nombre", "Nombre", 1), ("apellido", "Apellido", 1), ("dni", "DNI", 1),
                ("curso", "Curso (por ejemplo 1°1) o año y división", 1), ("correo", "Correo electrónico", 0)],
    "profesores": [("nombre", "Nombre", 1), ("apellido", "Apellido", 1), ("dni", "DNI", 1), ("materia", "Materia", 0),
                   ("curso", "Curso o cursos que dicta", 0), ("correo", "Correo electrónico", 0)],
    "preceptores": [("nombre", "Nombre", 1), ("apellido", "Apellido", 1), ("dni", "DNI", 1),
                    ("curso", "Curso de referencia", 0), ("correo", "Correo electrónico", 0)],
    "directivos": [("nombre", "Nombre", 1), ("apellido", "Apellido", 1), ("dni", "DNI", 1), ("correo", "Correo electrónico", 0)],
}
SINONIMOS = {
    "nombre": ("nombre", "nombres"), "apellido": ("apellido", "apellidos"),
    "completo": ("apellido y nombre", "apellidos y nombres", "apellido y nombres", "nombre y apellido", "nombres y apellidos",
                 "nombre completo", "alumno", "alumna", "estudiante", "docente", "profesor", "profesora", "preceptor", "preceptora"),
    "dni": ("dni", "documento", "numero de documento", "nro de documento", "nro documento", "n documento", "doc"),
    "correo": ("correo", "email", "mail", "e-mail", "e mail", "correo electronico", "direccion de correo"),
    "anio": ("ano", "anio"), "division": ("division", "div"),
    "curso": ("curso", "grado", "curso y division", "ano y division", "anio y division", "cursos"),
    "materia": ("materia", "materias", "asignatura", "espacio curricular"),
}


def codigo():
    return "".join(secrets.choice("ABCDEFGHJKMNOPQRSTUVWXYZ23456789") for _ in range(10))


def sha(t):
    return hashlib.sha256(t.encode()).hexdigest()


def _texto(v):
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return "" if v is None else str(v).strip().lstrip("=+@-").strip()  # evita fórmulas de Excel


def _detectar(fila):
    """Cuántas columnas de esta fila parecen encabezados conocidos."""
    return sum(1 for h in fila if any(norm(h) in s for s in SINONIMOS.values()))


def _delimitador(texto):
    """Elige entre «;», «,» y tabulación el que más se repite en las primeras líneas."""
    muestra = [l for l in texto.splitlines() if l.strip()][:6]
    cuentas = {d: sum(l.count(d) for l in muestra) for d in (";", ",", "\t")}
    return max(cuentas, key=cuentas.get) if any(cuentas.values()) else ","


def leer_filas(nombre, datos):
    """Todas las filas con contenido del archivo (Excel o CSV), como listas de textos."""
    crudo = base64.b64decode(datos, validate=True)
    if nombre.lower().endswith(".xlsx"):
        libro = load_workbook(io.BytesIO(crudo), read_only=True, data_only=True)
        filas = libro.worksheets[0].iter_rows(values_only=True)
    else:
        try:
            t = crudo.decode("utf-8-sig")
        except UnicodeDecodeError:
            t = crudo.decode("cp1252")
        filas = csv.reader(io.StringIO(t), delimiter=_delimitador(t))
    filas = [f for f in ([_texto(v) for v in fila] for fila in filas) if any(f)]
    if len(filas) < 2 or len(filas) > 3001:
        raise ValueError("Archivo vacío o demasiado grande")
    return filas


def fila_de_encabezados(filas):
    """Índice de la fila que tiene los títulos de las columnas (puede haber títulos del documento arriba)."""
    inicio = max(range(min(10, len(filas))), key=lambda i: (_detectar(filas[i]), -i))
    return inicio if _detectar(filas[inicio]) >= 2 else 0


def leer_tabla(nombre, datos):
    """Devuelve (encabezados, filas). Si arriba hay títulos («Listado 2026»), busca la fila de encabezados."""
    filas = leer_filas(nombre, datos)
    inicio = fila_de_encabezados(filas)
    return filas[inicio], filas[inicio + 1:]


PLANTILLAS = {
    "alumnos": (["Apellido", "Nombre", "DNI", "Curso", "Correo electrónico"],
                [["Ejemplo", "Ana", "99999991", "1°1", ""], ["Ejemplo", "Luis", "99999992", "1°2", ""]]),
    "profesores": (["Apellido", "Nombre", "DNI", "Materia", "Curso", "Correo electrónico"],
                   [["Ejemplo", "Laura", "99999981", "Matemática", "1°1, 1°2", ""]]),
    "preceptores": (["Apellido", "Nombre", "DNI", "Curso", "Correo electrónico"], [["Ejemplo", "Carla", "99999971", "", ""]]),
    "directivos": (["Apellido", "Nombre", "DNI", "Correo electrónico"], [["Ejemplo", "Marta", "99999961", ""]]),
}


def plantilla(tipo, formato="csv"):
    """Archivo de ejemplo con las columnas correctas. Las filas de ejemplo hay que borrarlas antes de importar."""
    cab, ejemplos = PLANTILLAS[tipo]
    if formato == "xlsx":
        libro = Workbook()
        hoja = libro.active
        hoja.append(cab)
        for f in ejemplos:
            hoja.append(f)
        for col in hoja.columns:
            hoja.column_dimensions[col[0].column_letter].width = 24
        buf = io.BytesIO()
        libro.save(buf)
        return buf.getvalue()
    salida = io.StringIO()
    w = csv.writer(salida, delimiter=";")
    w.writerow(cab)
    w.writerows(ejemplos)
    return ("\ufeff" + salida.getvalue()).encode("utf-8")


def _emitir(c, uid, correo, vence):
    k = codigo()
    c.execute("INSERT OR REPLACE INTO activaciones(usuario_id,codigo,vence,correo_esperado) VALUES(?,?,?,?)", (uid, sha(k), vence, correo))
    return k


def _mapeo_auto(cab):
    usado, mapeo = set(), {}
    for clave, sinonimos in SINONIMOS.items():
        for i, h in enumerate(cab):
            if i not in usado and norm(h) in sinonimos:
                mapeo[clave] = h
                usado.add(i)
                break
    return mapeo


def importar(c, inst, tipo, cab, filas, mapeo, confirmar, regenerar):
    rol, vence = ROLES[tipo], time.time() + 30 * 86400
    cfg = c.execute("SELECT dominio, exigir_dominio FROM instituciones WHERE id=?", (inst,)).fetchone()
    mapeo = {k: v for k, v in (mapeo or _mapeo_auto(cab)).items() if v and v in cab}
    idx = {k: cab.index(h) for k, h in mapeo.items()}
    campos = [k for k, _, _ in CAMPOS[tipo]]
    r = {"columnas": cab, "mapeo": mapeo, "campos": [{"clave": k, "titulo": t, "obligatorio": bool(o)} for k, t, o in CAMPOS[tipo]],
         "nuevos": 0, "existentes": 0, "cambian": 0, "asignaciones": 0, "errores": [], "avisos": [], "filas": [], "codigos": []}
    tiene_nombre = {"nombre", "apellido"} <= idx.keys() or "completo" in idx
    faltan = [t for k, t, o in CAMPOS[tipo] if o and k not in ("nombre", "apellido", "curso") and k not in idx]
    if not tiene_nombre:
        faltan.append("Nombre y apellido")
    if rol == "alumno" and "curso" not in idx and not {"anio", "division"} <= idx.keys():
        faltan.append("Curso (o año y división)")
    if faltan:
        r["errores"] = ["No encontré estas columnas en el archivo: " + ", ".join(faltan) + ". Elegilas en «Ajustar columnas»."]
        r["faltan"] = faltan
        return r
    cursos = {(x["anio"], x["division"]): x for x in c.execute("SELECT * FROM cursos WHERE inst_id=? AND anio IS NOT NULL", (inst,))}
    existentes = {solo_digitos(x["dni"]): x for x in c.execute("SELECT * FROM usuarios WHERE inst_id=? AND dni IS NOT NULL", (inst,))}
    vistos = {}
    pedir_curso = rol == "alumno"

    def celda(f, k):
        return f[idx[k]] if k in idx and idx[k] < len(f) else ""

    for n, f in enumerate(filas, 2):
        completo = celda(f, "completo")
        if "nombre" in idx or "apellido" in idx:
            nombre_, apellido = celda(f, "nombre"), celda(f, "apellido")
        elif "," in completo:
            apellido, nombre_ = [x.strip() for x in completo.split(",", 1)]
        else:
            nombre_, apellido = completo, ""
        dni_texto, mail = celda(f, "dni"), celda(f, "correo").lower()
        dni = solo_digitos(dni_texto)
        texto = celda(f, "curso") or f"{celda(f, 'anio')} {celda(f, 'division')}".strip()
        pedidos = separar_cursos(texto) if rol in ("profesor", "preceptor") else [texto] if texto else []
        resueltos, mal = [], None
        for p in pedidos:
            parte = partes_curso(p)
            k = cursos.get(parte) if parte else None
            if not k:
                mal = p
                break
            resueltos.append(k)
        u, error = existentes.get(dni), None
        if re.search(r"[^\d.\s]", dni_texto) or not re.fullmatch(r"\d{6,9}", dni):
            error = "el DNI falta o no es válido (tiene que tener entre 6 y 9 números, sin letras)"
        elif not (nombre_ or apellido):
            error = "falta el nombre o el apellido"
        elif mail and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", mail):
            error = "el correo no es válido"
        elif mail and cfg["exigir_dominio"] and cfg["dominio"] and not mail.endswith("@" + cfg["dominio"].lower().lstrip("@")):
            error = f"el correo debe terminar en @{cfg['dominio'].lstrip('@')}"
        elif pedir_curso and not texto:
            error = "falta el curso"
        elif mal:
            error = f"no existe el curso «{mal}» (creá primero los cursos en «Cursos y divisiones»)"
        elif rol == "profesor" and celda(f, "materia") and not resueltos:
            error = "indicá en qué curso dicta esa materia"
        elif dni in vistos and rol == "alumno":
            error = "DNI repetido en el archivo"
        elif u and u["rol"] != rol:
            error = f"ese DNI ya existe como {u['rol']}"
        curso_txt = ", ".join(k["nombre"] for k in resueltos)
        fila = {"fila": n, "nombre": f"{nombre_} {apellido}".strip(), "dni": dni_texto if error else dni, "curso": curso_txt, "correo": mail,
                "materia": celda(f, "materia") if rol == "profesor" else ""}
        if error:
            r["errores"].append(f"Fila {n}: {error}")
            r["filas"].append(fila | {"estado": "error", "motivo": error})
            continue
        estado, motivo = "nuevo", ""
        if dni not in vistos:
            uid, emitir = u["id"] if u else None, False
            if not u:
                r["nuevos"] += 1
                if confirmar:
                    uid = c.execute("INSERT INTO usuarios(inst_id,rol,nombre,email,clave,dni,curso_id) VALUES(?,?,?,?,'00:',?,?)",
                                    (inst, rol, f"{nombre_} {apellido}".strip(), f"sin-activar:{inst}:{dni}", dni,
                                     resueltos[0]["id"] if rol == "alumno" else None)).lastrowid
                    emitir = True
            else:
                estado = "existe"
                r["existentes"] += 1
                if rol == "alumno" and u["curso_id"] != resueltos[0]["id"]:
                    estado, motivo = "cambia", "pasa a este curso"
                    r["cambian"] += 1
                    r["avisos"].append(f"Fila {n}: {u['nombre']} cambia de curso (pasa a {curso_txt})")
                    if confirmar:
                        c.execute("UPDATE usuarios SET curso_id=? WHERE id=?", (resueltos[0]["id"], uid))
                else:
                    motivo = "ya estaba cargado, no se duplica"
                pend = c.execute("SELECT correo_esperado FROM activaciones WHERE usuario_id=?", (uid,)).fetchone()
                if pend and regenerar and confirmar:
                    emitir, mail = True, mail or pend[0]
            if emitir:
                r["codigos"].append([dni, apellido or nombre_, nombre_ if apellido else "", _emitir(c, uid, mail, vence), curso_txt])
            vistos[dni] = uid
        uid = vistos[dni]
        if rol == "preceptor" and confirmar and uid:
            for k in resueltos:
                c.execute("INSERT OR IGNORE INTO fijados VALUES(?,?)", (uid, k["id"]))
        if rol == "profesor" and celda(f, "materia"):
            materia = " ".join(celda(f, "materia").split())
            for k in resueltos:
                m = c.execute("SELECT profesor_id FROM materias WHERE curso_id=? AND nombre=?", (k["id"], materia)).fetchone()
                if m and m[0] not in (None, uid):
                    r["avisos"].append(f"Fila {n}: {materia} ({k['nombre']}) ya tiene otro profesor, no se cambia")
                    continue
                r["asignaciones"] += 1
                if confirmar:
                    c.execute("""INSERT INTO materias(inst_id,curso_id,nombre,profesor_id) VALUES(?,?,?,?)
                        ON CONFLICT(curso_id,nombre) DO UPDATE SET profesor_id=excluded.profesor_id""", (inst, k["id"], materia, uid))
                    c.execute("INSERT OR IGNORE INTO catalogo(inst_id,nombre) VALUES(?,?)", (inst, materia))
        r["filas"].append(fila | {"estado": estado, "motivo": motivo})
    r["filas"] = r["filas"][:500]
    return r


def activar(c, d, enviar, verificar_correo, hashear):
    """Activa una cuenta. Devuelve un mensaje, o None si los datos no coinciden.

    Dos caminos: con el código que entregó la escuela, o sin código si el correo figura en la lista de la escuela
    (en ese caso la verificación por correo es obligatoria y el código llega solo a ese correo).
    """
    ahora, mail, dni = time.time(), d.email.strip().lower(), solo_digitos(d.dni)
    cand = c.execute("""SELECT u.inst_id,u.fallos,u.bloqueado,a.* FROM usuarios u JOIN activaciones a ON a.usuario_id=u.id
        WHERE u.activo=1 AND REPLACE(u.dni,'.','')=?""", (dni,)).fetchall()
    vigente = lambda x: x["vence"] > ahora and x["bloqueado"] <= ahora
    con_codigo = bool((d.codigo or "").strip())
    if con_codigo:
        a = next((x for x in cand if x["codigo"] == sha(d.codigo.strip().upper()) and vigente(x) and x["correo_esperado"] in ("", mail)), None)
    else:
        a = next((x for x in cand if x["correo_esperado"] and x["correo_esperado"] == mail and vigente(x)), None)
    if a:
        dom = c.execute("SELECT dominio, exigir_dominio FROM instituciones WHERE id=?", (a["inst_id"],)).fetchone()
        if dom and dom["exigir_dominio"] and dom["dominio"] and not mail.endswith("@" + dom["dominio"].lower().lstrip("@")):
            raise ValueError("Tu correo tiene que terminar en @" + dom["dominio"].lstrip("@"))
    ok = a is not None
    if ok and d.codigo_correo:
        ok = a["correo_nuevo"] == mail and a["codigo_correo"] == sha(d.codigo_correo.strip().upper())
    if not ok and not con_codigo and not d.codigo_correo:
        return GENERICO  # sin código no se revela si el correo coincide o no
    if not ok:
        for x in cand:
            n = x["fallos"] + 1
            c.execute("UPDATE usuarios SET fallos=?, bloqueado=? WHERE id=?", (n % 5, ahora + 900 if n >= 5 else x["bloqueado"], x["usuario_id"]))
        return None
    if (verificar_correo or not con_codigo) and not d.codigo_correo:  # sin código, la verificación por correo es obligatoria
        if not (a["correo_nuevo"] == mail and ahora - (a["enviado"] or 0) < 60):  # un envío por minuto
            k = codigo()
            # En la escuela de demostración los correos son ficticios (.test) y no pueden recibir nada: el código se muestra en pantalla.
            es_demo = bool(c.execute("SELECT demo FROM instituciones WHERE id=?", (a["inst_id"],)).fetchone()[0]) and mail.endswith(".test")
            if not es_demo:
                enviar(mail, "Verificá tu correo", f"Tu código de verificación es {k}")
            c.execute("UPDATE activaciones SET correo_nuevo=?, codigo_correo=?, enviado=? WHERE usuario_id=?", (mail, sha(k), ahora, a["usuario_id"]))
            if es_demo:
                return f"Es una escuela de demostración y ese correo es ficticio, así que el código no se envía: es {k}. Escribilo para terminar."
        return GENERICO
    c.execute("BEGIN")
    c.execute("UPDATE usuarios SET email=?, clave=?, fallos=0, bloqueado=0 WHERE id=?", (mail, hashear(d.clave), a["usuario_id"]))
    c.execute("DELETE FROM activaciones WHERE usuario_id=?", (a["usuario_id"],))
    c.execute("INSERT INTO auditoria(inst_id,usuario_id,accion,detalle) VALUES(?,?,'activacion','cuenta activada')", (a["inst_id"], a["usuario_id"]))
    c.execute("COMMIT")
    return ACTIVADA


GENERICO = "Te enviamos un código por correo. Escribilo para terminar."
ACTIVADA = "Cuenta activada. Ya podés ingresar."
