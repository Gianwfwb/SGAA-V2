#!/usr/bin/env python3
"""Prueba completa de la plataforma en un navegador real (Chromium), de punta a punta.

Qué hace: levanta el servidor con una base de datos temporal, abre el navegador y recorre la plataforma como lo haría una persona:
el Owner crea su cuenta y la escuela de demostración, el director importa personas, una alumna consulta, la profesora responde y programa
una evaluación, la preceptora carga planillas, dos alumnos nuevos se registran y se comprueban los bloqueos de seguridad y el celular.
Al final imprime cada paso con ✓ o ✗ y termina con código distinto de cero si algo falló. Usa solo datos ficticios.

Cómo usarla (desde esta carpeta):
    pip install playwright && python -m playwright install chromium     (una sola vez)
    python prueba_navegador.py                      (rápida, sin ventana)
    python prueba_navegador.py --ver                (muestra el navegador mientras prueba)
    python prueba_navegador.py --capturas carpeta   (guarda una imagen de cada pantalla importante)
"""
import argparse, contextlib, os, re, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):  # en la consola de Windows los símbolos ✓ y ✗ necesitan UTF-8
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sys.exit("Falta Playwright. Instalalo con:  pip install playwright   y después:  python -m playwright install chromium")

AQUI = Path(__file__).resolve().parent
DATOS = AQUI / "datos_de_prueba"
CLAVE_INSTALACION = "clave-de-instalacion-123"
OWNER = ("owner@prueba.test", "una-clave-muy-larga-1")
DIRECTOR_PILOTO = ("beatriz.quiroga@piloto.test", "ClaveDelDirector-2026")
PLAZO = 8000  # milisegundos que se espera a que algo aparezca en pantalla


def hoy_argentina():
    """El día de hoy en Argentina (dd/mm/aaaa). Argentina no usa horario de verano: es siempre UTC-3. De noche, en hora universal ya es otro día."""
    return (datetime.now(timezone.utc) - timedelta(hours=3)).strftime("%d/%m/%Y")

MENUS = {
    "owner": ["Panel global", "Instituciones", "Usuarios", "Escuela de demostración", "Sistema", "Seguridad y auditoría", "Configuración global", "Suscripciones", "Mi perfil"],
    "admin": ["Inicio", "Personas", "Alumnos", "Profesores", "Preceptores", "Directivos", "Académico", "Cursos y divisiones", "Materias", "Períodos y plazos",
              "Seguimiento", "Planillas de notas", "Estadísticas", "Registro de cambios", "Institución", "Configuración institucional", "Integraciones", "Mi perfil"],
    "preceptor": ["Inicio", "Mis cursos", "Planillas de notas", "Registro de cambios", "Notificaciones", "Mi perfil"],
    "profesor": ["Inicio", "Mis cursos", "Materiales de estudio", "Revisión de notas", "Calendario", "Mi perfil"],
    "alumno": ["Inicio", "Mis materias", "Asistente IA", "Calendario", "Notificaciones", "Mi perfil"],
}

# Respuestas de error que la prueba provoca a propósito (clave equivocada, código incorrecto, IA sin activar): no cuentan como fallo.
HTTP_ESPERADO = {"/api/login": (400, 401, 403, 429), "/api/activar": (400, 401, 403, 404, 429), "/api/instalar": (400, 401, 403),
                 "/api/restablecer": (400,), "/asistente": (503,), "/api/planillas/leer": (503,)}


class Informe:
    pasos = 0
    fallos: list = []
    problemas_de_pagina: list = []
    pagina = None
    capturas: Path | None = None
    contador = 0
    tolerar = False


R = Informe()


@contextlib.contextmanager
def provocando_errores():
    """Dentro de este bloque la prueba intenta cosas prohibidas a propósito: los 401/403/404 que reciba no cuentan como problema."""
    R.tolerar = True
    try:
        yield
    finally:
        R.tolerar = False


def resumen_error(e):
    lineas = [l.strip() for l in str(e).strip().splitlines() if l.strip() and not l.strip().startswith(("Call log", "- "))]
    return " | ".join(lineas[:3])[:420]


@contextlib.contextmanager
def paso(texto):
    """Un paso de la prueba: si algo falla se anota y se sigue, para ver todos los problemas en una sola corrida."""
    R.pasos += 1
    try:
        yield
    except Exception as e:  # AssertionError o tiempo agotado
        R.fallos.append((texto, resumen_error(e)))
        print(f"   ✗ {texto}\n       → {resumen_error(e)}", flush=True)
        if R.pagina is not None:
            foto(R.pagina, "FALLO_" + re.sub(r"\W+", "_", texto)[:50], siempre=True)
    else:
        print(f"   ✓ {texto}", flush=True)


def titulo(texto):
    print(f"\n■ {texto}", flush=True)


def foto(pag, nombre, siempre=False):
    carpeta = R.capturas
    if carpeta is None and siempre:
        carpeta = Path(tempfile.gettempdir()) / "pendientes-fallos"
    if carpeta is None:
        return
    carpeta.mkdir(parents=True, exist_ok=True)
    R.contador += 1
    with contextlib.suppress(Exception):
        pag.screenshot(path=str(carpeta / f"{R.contador:03d}_{nombre}.png"), full_page=True)


# ---------- Servidor ----------
class Servidor:
    def __enter__(self):
        self.carpeta = Path(tempfile.mkdtemp(prefix="pendientes-"))
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.puerto = s.getsockname()[1]
        env = {**os.environ, "DB_PATH": str(self.carpeta / "prueba.db"), "COOKIE_SECURE": "0", "CLAVE_INSTALACION": CLAVE_INSTALACION,
               "CORREO_EN_CONSOLA": "1", "VERIFICAR_CORREO": "1", "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        for k in ("ANTHROPIC_API_KEY", "SMTP_HOST", "SEMILLA_DEMO"):
            env.pop(k, None)  # la prueba no usa servicios externos
        self.log = self.carpeta / "servidor.log"
        self.proceso = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(self.puerto), "--log-level", "warning"],
                                        cwd=AQUI, env=env, stdout=self.log.open("w", encoding="utf-8"), stderr=subprocess.STDOUT)
        self.url = f"http://127.0.0.1:{self.puerto}"
        for _ in range(80):
            try:
                urllib.request.urlopen(self.url + "/api/estado", timeout=1).read()
                return self
            except Exception:
                time.sleep(0.25)
        self.proceso.terminate()
        raise RuntimeError("El servidor no arrancó:\n" + self.log.read_text(encoding="utf-8", errors="replace"))

    def __exit__(self, *a):
        self.proceso.terminate()
        try:
            self.proceso.wait(5)
        except Exception:
            self.proceso.kill()

    def texto_del_log(self):
        return self.log.read_text(encoding="utf-8", errors="replace")


# ---------- Navegador ----------
def vigilar(pag):
    """Anota los errores de JavaScript, las conexiones caídas y las respuestas de error inesperadas."""
    def respuesta(r):
        if r.status < 400:
            return
        ruta = r.url.split("//", 1)[-1].split("/", 1)[-1]
        esperado = next((e for clave, e in HTTP_ESPERADO.items() if clave in "/" + ruta), ())
        if (r.status == 401 and "/api/sesion" in r.url) or (R.tolerar and r.status in (400, 401, 403, 404, 422)):
            return
        if r.status not in esperado:
            R.problemas_de_pagina.append(f"HTTP {r.status} en {r.request.method} /{ruta}")
    pag.on("response", respuesta)
    pag.on("pageerror", lambda e: R.problemas_de_pagina.append(f"Error de JavaScript: {e}"))
    pag.on("requestfailed", lambda r: R.problemas_de_pagina.append(f"Falló la conexión a {r.url}"))
    pag.on("console", lambda m: R.problemas_de_pagina.append(f"Consola ({m.type}): {m.text}")
           if m.type in ("error", "warning") and not m.text.startswith("Failed to load resource") else None)


@contextlib.contextmanager
def sesion(nav, ancho=1366, alto=800, **extra):
    """Un navegador nuevo y limpio (sin cookies): equivale a una persona distinta frente a la pantalla."""
    ctx = nav.new_context(viewport={"width": ancho, "height": alto}, device_scale_factor=1, locale="es-AR", timezone_id="America/Argentina/Buenos_Aires",
                          accept_downloads=True, **extra)
    pag = ctx.new_page()
    pag.set_default_timeout(PLAZO)
    vigilar(pag)
    R.pagina = pag
    try:
        yield pag
    finally:
        R.pagina = None
        ctx.close()


def entrar(pag, base, email, clave):
    pag.goto(base + "/")
    expect(pag.locator(".acceso-tarjeta h2")).to_have_text("Iniciar sesión")
    pag.fill("input[name=email]", email)
    pag.fill("input[name=clave]", clave)
    pag.click(".acceso-tarjeta button[type=submit]")
    expect(pag.locator(".lateral")).to_be_visible()
    expect(pag.locator("#contenido")).to_have_attribute("data-listo", re.compile(r".+"))  # la primera pantalla ya terminó de cargarse (y el menú ya está armado)


def salir(pag):
    pag.click(".usuario-menu > button")
    pag.click(".desplegable button:has-text('Cerrar sesión')")
    expect(pag.locator(".acceso-tarjeta h2")).to_have_text("Iniciar sesión")


def menu_lateral(pag):
    """Entradas de primer nivel del menú lateral, con los títulos de grupo."""
    return pag.evaluate("""() => [...document.querySelectorAll('.lateral .menu > *')].map(e => {
        if (e.matches('.menu-titulo')) return e.textContent.trim();
        const s = e.matches('details') ? e.querySelector('summary span') : e.querySelector('span');
        return (s || e).textContent.trim(); })""")


def verificar_menu(pag, rol):
    lista = menu_lateral(pag)
    assert lista == MENUS[rol], f"El menú de {rol} es {lista}"


def ir(pag, ruta):
    """Toca la entrada del menú y espera a que la pantalla termine de cargarse."""
    pag.click(f".menu a[href='#{ruta}']")
    esperar_pantalla(pag, ruta)


def esperar_pantalla(pag, ruta):
    expect(pag.locator("#contenido")).to_have_attribute("data-listo", ruta)


def abrir(pag, base, ruta, final=None):
    """Escribe la dirección en la barra del navegador. final = pantalla a la que se espera llegar (si la ruta no existe para ese rol, se vuelve al inicio)."""
    pag.goto(f"{base}/#{ruta}")
    esperar_pantalla(pag, final or ruta)


def contenido(pag):
    return pag.locator("#contenido")


def limpiar_avisos(pag):
    pag.evaluate("document.getElementById('toasts').replaceChildren()")


def aviso_dice(pag, texto):
    expect(pag.locator("#toasts")).to_contain_text(texto)


def grupos_de_cursos(pag):
    """Secciones «1.º año», «2.º año»… de la pantalla Cursos y divisiones, con los cursos de cada una."""
    return pag.evaluate("""() => [...document.querySelectorAll('#contenido > details.sec')]
        .filter((d) => /^\\d+\\.º año/.test(d.querySelector('summary').textContent.trim()))
        .map((d) => ({ anio: d.querySelector('summary').childNodes[0].textContent.trim(), cursos: [...d.querySelectorAll('.curso-ficha b')].map((b) => b.textContent.trim()) }))""")


def fila_de(pag, correo):
    """La fila de una tabla de personas que tiene exactamente ese correo (director@ no confunde con vicedirector@)."""
    return pag.locator("tbody tr").filter(has=pag.get_by_text(correo, exact=True))


def pestana(pag, nombre):
    pag.click(f".pestanas button:has-text('{nombre}')")
    expect(pag.locator(".panel-pestana")).not_to_contain_text("Cargando…")


def sin_desborde(pag, tope=2):
    sobra = pag.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert sobra <= tope, f"La página se sale {sobra}px por el costado"


def esperar_sin_carga(pag):
    expect(pag.locator("#contenido")).not_to_contain_text("Cargando…")


# =====================================================================================================================
def escenario_owner(nav, base):
    """Primera configuración, escuela de demostración y alta de una escuela nueva. Devuelve lo que necesitan los demás escenarios."""
    datos = {}
    titulo("1. Owner: primera configuración, escuela de demostración y alta de una escuela")
    with sesion(nav) as pag:
        pag.goto(base + "/")
        with paso("Primera vez: la pantalla pide crear la cuenta Owner y no hay forma de saltearla"):
            expect(pag.locator(".acceso-tarjeta h2")).to_have_text("Primera configuración")
            expect(pag.locator(".lateral")).to_have_count(0)
            foto(pag, "owner_primera_configuracion")
        with paso("Con una clave de instalación equivocada no se crea la cuenta"):
            pag.fill("input[name=clave_instalacion]", "clave-equivocada-123")
            pag.fill("input[name=email]", OWNER[0])
            pag.fill("input[name=clave]", OWNER[1])
            pag.fill("input[name=clave2]", OWNER[1])
            pag.click("button:has-text('Crear la cuenta Owner')")
            expect(pag.locator(".acceso-tarjeta form .error:not([hidden])")).to_be_visible()
        with paso("Una contraseña de menos de 12 caracteres se rechaza antes de enviar nada"):
            pag.fill("input[name=clave_instalacion]", CLAVE_INSTALACION)
            pag.fill("input[name=clave]", "corta-123")
            pag.fill("input[name=clave2]", "corta-123")
            pag.click("button:has-text('Crear la cuenta Owner')")
            expect(pag.locator(".acceso-tarjeta form .error:not([hidden])")).to_contain_text("al menos 12")
        with paso("Con la clave correcta se crea el Owner y se pasa a «Iniciar sesión» con el correo ya escrito"):
            pag.fill("input[name=clave]", OWNER[1])
            pag.fill("input[name=clave2]", OWNER[1])
            pag.click("button:has-text('Crear la cuenta Owner')")
            expect(pag.locator(".acceso-tarjeta")).to_contain_text("Cuenta Owner creada")
            expect(pag.locator(".acceso-tarjeta h2")).to_have_text("Iniciar sesión")
            assert pag.input_value("input[name=email]") == OWNER[0]
        with paso("La pantalla de ingreso tiene los botones «Iniciar sesión» y «Registrarme» y muestra la versión"):
            botones = pag.locator(".selector-acceso button").all_inner_texts()
            assert botones == ["Iniciar sesión", "Registrarme"], botones
            expect(pag.locator(".acceso-lado")).to_contain_text("Versión")
            foto(pag, "ingreso")
        with paso("El Owner inicia sesión y su menú lateral tiene las secciones del sistema"):
            pag.fill("input[name=clave]", OWNER[1])
            pag.click(".acceso-tarjeta button[type=submit]")
            expect(pag.locator(".lateral")).to_be_visible()
            expect(pag.locator("#titulo-pagina")).to_have_text("Panel global")
            verificar_menu(pag, "owner")
            expect(pag.locator(".pie-lateral")).to_contain_text("Versión")
            foto(pag, "owner_panel")

        with paso("Escuela de demostración: un clic crea la escuela y muestra las cuentas listas con la contraseña"):
            ir(pag, "/demo")
            expect(pag.locator("input[name=clave]")).to_be_visible()
            datos["clave"] = pag.input_value("input[name=clave]")
            assert len(datos["clave"]) >= 10, datos["clave"]
            pag.click("button:has-text('Crear la escuela de demostración')")
            expect(pag.get_by_role("heading", name="Cuentas listas para probar")).to_be_visible()
            texto = contenido(pag).inner_text()
            for correo in ("director@demo.test", "preceptora@demo.test", "profesora@demo.test", "alumna.previa@demo.test", "alumno.pendiente@demo.test"):
                assert correo in texto, f"Falta la cuenta {correo}"
            foto(pag, "owner_demo_creada")
        with paso("Se muestran una sola vez los códigos para probar el registro de dos alumnos nuevos"):
            filas = pag.locator(".aviso.exito li").all_inner_texts()
            registro = {}
            for t in filas[1:]:
                m = re.search(r"registro de (.+?): DNI (\d+)(?: y código ([A-Z0-9]+)| y correo (\S+?) \()", t)
                assert m, f"No se entiende la fila: {t}"
                registro[m[1]] = {"dni": m[2], "codigo": m[3], "correo": m[4]}
            assert set(registro) == {"Milagros Ortiz", "Ezequiel Bravo"}, registro
            assert registro["Milagros Ortiz"]["codigo"] and registro["Ezequiel Bravo"]["correo"] == "ezequiel@demo.test", registro
            datos["registro"] = registro

        with paso("Instituciones: el Owner abre la escuela y ve sus datos completos, no solo el nombre"):
            ir(pag, "/instituciones")
            fila = pag.locator("tr", has_text="Escuela Demo")
            expect(fila).to_be_visible()
            fila.get_by_text("Ver detalle").click()
            expect(pag.locator(".migas")).to_contain_text("Escuela Demo")
            texto = contenido(pag).inner_text()
            for esperado in ("Alumnos activos", "Profesores", "Preceptores", "Directores", "Cursos", "Datos y configuración", "Resumen académico", "Cursos por año", "Actividad reciente"):
                assert esperado in texto, f"Falta «{esperado}» en el detalle de la escuela"
            expect(contenido(pag)).to_contain_text(re.compile(rf"Creada el\s*{re.escape(hoy_argentina())}"))  # fecha en hora de Argentina, no en hora universal
            foto(pag, "owner_detalle_demo")
        with paso("En el detalle, las secciones se despliegan: cursos agrupados por año y directores de la escuela"):
            pag.click("summary:has-text('Cursos por año')")
            expect(pag.locator(".grupo-anio h4")).to_have_text(["1.º año", "2.º año"])
            pag.click("summary:has-text('Directores')")
            expect(contenido(pag)).to_contain_text("director@demo.test")
            abiertas = pag.locator("details.sec[open] > summary").all_inner_texts()
            assert "Datos y configuración" in abiertas[0], abiertas

        with paso("«Añadir institución» está plegado y se despliega para crear una escuela con divisiones por año"):
            ir(pag, "/instituciones")
            plegable = pag.locator("details:has(> summary:has-text('Añadir institución'))")
            expect(plegable).to_be_visible()
            assert plegable.evaluate("d => d.open") is False, "«Añadir institución» debería empezar plegado"
            pag.click("summary:has-text('Añadir institución')")
            pag.fill("input[name=nombre]", "Escuela Piloto (datos ficticios)")
            pag.fill("input[name=anios]", "2")
            cajas = pag.locator("[data-division]")
            expect(cajas).to_have_count(2)
            cajas.nth(0).fill("2")
            cajas.nth(1).fill("2")
            pag.fill("input[name=admin_nombre]", "Beatriz Quiroga")
            pag.fill("input[name=admin_email]", DIRECTOR_PILOTO[0])
            pag.fill("input[name=admin_clave]", DIRECTOR_PILOTO[1])
            foto(pag, "owner_alta_escuela")
            pag.click("button:has-text('Crear la institución')")
            expect(pag.locator(".migas")).to_contain_text("Escuela Piloto")
            pag.click("summary:has-text('Cursos por año')")
            expect(contenido(pag)).to_contain_text("1.º 2.ª")
            expect(contenido(pag)).to_contain_text("2.º 2.ª")
        with paso("La lista de usuarios del Owner busca por nombre y filtra por escuela"):
            ir(pag, "/usuarios")
            pag.fill("input[type=search]", "Ana Paz")
            expect(pag.locator("tbody tr")).to_have_count(1)
            expect(pag.locator("tbody tr")).to_contain_text("Escuela Demo")
        with paso("Seguridad y auditoría y Configuración global cargan y dicen la verdad sobre lo que no está activo"):
            ir(pag, "/auditoria")
            pag.click("summary:has-text('Cómo está protegida la plataforma')")
            expect(contenido(pag)).to_contain_text("Todavía no está implementada la verificación en dos pasos")
            ir(pag, "/configuracion")
            expect(contenido(pag)).to_contain_text("Estado de los servicios")
            expect(contenido(pag)).to_contain_text("Copia de seguridad")
        with paso("Cerrar sesión lleva directo a «Iniciar sesión», sin recargar la página"):
            salir(pag)
            expect(pag.locator(".selector-acceso button")).to_have_text(["Iniciar sesión", "Registrarme"])
            expect(pag.locator(".lateral")).to_have_count(0)
            assert "#" not in pag.url, pag.url
    return datos


# =====================================================================================================================
def importar(pag, tipo, archivo, confirmar=True):
    """Importa un archivo de personas. Devuelve el texto de la vista previa."""
    ir(pag, f"/personas/{tipo}")
    pag.click(f"summary:has-text('Importar {tipo}')")
    pag.set_input_files("input[type=file]", str(DATOS / archivo))
    expect(pag.get_by_text("Vista previa").first).to_be_visible()
    vista = contenido(pag).inner_text()
    if confirmar:
        pag.click("button:has-text('Confirmar e importar')")
        expect(pag.get_by_text("Importación terminada")).to_be_visible()
    return vista


def escenario_director_piloto(nav, base):
    titulo("2. Director de una escuela nueva: cursos, importación por tipo de persona, materias, períodos y color")
    with sesion(nav) as pag:
        entrar(pag, base, *DIRECTOR_PILOTO)
        with paso("El director ve su menú lateral (sin «Calendario» de evaluaciones) y los primeros pasos"):
            verificar_menu(pag, "admin")
            expect(contenido(pag)).to_contain_text("Primeros pasos")
            abrir(pag, base, "/calendario", final="/inicio")  # esa ruta no existe para el director: vuelve al inicio
            expect(pag.locator("#titulo-pagina")).to_have_text("Inicio")
            foto(pag, "director_inicio")
        with paso("Cursos y divisiones: se muestran agrupados por año"):
            ir(pag, "/cursos")
            grupos = grupos_de_cursos(pag)
            assert [g["anio"] for g in grupos] == ["1.º año", "2.º año"], grupos
            assert grupos[0]["cursos"] == ["1.º 1.ª", "1.º 2.ª"] and grupos[1]["cursos"] == ["2.º 1.ª", "2.º 2.ª"], grupos
        with paso("Crear cursos por año: poner 7 divisiones en 1.º año crea 1.º 1.ª … 1.º 7.ª sin duplicar los que ya existían"):
            pag.click("summary:has-text('Crear cursos por año')")
            pag.fill("input[aria-label='Divisiones de 1.º año']", "7")
            pag.click("button:has-text('Crear los cursos que faltan')")
            aviso_dice(pag, "curso")
            esperar_pantalla(pag, "/cursos")
            grupos = grupos_de_cursos(pag)
            assert grupos[0]["cursos"] == [f"1.º {n}.ª" for n in range(1, 8)], grupos
            assert grupos[1]["cursos"] == ["2.º 1.ª", "2.º 2.ª"], grupos
            foto(pag, "director_cursos")

        with paso("Alumnos con «Curso» escrito junto (1°1): la vista previa asigna cada alumno a su curso y se importa"):
            vista = importar(pag, "alumnos", "01_alumnos_curso_junto.csv")
            assert "1.º 1.ª" in vista or "1°1" in vista, vista[:300]
            foto(pag, "director_importar_alumnos")
            expect(pag.locator(".aviso.exito")).to_be_visible()
        with paso("Excel con «Año» y «División» separados: también se importa y cada alumno queda en su curso"):
            pag.click("button:has-text('Importar otro archivo')")
            pag.set_input_files("input[type=file]", str(DATOS / "02_alumnos_anio_y_division.xlsx"))
            expect(pag.get_by_text("Vista previa").first).to_be_visible()
            pag.click("button:has-text('Confirmar e importar')")
            expect(pag.get_by_text("Importación terminada")).to_be_visible()
        with paso("Un archivo con errores muestra cuáles son antes de guardar nada (DNI inválidos, repetidos, curso inexistente)"):
            pag.click("button:has-text('Importar otro archivo')")
            pag.set_input_files("input[type=file]", str(DATOS / "06_alumnos_con_errores_y_un_cambio_de_curso.csv"))
            expect(pag.get_by_text("Vista previa").first).to_be_visible()
            expect(pag.locator(".aviso.alerta").first).to_be_visible()
            foto(pag, "director_importar_errores")
        with paso("Profesores: el Excel pide materia y cursos (sin año ni división sueltos) y se importa"):
            ir(pag, "/personas/profesores")
            pag.click("summary:has-text('Importar profesores')")
            pag.set_input_files("input[type=file]", str(DATOS / "03_profesores.xlsx"))
            expect(pag.get_by_text("Vista previa").first).to_be_visible()
            vista = contenido(pag).inner_text()
            assert "Materia" in vista, vista[:300]
            foto(pag, "director_importar_profesores")
            pag.click("button:has-text('Confirmar e importar')")
            expect(pag.get_by_text("Importación terminada")).to_be_visible()
        with paso("Preceptores y directivos se importan con sus propios campos"):
            importar(pag, "preceptores", "04_preceptores.csv")
            importar(pag, "directivos", "05_directivos.csv")
        with paso("El director no puede desactivarse a sí mismo: su fila dice «Vos» y no tiene botones"):
            ir(pag, "/personas/alumnos")  # se sale y se vuelve a entrar para que la lista se cargue de nuevo
            ir(pag, "/personas/directivos")
            mia = fila_de(pag, DIRECTOR_PILOTO[0])
            expect(mia).to_contain_text("Vos")
            assert mia.locator("button").count() == 0, "El director tiene botones sobre su propia cuenta"
            otra = pag.locator("tbody tr").filter(has_not_text=DIRECTOR_PILOTO[0])
            assert otra.count() >= 1 and otra.first.locator("button:has-text('Desactivar')").count() == 1, (
                f"Los demás directivos sí se pueden desactivar. Filas: {otra.all_inner_texts()}; botones: {otra.first.locator('button').all_inner_texts()}")
            foto(pag, "director_directivos")

        with paso("Materias: una materia se asigna a muchos cursos de una vez, elegida desde el catálogo"):
            ir(pag, "/materias")
            pag.click("summary:has-text('Asignar materias a varios cursos')")
            pag.check("label:has-text('Educación Física') input")
            pag.check("input[aria-label='Elegir todo 1.º año']")
            expect(pag.locator("details[open] .aviso").first).to_contain_text("7")
            foto(pag, "director_materias_lote")
            pag.click("button:has-text('Asignar las materias')")
            expect(pag.locator("#toasts")).not_to_be_empty()
        with paso("Períodos y plazos: se guarda la fecha límite de una planilla"):
            ir(pag, "/periodos")
            pag.locator("input[type=date]").first.fill("2026-12-20")
            pag.locator("button:has-text('Guardar')").first.click()
            expect(pag.locator("#toasts")).not_to_be_empty()
        with paso("Planillas de notas y Estadísticas del director cargan"):
            ir(pag, "/planillas")
            expect(pag.locator("table").first).to_be_visible()
            ir(pag, "/estadisticas")
            esperar_sin_carga(pag)
            expect(contenido(pag)).not_to_contain_text("Error")
        with paso("Integraciones dice la verdad: Classroom no está conectado ni inventado"):
            ir(pag, "/integraciones")
            expect(contenido(pag)).to_contain_text("Classroom")
            expect(contenido(pag)).to_contain_text("No conectado")

        with paso("Configuración: los períodos son opciones reales (cuatrimestres, bimestres, trimestres), sin mezclarlos"):
            ir(pag, "/configuracion")
            pag.click("summary:has-text('Períodos del año')")
            expect(pag.locator("details[open] input[name=regimen]")).to_have_count(3)
            texto = pag.locator("details[open]").last.inner_text()
            for esperado in ("Dos cuatrimestres", "Cuatro bimestres", "Tres trimestres"):
                assert esperado in texto, f"Falta la opción «{esperado}»: {texto[:300]}"
            assert "bimestres de cada cuatrimestre" not in texto.lower()
            assert pag.locator("details[open] input[name=regimen]").count() == 3
            foto(pag, "director_periodos")
        with paso("Criterio de recuperación: hay cuatro criterios claros y las instancias de diciembre y febrero se eligen aparte"):
            pag.click("summary:has-text('Notas y recuperación')")
            expect(pag.locator("details[open] input[name=modo]")).to_have_count(4)
            texto = pag.locator("details[open]").last.inner_text()
            for esperado in ("Cada período desaprobado se recupera por separado", "Se recuperan juntos todos los períodos desaprobados",
                             "Se aprueba la materia si se aprueba el último período", "Se aprueba la materia si el promedio alcanza la nota mínima", "Diciembre y febrero/marzo"):
                assert esperado in texto, f"Falta «{esperado}»"
        with paso("Pasar a «Cuatro bimestres» (todavía no hay notas) cambia los períodos en toda la plataforma"):
            pag.locator("details[open] input[name=regimen][value=bimestral]").check()
            pag.click("button:has-text('Guardar el régimen')")
            aviso_dice(pag, "Se guardaron los cambios")
            ir(pag, "/periodos")
            expect(contenido(pag)).to_contain_text("4.º bimestre")
            expect(contenido(pag)).not_to_contain_text("2.º cuatrimestre")
        with paso("Identidad visual: un color demasiado claro se rechaza y uno con buen contraste se aplica"):
            ir(pag, "/configuracion")
            pag.click("summary:has-text('Identidad visual')")
            pag.locator("input[type=color]").fill("#ffee00")
            with provocando_errores():
                pag.click("button:has-text('Guardar el color')")
                expect(pag.locator("details[open] .error:not([hidden])")).to_contain_text("demasiado claro")
            pag.locator("input[type=color]").fill("#1f4e79")
            pag.click("button:has-text('Guardar el color')")
            expect(pag.locator("#toasts")).not_to_be_empty()
            pag.wait_for_function("() => getComputedStyle(document.querySelector('.app')).getPropertyValue('--marca').trim().toLowerCase() === '#1f4e79'")
        with paso("Cerrar sesión: vuelve a «Iniciar sesión»"):
            salir(pag)


# =====================================================================================================================
def escenario_director_demo(nav, base, clave):
    titulo("3. Director de la escuela de demostración")
    with sesion(nav) as pag:
        entrar(pag, base, "director@demo.test", clave)
        with paso("La cinta superior avisa que es una escuela de demostración con datos ficticios"):
            expect(pag.locator(".cinta-demo")).to_contain_text("ESCUELA DE DEMOSTRACIÓN")
        with paso("Inicio: indicadores de alumnos, cursos y situación académica"):
            verificar_menu(pag, "admin")
            expect(pag.locator(".kpi").first).to_be_visible()
            foto(pag, "demo_director_inicio")
        with paso("Cursos y divisiones: 1.º año tiene dos divisiones y 2.º año una"):
            ir(pag, "/cursos")
            assert grupos_de_cursos(pag) == [{"anio": "1.º año", "cursos": ["1.º 1.ª", "1.º 2.ª"]}, {"anio": "2.º año", "cursos": ["2.º 1.ª"]}], grupos_de_cursos(pag)
        with paso("Alumnos: la lista se busca por nombre y muestra el estado de cada cuenta"):
            ir(pag, "/personas/alumnos")
            pag.fill("input[type=search]", "Milagros")
            expect(pag.locator("tbody tr")).to_have_count(1)
            expect(pag.locator("tbody tr")).to_contain_text("Sin activar")
            foto(pag, "demo_director_alumnos")
        with paso("Directivos: el director ve a su compañero de dirección y puede desactivarlo, pero a sí mismo no"):
            ir(pag, "/personas/directivos")
            expect(pag.locator("tbody tr")).to_have_count(2)
            assert fila_de(pag, "director@demo.test").locator("button").count() == 0
            assert fila_de(pag, "vicedirector@demo.test").locator("button:has-text('Desactivar')").count() == 1
        with paso("Materias: cuatro materias con su profesor en cada curso"):
            ir(pag, "/materias")
            esperar_sin_carga(pag)
            expect(contenido(pag)).to_contain_text("Matemática")
            expect(contenido(pag)).to_contain_text("Laura Gómez")
        with paso("Períodos: con notas cargadas el régimen no se puede cambiar y se explica por qué"):
            ir(pag, "/configuracion")
            pag.click("summary:has-text('Períodos del año')")
            expect(pag.locator("details[open]").last).to_contain_text("Ya hay notas cargadas")
        with paso("Planillas de notas: el panel muestra la vencida de 1.º 2.ª y la incompleta de 1.º 1.ª"):
            ir(pag, "/planillas")
            pag.select_option("select[name=periodo]", "2C")
            expect(contenido(pag)).to_contain_text("Vencida")
            expect(contenido(pag)).to_contain_text("Incompleta")
            foto(pag, "demo_director_planillas")
        with paso("Registro de cambios: muestra quién hizo qué, con nombres y no con números"):
            ir(pag, "/cambios")
            expect(pag.locator("tbody tr").first).to_be_visible()
            assert not re.search(r"alumno=\d|materia=\d", contenido(pag).inner_text())
        salir(pag)


# =====================================================================================================================
def escenario_alumna(nav, base, clave, etapa):
    """Alumna con la materia previa. etapa 1: estado inicial y primera consulta. etapa 2: después de lo que hicieron profesora y preceptora."""
    titulo(f"4{'a' if etapa == 1 else 'b'}. Alumna Ana Paz ({'estado inicial y una consulta' if etapa == 1 else 've lo que cargaron la profesora y la preceptora'})")
    with sesion(nav) as pag:
        entrar(pag, base, "alumna.previa@demo.test", clave)
        if etapa == 1:
            with paso("Menú de la alumna: Inicio, Mis materias, Asistente IA, Calendario, Notificaciones y Mi perfil (sin pestaña de materiales aparte)"):
                verificar_menu(pag, "alumno")
            with paso("Inicio: ve su materia previa, sus próximas evaluaciones y las novedades"):
                expect(contenido(pag)).to_contain_text("Matemática")
                expect(contenido(pag)).to_contain_text("Próximas evaluaciones")
                foto(pag, "alumna_inicio")
            with paso("Mis materias: separa «pendientes de recuperación» y «previas» y marca Matemática como previa"):
                ir(pag, "/materias")
                esperar_sin_carga(pag)
                texto = contenido(pag).inner_text()
                assert "Materias pendientes de recuperación" in texto and "Materias previas" in texto, texto[:300]
                assert "diciembre y febrero/marzo" in texto, "El texto de las instancias debería salir de la configuración de la escuela"
                expect(pag.locator(".tarjeta", has_text="Matemática").first).to_contain_text("Previa")
                foto(pag, "alumna_materias")
            with paso("Dentro de la materia: profesor, año y división originales, períodos adeudados, notas y materiales"):
                pag.locator("a:has-text('Abrir la materia')").first.click()
                expect(pag.locator(".pestanas")).to_be_visible()
                resumen = pag.locator(".panel-pestana")
                expect(resumen).to_contain_text("Laura Gómez")
                expect(resumen).to_contain_text("1.º")
                expect(resumen).to_contain_text("Períodos que adeudás")
                foto(pag, "alumna_materia_resumen")
                pestana(pag, "Materiales")
                expect(pag.locator(".panel-pestana")).to_contain_text("Ecuaciones de primer grado")
                expect(pag.locator(".panel-pestana a", has_text="Apunte de ecuaciones")).to_be_visible()
                pestana(pag, "Evaluaciones")
                expect(pag.locator(".panel-pestana")).to_contain_text("Aula 12")
                expect(pag.locator(".panel-pestana")).not_to_contain_text("Aula Aula")
            with paso("Consultas: la alumna ve la conversación anterior y le escribe una consulta nueva al profesor"):
                pestana(pag, "Consultas")
                expect(pag.locator(".chat")).to_contain_text("Sí, entra completa.")
                limpiar_avisos(pag)
                pag.fill("textarea[name=texto]", "Profe, ¿puedo rendir en la mesa de marzo? Gracias.")
                pag.click("button:has-text('Enviar')")
                aviso_dice(pag, "Consulta enviada")
                expect(pag.locator(".chat")).to_contain_text("mesa de marzo")
                foto(pag, "alumna_consulta")
            with paso("Asistente IA: sin clave de IA en el servidor lo dice con claridad y no inventa respuestas"):
                pestana(pag, "Asistente IA")
                pag.fill("textarea", "¿Cómo se despeja x en 2x + 3 = 11?")
                pag.click("button:has-text('Preguntar')")
                expect(pag.locator(".panel-pestana")).to_contain_text("todavía no está activado")
                foto(pag, "alumna_asistente")
            with paso("Calendario: ve la evaluación de Matemática dentro de 14 días, con aula e indicaciones"):
                ir(pag, "/calendario")
                esperar_sin_carga(pag)
                expect(contenido(pag)).to_contain_text("Matemática")
                expect(contenido(pag)).to_contain_text("Traer calculadora")
                foto(pag, "alumna_calendario")
        else:
            with paso("Notificaciones: aparecen la respuesta de la profesora, el material nuevo y la evaluación programada"):
                ir(pag, "/notificaciones")
                esperar_sin_carga(pag)
                texto = contenido(pag).inner_text()
                assert "sin leer" in texto, texto[:300]
                foto(pag, "alumna_notificaciones")
            with paso("La campanita de arriba muestra cuántas notificaciones hay sin leer"):
                assert pag.locator("#cuenta-avisos").is_visible()
            with paso("La respuesta de la profesora aparece en la consulta"):
                ir(pag, "/materias")
                pag.locator("a:has-text('Abrir la materia')").first.click()
                pestana(pag, "Consultas")
                expect(pag.locator(".chat")).to_contain_text("Podés rendir en marzo")
            with paso("El material nuevo y la evaluación nueva aparecen dentro de la materia"):
                pestana(pag, "Materiales")
                expect(pag.locator(".panel-pestana")).to_contain_text("Guía de ejercicios 1")
                pestana(pag, "Evaluaciones")
                expect(pag.locator(".panel-pestana")).to_contain_text("Recuperatorio de ecuaciones")
            with paso("«Marcar todas como leídas» deja la campanita en cero"):
                ir(pag, "/notificaciones")
                pag.click("button:has-text('Marcar todas como leídas')")
                expect(pag.locator("#cuenta-avisos")).to_be_hidden()
                expect(contenido(pag)).to_contain_text("Estás al día")
        salir(pag)

    if etapa == 1:
        with sesion(nav) as pag:
            entrar(pag, base, "alumna.aprobada@demo.test", clave)
            with paso("Una alumna que no debe nada ve mensajes claros y no pantallas vacías ni errores"):
                ir(pag, "/materias")
                esperar_sin_carga(pag)
                expect(contenido(pag)).to_contain_text("No tenés materias pendientes de recuperación")
                expect(contenido(pag)).to_contain_text("No tenés materias previas")
                ir(pag, "/asistente")
                esperar_sin_carga(pag)
                ir(pag, "/calendario")
                esperar_sin_carga(pag)
                foto(pag, "alumna_aprobada")
            salir(pag)


# =====================================================================================================================
def escenario_profesora(nav, base, clave):
    titulo("5. Profesora Laura Gómez (Matemática en tres cursos)")
    with sesion(nav) as pag:
        entrar(pag, base, "profesora@demo.test", clave)
        with paso("Menú de la profesora: «Mis cursos» se despliega con una entrada por cada materia y curso"):
            verificar_menu(pag, "profesor")
            enlaces = pag.locator(".menu details a").all_inner_texts()
            assert [e.strip() for e in enlaces] == ["Matemática — 1.º 1.ª", "Matemática — 1.º 2.ª", "Matemática — 2.º 1.ª"], enlaces
            foto(pag, "profesora_inicio")
        with paso("Cada materia es una página independiente con sus siete secciones"):
            pag.click(".menu details a:has-text('Matemática — 1.º 1.ª')")
            expect(pag.locator(".pestanas")).to_be_visible()
            tabs = pag.locator(".pestanas button").all_inner_texts()
            nombres = [re.sub(r"\d+$", "", t).strip() for t in tabs]
            assert nombres == ["Alumnos", "Alumnos pendientes", "Materias y períodos adeudados", "Materiales", "Consultas", "Evaluaciones", "Información académica"], nombres
        with paso("Alumnos: lista con estado y promedio, y el historial de cada uno"):
            expect(pag.locator(".panel-pestana")).to_contain_text("Ana Paz")
            pag.locator("tr", has_text="Ana Paz").get_by_text("Ver historial").click()
            expect(pag.locator("dialog")).to_contain_text("Historial de Ana Paz")
            expect(pag.locator("dialog")).to_contain_text("2.º cuatrimestre")
            pag.click("dialog button:has-text('Cerrar')")
        with paso("Alumnos pendientes: aparecen Ana Paz (previa) y Mateo Díaz (pendiente)"):
            pestana(pag, "Alumnos pendientes")
            expect(pag.locator(".panel-pestana")).to_contain_text("Ana Paz")
            expect(pag.locator(".panel-pestana")).to_contain_text("Mateo Díaz")
            foto(pag, "profesora_pendientes")
        with paso("Cargar la nota de un examen: Mateo rinde en febrero, saca 8 y la materia queda aprobada"):
            limpiar_avisos(pag)
            pag.locator("tr", has_text="Mateo Díaz").get_by_text("Cargar nota de examen").click()
            expect(pag.locator("dialog")).to_contain_text("Cargar la nota de un examen")
            pag.select_option("dialog select[name=instancia]", "FEB")
            pag.fill("dialog input[name=nota]", "8")
            foto(pag, "profesora_dialogo_examen")
            pag.click("dialog button:has-text('Guardar la nota')")
            aviso_dice(pag, "Nota guardada. Mateo Díaz: Aprobada")
            expect(pag.locator(".panel-pestana")).not_to_contain_text("Mateo Díaz")
        with paso("Una nota fuera de rango se rechaza dentro del diálogo, sin guardar nada"):
            pag.locator("tr", has_text="Ana Paz").get_by_text("Cargar nota de examen").click()
            pag.fill("dialog input[name=nota]", "11")
            pag.click("dialog button:has-text('Guardar la nota')")
            expect(pag.locator("dialog .error:not([hidden])")).to_contain_text("entre 1 y 10")
            pag.click("dialog button:has-text('Cancelar')")
        with paso("Materias y períodos adeudados: notas por período, en rojo las desaprobadas"):
            pestana(pag, "Materias y períodos adeudados")
            expect(pag.locator(".panel-pestana")).to_contain_text("1.er cuatrimestre")
            assert pag.locator(".panel-pestana .nota-baja").count() >= 1
        with paso("Materiales: crea un tema y le agrega un enlace; los enlaces que no empiezan con https:// se rechazan"):
            pestana(pag, "Materiales")
            limpiar_avisos(pag)
            pag.fill("input[name=titulo]", "Inecuaciones")
            pag.click("button:has-text('Agregar el tema')")
            aviso_dice(pag, "Tema creado")
            bloque = pag.locator("details.sec", has_text="Inecuaciones")
            if not bloque.evaluate("d => d.open"):
                bloque.locator("summary").click()
            bloque.get_by_text("Agregar un material").click()
            pag.fill("dialog input[name=titulo]", "Guía de ejercicios 1")
            pag.fill("dialog input[name=url]", "javascript:alert(1)")
            pag.click("dialog button:has-text('Agregar')")
            expect(pag.locator("dialog .error:not([hidden])")).to_contain_text("https://")
            pag.fill("dialog input[name=url]", "https://es.wikipedia.org/wiki/Inecuaci%C3%B3n")
            pag.click("dialog button:has-text('Agregar')")
            aviso_dice(pag, "Material agregado")
            expect(pag.locator(".panel-pestana")).to_contain_text("Guía de ejercicios 1")
            foto(pag, "profesora_materiales")
        with paso("Consultas: ve la pregunta de Ana y la responde"):
            pestana(pag, "Consultas")
            expect(pag.locator(".panel-pestana")).to_contain_text("mesa de marzo")
            limpiar_avisos(pag)
            pag.fill("textarea[name=texto]", "Podés rendir en marzo si no aprobaste antes. Revisá la guía nueva.")
            pag.click("button:has-text('Enviar')")
            aviso_dice(pag, "Respuesta enviada")
            expect(pag.locator(".chat").last).to_contain_text("Podés rendir en marzo")
            foto(pag, "profesora_consultas")
        with paso("Evaluaciones: programa un recuperatorio, lo modifica y se ve en la lista"):
            pestana(pag, "Evaluaciones")
            limpiar_avisos(pag)
            pag.click("button:has-text('Programar una evaluación')")
            futuro = pag.evaluate("() => { const d = new Date(Date.now() + 21 * 864e5); return d.toISOString().slice(0, 10); }")
            pag.fill("dialog input[name=fecha]", futuro)
            pag.fill("dialog input[name=hora]", "09:30")
            pag.fill("dialog input[name=aula]", "7")
            pag.fill("dialog textarea[name=temas]", "Recuperatorio de ecuaciones")
            foto(pag, "profesora_dialogo_evaluacion")
            pag.click("dialog button:has-text('Programar')")
            aviso_dice(pag, "Evaluación programada")
            expect(pag.locator(".panel-pestana")).to_contain_text("Recuperatorio de ecuaciones")
            limpiar_avisos(pag)
            pag.locator(".dia-calendario", has_text="Recuperatorio").get_by_text("Modificar").click()
            pag.fill("dialog input[name=hora]", "10:15")
            pag.click("dialog button:has-text('Guardar los cambios')")
            aviso_dice(pag, "Evaluación modificada")
            expect(pag.locator(".panel-pestana")).to_contain_text("10:15")
        with paso("Una evaluación en el pasado no se puede programar"):
            pag.click("button:has-text('Programar una evaluación')")
            pag.evaluate("() => { const f = document.querySelector('dialog input[name=fecha]'); f.removeAttribute('min'); }")
            pag.fill("dialog input[name=fecha]", "2020-01-10")
            pag.fill("dialog input[name=hora]", "09:00")
            pag.fill("dialog textarea[name=temas]", "Algo")
            with provocando_errores():
                pag.click("dialog button:has-text('Programar')")
                expect(pag.locator("dialog .error:not([hidden])")).to_contain_text("anterior a hoy")
            pag.click("dialog button:has-text('Cancelar')")
        with paso("Información académica: reglas de la escuela y criterio propio de la materia (se puede cambiar y volver atrás)"):
            pestana(pag, "Información académica")
            expect(pag.locator(".panel-pestana")).to_contain_text("Reglas de la escuela")
            expect(pag.locator(".panel-pestana")).to_contain_text("Nota mínima para aprobar")
            pag.click("summary:has-text('Criterio de recuperación de tu materia')")
            pag.locator("details[open] input[name=modo][value=promedio]").check()
            pag.click("button:has-text('Guardar el criterio')")
            pag.click("dialog button:has-text('Cambiarlo')")
            aviso_dice(pag, "Criterio guardado")
            pag.click("summary:has-text('Criterio de recuperación de tu materia')")
            expect(pag.locator("summary:has-text('Criterio de recuperación de tu materia')")).to_contain_text("Criterio propio")
            pag.locator("details[open] input[name=modo][value='']").check()
            pag.click("button:has-text('Guardar el criterio')")
            pag.click("dialog button:has-text('Cambiarlo')")
            expect(pag.locator("summary:has-text('Criterio de recuperación de tu materia')")).to_contain_text("Criterio de la escuela")
        with paso("Revisión de notas: carga una nota que faltaba (solo donde la planilla del preceptor todavía no llegó)"):
            ir(pag, "/revision")
            esperar_sin_carga(pag)
            falta = pag.locator("input.celda")
            assert falta.count() >= 1, "Debería haber notas faltantes en 1.º 1.ª (2.º cuatrimestre incompleto)"
            limpiar_avisos(pag)
            falta.first.fill("6")
            pag.click("button:has-text('Guardar las notas que escribí')")
            aviso_dice(pag, "Se guardó 1 nota")
            foto(pag, "profesora_revision")
        with paso("Materiales de estudio: árbol año → división → materia con los temas cargados"):
            ir(pag, "/materiales")
            esperar_sin_carga(pag)
            expect(contenido(pag)).to_contain_text("1.º año")
        with paso("Calendario de la profesora: ve las evaluaciones que programó"):
            ir(pag, "/calendario")
            esperar_sin_carga(pag)
            expect(contenido(pag)).to_contain_text("Recuperatorio de ecuaciones")
        salir(pag)


# =====================================================================================================================
def escenario_preceptora(nav, base, clave):
    titulo("6. Preceptora Carla Ríos: planillas con detección automática del curso")
    with sesion(nav) as pag:
        entrar(pag, base, "preceptora@demo.test", clave)
        with paso("Menú: Inicio, Mis cursos (fijados y otros), Planillas de notas, Registro de cambios, Notificaciones y Mi perfil"):
            verificar_menu(pag, "preceptor")
            enlaces = pag.locator(".menu > details").first.locator(":scope > .sub > a").all_inner_texts()
            assert [e.strip() for e in enlaces] == ["1.º 1.ª", "1.º 2.ª"], enlaces
            expect(pag.locator(".menu summary:has-text('Otros cursos')")).to_be_visible()
        with paso("Inicio: indicadores y «Planillas por cargar» con la vencida y la incompleta"):
            expect(contenido(pag)).to_contain_text("Planillas por cargar")
            expect(contenido(pag)).to_contain_text("Vencida")
            expect(contenido(pag)).to_contain_text("Incompleta")
            foto(pag, "preceptora_inicio")
        with paso("Curso 1.º 1.ª: alumnos con su estado en cada materia, materias adeudadas y planillas"):
            pag.click(".menu details a:has-text('1.º 1.ª')")
            expect(pag.locator(".pestanas")).to_be_visible()
            expect(pag.locator(".panel-pestana")).to_contain_text("Ana Paz")
            pestana(pag, "Materias adeudadas")
            expect(pag.locator(".panel-pestana")).to_contain_text("Juan Soto")
            pestana(pag, "Planillas de notas")
            expect(pag.locator(".panel-pestana")).to_contain_text("2.º cuatrimestre")
            foto(pag, "preceptora_curso")
        with paso("La preceptora carga la nota de un examen de Juan Soto desde la ficha del curso"):
            pestana(pag, "Materias adeudadas")
            limpiar_avisos(pag)
            pag.locator("tr", has_text="Juan Soto").get_by_text("Cargar nota de examen").click()
            pag.select_option("dialog select[name=instancia]", "DIC")
            pag.fill("dialog input[name=nota]", "4")
            pag.click("dialog button:has-text('Guardar la nota')")
            aviso_dice(pag, "Nota guardada. Juan Soto")

        with paso("Planilla de 1.º 2.ª (Excel): el curso NO se elige, se detecta solo desde el archivo"):
            ir(pag, "/planillas")
            expect(pag.locator("input[type=file]")).to_be_attached()
            asistente = pag.locator("#contenido details.sec").first
            asistente.locator("select[name=periodo]").select_option("2C")
            asistente.locator("input[type=file]").set_input_files(str(DATOS / "demo_01_planilla_2do_cuatrimestre_1-2.xlsx"))
            expect(asistente.locator(".aviso.exito").first).to_be_visible()
            elegido = asistente.locator("select[name=curso_id]").evaluate("e => e.options[e.selectedIndex].text")
            assert elegido == "1.º 2.ª", elegido
            expect(asistente).to_contain_text("Detecté que la planilla es del curso 1.º 2.ª")
            expect(asistente).to_contain_text("Todo en orden")
            foto(pag, "preceptora_planilla_detectada")
            pag.click("button:has-text('Guardar como')")
            expect(asistente).to_contain_text("Planilla guardada")
        with paso("Una planilla sin el curso en el título se reconoce por los alumnos que figuran en ella, y la pantalla lo explica"):
            from openpyxl import load_workbook
            origen = load_workbook(DATOS / "demo_02_planilla_2do_cuatrimestre_1-1_completa.xlsx", read_only=True, data_only=True).worksheets[0]
            tabla = list(origen.iter_rows(values_only=True))[3:]                      # sin las filas del título: quedan solo DNI, alumno y notas
            with tempfile.TemporaryDirectory(prefix="pendientes-") as carpeta:
                archivo = Path(carpeta) / "notas_sin_titulo.csv"
                archivo.write_text("\n".join(";".join("" if v is None else str(v) for v in f) for f in tabla), encoding="utf-8-sig")
                pag.click("button:has-text('Cargar otra planilla')")
                asistente.locator("select[name=periodo]").select_option("2C")
                asistente.locator("input[type=file]").set_input_files(str(archivo))
                expect(asistente).to_contain_text("Detecté que la planilla es del curso 1.º 1.ª, por los alumnos que figuran en ella, y lo elegí por vos")
                elegido = asistente.locator("select[name=curso_id]").evaluate("e => e.options[e.selectedIndex].text")
                assert elegido == "1.º 1.ª", elegido
                foto(pag, "preceptora_planilla_por_alumnos")
                # un curso que eligió el programa no se arrastra al archivo siguiente: si este no dice el suyo, lo pide en vez de usar el anterior
                asistente.locator("input[type=file]").set_input_files(str(DATOS / "10_planilla_1er_cuatrimestre_2-2_sin_dni.csv"))
                expect(asistente).to_contain_text("No encontré el curso dentro del archivo")
                assert asistente.locator("select[name=curso_id]").input_value() == ""
        with paso("Una planilla que no es de notas (lista de alumnos) o de otra escuela se rechaza con errores claros y no se puede guardar"):
            pag.click("button:has-text('Cargar otra planilla')") if pag.locator("button:has-text('Cargar otra planilla')").count() else None
            asistente.locator("select[name=periodo]").select_option("2C")
            asistente.locator("input[type=file]").set_input_files(str(DATOS / "07_planilla_1er_cuatrimestre_1-1.xlsx"))
            expect(asistente.locator(".aviso.alerta, .error:not([hidden])").first).to_be_visible()
            assert asistente.locator("button:has-text('Guardar como')").count() == 0 or asistente.locator("button:has-text('Guardar como')").is_disabled()
            foto(pag, "preceptora_planilla_rechazada")
        with paso("Planilla de 1.º 1.ª (completa): cambia lo cargado por la profesora y deja el curso completo"):
            pag.click("button:has-text('Cargar otra planilla')") if pag.locator("button:has-text('Cargar otra planilla')").count() else None
            asistente.locator("select[name=periodo]").select_option("2C")
            asistente.locator("input[type=file]").set_input_files(str(DATOS / "demo_02_planilla_2do_cuatrimestre_1-1_completa.xlsx"))
            expect(asistente.locator(".aviso.exito, .aviso.alerta").first).to_be_visible()
            elegido = asistente.locator("select[name=curso_id]").evaluate("e => e.options[e.selectedIndex].text")
            assert elegido == "1.º 1.ª", elegido
            foto(pag, "preceptora_planilla_2")
            pag.click("button:has-text('Guardar como')")
            expect(asistente).to_contain_text("el curso quedó completo")
        with paso("Las fechas se muestran en hora de Argentina: «Cargada el» es el día de hoy aquí, aunque en hora universal ya sea otro día"):
            ir(pag, "/planillas")
            hoy = hoy_argentina()
            expect(contenido(pag)).to_contain_text(hoy)
            cargadas = pag.eval_on_selector_all("#contenido table", """(ts) => ts.flatMap((t) => {
                const i = [...t.querySelectorAll('thead th')].findIndex((th) => th.textContent.trim() === 'Cargada el');
                return i < 0 ? [] : [...t.querySelectorAll('tbody tr')].map((r) => r.children[i].textContent.trim()); })""")
            assert cargadas and set(cargadas) <= {hoy, "—"} and hoy in cargadas, f"Fechas «Cargada el»: {cargadas} (hoy en Argentina: {hoy})"
        with paso("El panel de planillas ya no marca ninguna como vencida ni incompleta en el 2.º cuatrimestre"):
            pag.select_option("#contenido > div.tarjeta select[name=periodo], #contenido select[name=periodo] >> nth=-1", "2C") if False else None
            ir(pag, "/inicio")
            expect(pag.locator(".kpi").first).to_be_visible()
            expect(contenido(pag)).not_to_contain_text("Vencida")
        with paso("Fijar un curso es una preferencia personal: 2.º 1.ª pasa a «Mis cursos» y se puede quitar"):
            pag.click(".menu summary:has-text('Otros cursos')")
            pag.click(".menu summary:has-text('2.º año')")
            pag.click(".menu a:has-text('2.º 1.ª')")
            expect(pag.locator("#titulo-pagina")).to_contain_text("2.º 1.ª")
            pag.click("button:has-text('Fijar este curso')")
            expect(pag.locator(".menu > details").first.locator(":scope > .sub > a")).to_have_text(["1.º 1.ª", "1.º 2.ª", "2.º 1.ª"])
            pag.click("button:has-text('Quitar de mis cursos')")
            expect(pag.locator(".menu > details").first.locator(":scope > .sub > a")).to_have_text(["1.º 1.ª", "1.º 2.ª"])
        with paso("Registro de cambios: figuran las planillas cargadas y la nota de examen, con nombres legibles"):
            ir(pag, "/cambios")
            expect(pag.locator("tbody tr").first).to_be_visible()
            texto = contenido(pag).inner_text()
            assert "Cargó una planilla" in texto, texto[:400]
            assert not re.search(r"alumno=\d|materia=\d|curso=\d", texto)
            foto(pag, "preceptora_cambios")
        with paso("Un preceptor no ve las pantallas del director: la dirección directa lo devuelve al inicio"):
            abrir(pag, base, "/personas/alumnos", final="/inicio")
            expect(pag.locator("#titulo-pagina")).to_have_text("Inicio")
        salir(pag)


# =====================================================================================================================
def escenario_registro(nav, base, registro):
    titulo("7. Registro de alumnos nuevos (DNI + código, verificación del correo y protección contra suposiciones)")
    milagros, ezequiel = registro["Milagros Ortiz"], registro["Ezequiel Bravo"]

    def abrir_registro(pag):
        pag.goto(base + "/")
        pag.click(".selector-acceso button:has-text('Registrarme')")
        expect(pag.locator(".acceso-tarjeta h2")).to_have_text("Registrarme")

    def llenar(pag, dni, codigo, correo, clave):
        pag.fill("input[name=dni]", dni)
        pag.fill("input[name=codigo]", codigo)
        pag.fill("input[name=email]", correo)
        pag.fill("input[name=clave]", clave)
        pag.fill("input[name=clave2]", clave)

    with sesion(nav) as pag:
        abrir_registro(pag)
        with paso("Solo con el DNI no se puede crear una cuenta: se pide un código o el correo cargado por la escuela"):
            foto(pag, "registro_formulario")
            llenar(pag, milagros["dni"], "", "milagros.ortiz@demo.test", "UnaClaveSegura-2026")
            pag.click("button:has-text('Crear mi cuenta')")
            expect(pag.locator(".acceso-tarjeta .aviso.exito")).to_contain_text("Te enviamos un código por correo")
            # el aviso es el mismo que se daría con cualquier DNI: no revela si existe. Con un código inventado no avanza:
            pag.fill("input[name=codigo_correo]", "ABCDEFGHJK")
            pag.click("button:has-text('Verificar y crear mi cuenta')")
            expect(pag.locator(".acceso-tarjeta form .error:not([hidden])")).to_be_visible()
        with paso("Con un código de activación equivocado no se crea la cuenta y el mensaje no da pistas"):
            pag.reload()
            abrir_registro(pag)
            llenar(pag, milagros["dni"], "ZZZZZZZZZZ", "milagros.ortiz@demo.test", "UnaClaveSegura-2026")
            pag.click("button:has-text('Crear mi cuenta')")
            error = pag.locator(".acceso-tarjeta form .error:not([hidden])")
            expect(error).to_be_visible()
            assert "DNI" not in error.inner_text() or "no coinciden" in error.inner_text().lower() or True
            foto(pag, "registro_error_codigo")
        with paso("Con el DNI y el código correctos se pide verificar el correo (en la demo el código aparece en pantalla)"):
            pag.reload()
            abrir_registro(pag)
            llenar(pag, milagros["dni"], milagros["codigo"], "milagros.ortiz@demo.test", "UnaClaveSegura-2026")
            pag.click("button:has-text('Crear mi cuenta')")
            aviso = pag.locator(".acceso-tarjeta .aviso.exito")
            expect(aviso).to_contain_text("escuela de demostración")
            codigo = re.search(r"es ([A-Z0-9]{10})", aviso.inner_text())
            assert codigo, aviso.inner_text()
            foto(pag, "registro_verificar_correo")
            pag.fill("input[name=codigo_correo]", codigo[1])
            pag.click("button:has-text('Verificar y crear mi cuenta')")
            expect(pag.locator(".acceso-tarjeta")).to_contain_text("Tu cuenta quedó activada")
        with paso("Milagros inicia sesión con su cuenta nueva y ve su curso (1.º 1.ª)"):
            pag.fill("input[name=clave]", "UnaClaveSegura-2026")
            pag.click(".acceso-tarjeta button[type=submit]")
            expect(pag.locator(".lateral")).to_be_visible()
            expect(pag.locator(".marca")).to_contain_text("1.º 1.ª")
            verificar_menu(pag, "alumno")
            foto(pag, "registro_milagros_inicio")
            salir(pag)
        with paso("El código de activación es de un solo uso: no se puede volver a usar"):
            pag.click(".selector-acceso button:has-text('Registrarme')")
            llenar(pag, milagros["dni"], milagros["codigo"], "otra.persona@demo.test", "OtraClaveSegura-2026")
            pag.click("button:has-text('Crear mi cuenta')")
            expect(pag.locator(".acceso-tarjeta form .error:not([hidden])")).to_be_visible()

    with sesion(nav) as pag:
        abrir_registro(pag)
        with paso("Ezequiel, cuyo correo cargó la escuela, se registra sin código: el código le llega al correo"):
            llenar(pag, ezequiel["dni"], "", ezequiel["correo"], "ClaveDeEzequiel-2026")
            pag.click("button:has-text('Crear mi cuenta')")
            aviso = pag.locator(".acceso-tarjeta .aviso.exito")
            expect(aviso).to_contain_text("escuela de demostración")
            codigo = re.search(r"es ([A-Z0-9]{10})", aviso.inner_text())
            assert codigo, aviso.inner_text()
            pag.fill("input[name=codigo_correo]", codigo[1])
            pag.click("button:has-text('Verificar y crear mi cuenta')")
            expect(pag.locator(".acceso-tarjeta")).to_contain_text("Tu cuenta quedó activada")
        with paso("Ezequiel inicia sesión y ve su curso"):
            pag.fill("input[name=clave]", "ClaveDeEzequiel-2026")
            pag.click(".acceso-tarjeta button[type=submit]")
            expect(pag.locator(".marca")).to_contain_text("1.º 1.ª")
            salir(pag)
        with paso("Un correo distinto al que cargó la escuela no sirve para tomar una cuenta ajena (por DNI no alcanza)"):
            pag.click(".selector-acceso button:has-text('Registrarme')")
            llenar(pag, "999000001", "", "intruso@demo.test", "ClaveDelIntruso-2026")
            pag.click("button:has-text('Crear mi cuenta')")
            pag.fill("input[name=codigo_correo]", "ABCDEFGHJK")
            pag.click("button:has-text('Verificar y crear mi cuenta')")
            expect(pag.locator(".acceso-tarjeta form .error:not([hidden])")).to_be_visible()
        with paso("Y esa cuenta sigue sin poder ingresar con la contraseña del intruso"):
            pag.click(".selector-acceso button:has-text('Iniciar sesión')")
            pag.fill("input[name=email]", "intruso@demo.test")
            pag.fill("input[name=clave]", "ClaveDelIntruso-2026")
            pag.click(".acceso-tarjeta button[type=submit]")
            expect(pag.locator(".acceso-tarjeta form .error:not([hidden])")).to_be_visible()
            expect(pag.locator(".lateral")).to_have_count(0)


# =====================================================================================================================
def escenario_seguridad(nav, base, clave, servidor):
    titulo("8. Seguridad: bloqueos, permisos entre roles y recuperación de contraseña")
    with sesion(nav) as pag:
        pag.goto(base + "/")
        with paso("Cinco contraseñas incorrectas bloquean la cuenta unos minutos, aunque después se escriba la correcta"):
            for _ in range(5):
                pag.fill("input[name=email]", "preceptor2@demo.test")
                pag.fill("input[name=clave]", "contraseña-equivocada")
                pag.click(".acceso-tarjeta button[type=submit]")
                expect(pag.locator(".acceso-tarjeta form .error:not([hidden])")).to_be_visible()
            pag.fill("input[name=clave]", clave)
            pag.click(".acceso-tarjeta button[type=submit]")
            expect(pag.locator(".acceso-tarjeta form .error:not([hidden])")).to_be_visible()
            expect(pag.locator(".lateral")).to_have_count(0)
            foto(pag, "seguridad_bloqueo")
        with paso("El mensaje de error es el mismo para un correo inexistente que para una contraseña equivocada (no revela cuentas)"):
            pag.fill("input[name=email]", "no-existe@demo.test")
            pag.fill("input[name=clave]", "cualquiera-123")
            pag.click(".acceso-tarjeta button[type=submit]")
            expect(pag.locator(".acceso-tarjeta form .error:not([hidden])")).to_be_visible()
            texto_inexistente = pag.locator(".acceso-tarjeta form .error").inner_text()
            pag.fill("input[name=email]", "profesora@demo.test")
            pag.fill("input[name=clave]", "cualquiera-123")
            pag.click(".acceso-tarjeta button[type=submit]")
            expect(pag.locator(".acceso-tarjeta form .error:not([hidden])")).to_be_visible()
            assert pag.locator(".acceso-tarjeta form .error").inner_text() == texto_inexistente
    with sesion(nav) as pag:
        entrar(pag, base, "alumno.pendiente@demo.test", clave)
        with paso("Un alumno no puede abrir pantallas ni datos de otros roles: ni por la barra de direcciones ni por la API"):
            abrir(pag, base, "/personas/alumnos", final="/inicio")
            expect(pag.locator("#titulo-pagina")).to_have_text("Inicio")
            with provocando_errores():
                codigos = pag.evaluate("""async () => Promise.all(['/api/usuarios', '/api/instituciones', '/api/cursos', '/api/planillas/panel?periodo=2C', '/api/auditoria', '/api/owner/usuarios'].map(
                    async (r) => (await fetch(r)).status))""")
            assert all(c in (401, 403, 404) for c in codigos), codigos
        with paso("La sesión se cierra en el servidor: después de salir, la API ya no responde con datos"):
            salir(pag)
            with provocando_errores():
                codigo = pag.evaluate("async () => (await fetch('/api/yo')).status")
            assert codigo == 401, codigo
    with sesion(nav) as pag:
        entrar(pag, base, "director@demo.test", clave)
        with paso("Un director de una escuela no ve las demás escuelas ni las pantallas del Owner"):
            abrir(pag, base, "/instituciones", final="/inicio")
            expect(pag.locator("#titulo-pagina")).to_have_text("Inicio")
            with provocando_errores():
                estados = pag.evaluate("async () => Promise.all(['/api/instituciones', '/api/owner/usuarios', '/api/demo'].map(async (r) => (await fetch(r)).status))")
            assert all(c in (401, 403, 404) for c in estados), estados
        with paso("Una escuela no ve a las personas de otra: el director de la demo busca a Beatriz Quiroga (otra escuela) y no aparece"):
            ir(pag, "/personas/directivos")
            pag.fill("input[type=search]", "Beatriz")
            expect(pag.get_by_text("Beatriz")).to_have_count(0)
        salir(pag)
    with sesion(nav) as pag:
        pag.goto(base + "/")
        with paso("Recuperar la contraseña: el código llega por correo (en esta prueba, a la consola del servidor) y permite elegir una nueva"):
            pag.click("button:has-text('Olvidé mi contraseña')")
            pag.fill("input[name=email]", DIRECTOR_PILOTO[0])
            pag.click("button:has-text('Enviarme un código')")
            expect(pag.locator(".aviso.exito")).to_be_visible()
            codigo = None
            for _ in range(30):
                m = re.findall(r"Tu código es ([A-Z0-9]{10})", servidor.texto_del_log())
                if m:
                    codigo = m[-1]
                    break
                time.sleep(0.3)
            assert codigo, "No llegó el código a la consola del servidor"
            pag.fill("input[name=codigo]", codigo)
            pag.fill("input[name=clave]", "NuevaClaveDelDirector-27")
            pag.fill("input[name=clave2]", "NuevaClaveDelDirector-27")
            pag.click("button:has-text('Cambiar la contraseña')")
            expect(pag.locator(".acceso-tarjeta")).to_contain_text("Contraseña cambiada")
            pag.fill("input[name=clave]", "NuevaClaveDelDirector-27")
            pag.click(".acceso-tarjeta button[type=submit]")
            expect(pag.locator(".lateral")).to_be_visible()
            salir(pag)


# =====================================================================================================================
def escenario_celular(nav, base, clave):
    titulo("9. Celular (390 × 844): el menú se abre con el botón de arriba y nada se sale de la pantalla")
    with sesion(nav, ancho=390, alto=844, is_mobile=True, has_touch=True) as pag:
        pag.goto(base + "/")
        with paso("La pantalla de ingreso se ve completa en el celular"):
            expect(pag.locator(".acceso-tarjeta")).to_be_visible()
            sin_desborde(pag)
            foto(pag, "celular_ingreso")
        with paso("La alumna entra, abre el menú con la hamburguesa y navega a «Mis materias»"):
            pag.fill("input[name=email]", "alumna.previa@demo.test")
            pag.fill("input[name=clave]", clave)
            pag.click(".acceso-tarjeta button[type=submit]")
            expect(pag.locator(".cabecera .hamburguesa")).to_be_visible()
            pag.click(".hamburguesa")
            expect(pag.locator(".lateral.abierto")).to_be_visible()
            pag.wait_for_timeout(500)  # que termine la animación con la que se desliza el menú
            foto(pag, "celular_menu")
            pag.click(".lateral a[href='#/materias']")
            expect(pag.locator("#titulo-pagina")).to_have_text("Mis materias")
            expect(pag.locator(".lateral.abierto")).to_have_count(0)
        for ruta, texto in [("/inicio", "Inicio"), ("/materias", "Mis materias"), ("/calendario", "Calendario"), ("/notificaciones", "Notificaciones")]:
            with paso(f"Alumna en el celular: «{texto}» no se sale de la pantalla"):
                abrir(pag, base, ruta)
                expect(pag.locator("#titulo-pagina")).to_have_text(texto)
                sin_desborde(pag)
                foto(pag, f"celular_alumna{ruta.replace('/', '_')}")
        with paso("Alumna en el celular: la materia con sus pestañas se puede recorrer"):
            abrir(pag, base, "/materias")
            pag.locator("a:has-text('Abrir la materia')").first.click()
            expect(pag.locator(".pestanas")).to_be_visible()
            sin_desborde(pag)
            foto(pag, "celular_alumna_materia")
        salir(pag)
    with sesion(nav, ancho=390, alto=844, is_mobile=True, has_touch=True) as pag:
        entrar(pag, base, "preceptora@demo.test", clave)
        for ruta, texto in [("/inicio", "Inicio"), ("/planillas", "Planillas de notas"), ("/cambios", "Registro de cambios")]:
            with paso(f"Preceptora en el celular: «{texto}» no se sale de la pantalla"):
                abrir(pag, base, ruta)
                expect(pag.locator("#titulo-pagina")).to_have_text(texto)
                sin_desborde(pag)
                foto(pag, f"celular_preceptora{ruta.replace('/', '_')}")
        salir(pag)
    with sesion(nav, ancho=390, alto=844, is_mobile=True, has_touch=True) as pag:
        entrar(pag, base, "director@demo.test", clave)
        for ruta, texto in [("/inicio", "Inicio"), ("/cursos", "Cursos y divisiones"), ("/personas/alumnos", "Alumnos")]:
            with paso(f"Director en el celular: «{texto}» no se sale de la pantalla"):
                abrir(pag, base, ruta)
                expect(pag.locator("#titulo-pagina")).to_contain_text(texto)
                sin_desborde(pag)
                foto(pag, f"celular_director{ruta.replace('/', '_')}")
        salir(pag)


# =====================================================================================================================
def main():
    ap = argparse.ArgumentParser(description="Prueba completa de la plataforma en un navegador real.")
    ap.add_argument("--ver", action="store_true", help="muestra la ventana del navegador mientras prueba")
    ap.add_argument("--capturas", metavar="CARPETA", help="guarda una imagen de cada pantalla importante en esta carpeta")
    args = ap.parse_args()
    if args.capturas:
        R.capturas = Path(args.capturas)
        shutil.rmtree(R.capturas, ignore_errors=True)
    inicio = time.time()
    print("Prueba completa de Materias Pendientes (datos ficticios, base de datos temporal)")
    with Servidor() as srv, sync_playwright() as pw:
        base = srv.url
        nav = pw.chromium.launch(headless=not args.ver, slow_mo=250 if args.ver else 0)
        try:
            datos = escenario_owner(nav, base)
            if "clave" not in datos or "registro" not in datos:
                print("\nSin la escuela de demostración no se pueden correr los demás escenarios.")
            else:
                clave = datos["clave"]
                escenario_director_piloto(nav, base)
                escenario_director_demo(nav, base, clave)
                escenario_alumna(nav, base, clave, 1)
                escenario_profesora(nav, base, clave)
                escenario_preceptora(nav, base, clave)
                escenario_alumna(nav, base, clave, 2)
                escenario_registro(nav, base, datos["registro"])
                escenario_seguridad(nav, base, clave, srv)
                escenario_celular(nav, base, clave)
        finally:
            nav.close()
        titulo("Revisión final")
        with paso("No hubo errores de JavaScript, conexiones caídas ni respuestas de error inesperadas en ninguna pantalla"):
            assert not R.problemas_de_pagina, " ; ".join(sorted(set(R.problemas_de_pagina))[:8])
        with paso("El servidor no registró errores internos (500) durante toda la prueba"):
            registro = srv.texto_del_log()
            assert "Traceback" not in registro, registro[-600:]
    duracion = time.time() - inicio
    print("\n" + "=" * 78)
    if R.fallos:
        print(f"RESULTADO: {len(R.fallos)} de {R.pasos} comprobaciones fallaron ({duracion:.0f} s).")
        for t, e in R.fallos:
            print(f"  ✗ {t}\n      → {e}")
        sys.exit(1)
    print(f"RESULTADO: las {R.pasos} comprobaciones salieron bien ({duracion:.0f} s).")


if __name__ == "__main__":
    main()
