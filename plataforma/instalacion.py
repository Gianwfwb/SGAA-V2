"""Primera configuración desde la web y cabeceras de seguridad."""
import hmac, os, time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from version import FECHA, VERSION


class Instalacion(BaseModel):
    clave_instalacion: str
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    clave: str = Field(min_length=12)


def registrar(app, bd, alta):
    fallos = []

    def sin_owner(c):
        return not c.execute("SELECT 1 FROM usuarios WHERE rol='owner'").fetchone()

    @app.get("/api/estado")
    def estado(c=Depends(bd)):
        """Lo único que se puede consultar sin iniciar sesión: si falta crear el Owner y qué versión está publicada."""
        return {"instalar": sin_owner(c), "temporal": bool(os.getenv("RENDER")) and not os.getenv("DB_PATH"),
                "version": VERSION, "fecha": FECHA}

    @app.post("/api/instalar")
    def instalar(d: Instalacion, c=Depends(bd)):
        secreto = os.getenv("CLAVE_INSTALACION", "")
        if len(secreto) < 12:
            raise HTTPException(503, "En el servidor falta CLAVE_INSTALACION (12 caracteres o más)")
        fallos[:] = [t for t in fallos if t > time.time() - 900]
        if len(fallos) >= 10:
            raise HTTPException(429, "Demasiados intentos. Esperá 15 minutos")
        if not hmac.compare_digest(d.clave_instalacion.encode(), secreto.encode()):
            fallos.append(time.time())
            raise HTTPException(400, "La clave de instalación no coincide")
        c.execute("BEGIN IMMEDIATE")
        if not sin_owner(c):
            raise HTTPException(409, "La plataforma ya está configurada")
        alta(c, None, "owner", "Owner", d.email, d.clave)
        c.execute("COMMIT")
        return {"mensaje": "Cuenta creada"}

    @app.middleware("http")
    async def cabeceras(request, seguir):
        r = await seguir(request)
        r.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin",
                          "Strict-Transport-Security": "max-age=31536000",
                          "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                     "img-src 'self' data: blob:; connect-src 'self' blob:; object-src 'none'; "
                                                     "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"})
        if request.url.path.startswith("/api/"):
            r.headers["Cache-Control"] = "no-store"  # los datos personales no se guardan en el navegador ni en intermediarios
        return r
