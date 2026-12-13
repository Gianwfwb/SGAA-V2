"""Funciones de texto sin base de datos: nombres, cursos y números de documento."""
import re, unicodedata

SUFIJOS = {"ro", "ra", "do", "da", "to", "ta", "mo", "ma", "vo", "va", "no", "na", "er", "era", "ero"}
PALABRAS = {"curso", "cursos", "ano", "anio", "anos", "division", "div", "grado"}


def norm(s):
    """Minúsculas, sin tildes y con espacios simples."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(s.split())


def partes_curso(texto):
    """Devuelve (año, división) o None. Acepta «1°1», «1.º 1.ª», «1 1», «1ro 1ra», «Curso: 1°A», «1/1»."""
    t = norm(re.sub(r"[º°ª˚]", " ", str(texto or "")))
    piezas = [x for x in re.findall(r"\d+|[a-z]+", t) if x not in PALABRAS and x not in SUFIJOS]
    if len(piezas) != 2 or not piezas[0].isdigit() or not 1 <= int(piezas[0]) <= 12:
        return None
    anio, div = int(piezas[0]), piezas[1]
    if div.isdigit():
        return (anio, str(int(div))) if 0 < int(div) <= 99 else None
    return (anio, div.upper()) if len(div) == 1 else None


_CURSO_EN_TEXTO = re.compile(r"(\d{1,2})\s*(?:\.\s*)?[°º˚]\s*[-/ ]?\s*(\d{1,2}|[A-Za-z])(?![A-Za-z0-9])")


def detectar_curso(texto):
    """Busca un curso dentro de un texto más largo: «Planilla de 1°1 - 1.er cuatrimestre» → (1, '1'). Devuelve None si no hay."""
    p = partes_curso(texto)
    if p:
        return p
    m = _CURSO_EN_TEXTO.search(str(texto or ""))
    return partes_curso(f"{m[1]}°{m[2]}") if m else None


def nombre_curso(anio, division):
    return f"{anio}.º {division}.ª" if str(division).isdigit() else f"{anio}.º {division}"


def separar_cursos(texto):
    """«1°1, 1°2 y 2°1» → ['1°1', '1°2', '2°1']."""
    return [x.strip() for x in re.split(r"[,;|\n]|\s+y\s+", str(texto or "")) if x.strip()]


def solo_digitos(s):
    return re.sub(r"\D", "", str(s or ""))


def firma_nombre(s):
    """Nombre sin tildes y con las palabras ordenadas: «Paz, Ana» y «Ana Paz» dan lo mismo."""
    return " ".join(sorted(norm(str(s or "").replace(",", " ")).split()))
