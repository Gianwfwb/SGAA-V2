"""Preparación común de las pruebas: una base de datos temporal y ayudas para armar escuelas ficticias."""
import itertools, os, tempfile
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "pruebas.db")
os.environ["COOKIE_SECURE"] = "0"
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("SMTP_HOST", None)
os.environ.pop("CORREO_EN_CONSOLA", None)
os.environ["VERIFICAR_CORREO"] = "1"

import pytest
from fastapi.testclient import TestClient
import correo
from app import alta, app
from db import conectar

CLAVE = "clave-segura-123"
_n = itertools.count(1)


def cliente(email, clave=CLAVE):
    c = TestClient(app)
    r = c.post("/api/login", json={"email": email, "clave": clave})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture(scope="session")
def owner():
    alta(conectar(), None, "owner", "Owner", "owner@x.test", CLAVE)
    return cliente("owner@x.test")


@pytest.fixture
def correos(monkeypatch):
    """Captura los correos que enviaría la plataforma, en lugar de enviarlos."""
    enviados = []
    monkeypatch.setattr(correo, "enviar", lambda destino, asunto, cuerpo: enviados.append((destino, asunto, cuerpo)))
    return enviados


class Escuela:
    """Una institución ficticia lista para probar: 1.º 1.ª, 1.º 2.ª y 2.º 1.ª, con Matemática e Historia en todos los cursos."""

    def __init__(self, owner, **extra):
        k = next(_n)
        self.k = k
        self.mail = f"director{k}@x.test"
        datos = {"nombre": f"Escuela de prueba {k}", "admin_nombre": "Directora Prueba", "admin_email": self.mail, "admin_clave": CLAVE,
                 "anios": 3, "divisiones": [2, 1], "regimen": "cuatrimestral", "minima": 6} | extra
        r = owner.post("/api/instituciones", json=datos)
        assert r.status_code == 200, r.text
        self.id = r.json()["id"]
        self.db = conectar()
        self.director = cliente(self.mail)
        self.cursos = {x["nombre"]: x["id"] for x in self.director.get("/api/cursos").json()}
        self.n_personas = 0

    def asignar_materias(self, nombres=("Matemática", "Historia")):
        r = self.director.post("/api/materias/asignar", json={"nombres": list(nombres), "curso_ids": list(self.cursos.values())})
        assert r.status_code == 200, r.text
        return {(m["curso"], m["nombre"]): m["id"] for m in self.director.get("/api/materias").json()}

    def persona(self, rol, nombre, curso=None, dni=None):
        """Crea una persona ya activada (sin pasar por el código) y devuelve (id, correo)."""
        self.n_personas += 1
        mail = f"{rol}{self.k}n{self.n_personas}@x.test"
        dni = dni or f"{30 + self.k:02d}{self.n_personas:06d}"
        uid = alta(self.db, self.id, rol, nombre, mail, CLAVE, dni, self.cursos[curso] if curso else None)
        return uid, mail

    def cliente(self, mail):
        return cliente(mail)


@pytest.fixture
def escuela(owner):
    return Escuela(owner)


@pytest.fixture
def nueva_escuela(owner):
    return lambda **extra: Escuela(owner, **extra)
