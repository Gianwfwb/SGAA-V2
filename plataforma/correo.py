import os, smtplib, ssl
from email.message import EmailMessage

class SinCorreo(Exception):
    pass

def configurado():
    return os.getenv("CORREO_EN_CONSOLA") == "1" or bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM"))

def enviar(destino, asunto, cuerpo):
    if os.getenv("CORREO_EN_CONSOLA") == "1" and not os.getenv("SMTP_HOST"):  # solo para pruebas en tu computadora
        print(f"\n=== CORREO para {destino} ===\n{asunto}: {cuerpo}\n", flush=True)
        return
    if not os.getenv("SMTP_HOST") or not os.getenv("SMTP_FROM"):
        raise SinCorreo
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = os.environ["SMTP_FROM"], destino, asunto
    m.set_content(cuerpo)
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=20) as s:
        s.starttls(context=ssl.create_default_context())
        if os.getenv("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        s.send_message(m)
