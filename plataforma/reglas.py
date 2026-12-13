"""Reglas académicas puras (sin base de datos).

Cada jurisdicción y cada escuela define cómo se califica el año. Por eso nada está fijo:
la institución elige el régimen de períodos, la nota mínima, las instancias de recuperación y el criterio.
"""
INSTANCIAS = ("DIC", "FEB")

# Régimen de períodos: cada opción es una forma real de dividir el ciclo lectivo y se elige una sola.
REGIMENES = {
    "cuatrimestral": {"periodos": "1C,2C", "titulo": "Dos cuatrimestres",
                      "ayuda": "Una nota numérica al cierre de cada cuatrimestre (2 notas por año). Si tu escuela divide cada cuatrimestre en dos bimestres de seguimiento, en esta opción la plataforma registra la nota del cuatrimestre."},
    "bimestral": {"periodos": "1B,2B,3B,4B", "titulo": "Cuatro bimestres",
                  "ayuda": "Una nota numérica por bimestre (4 notas por año). Cada dos bimestres forman un cuatrimestre. Elegila solo si tu escuela pone nota numérica en cada bimestre."},
    "trimestral": {"periodos": "1T,2T,3T", "titulo": "Tres trimestres",
                   "ayuda": "Una nota numérica por trimestre (3 notas por año)."},
}

# Criterio con el que se decide si la materia se debe: cada escuela (o cada profesor, dentro de lo que permita la escuela) elige uno.
MODOS = {
    "periodo": ("Cada período desaprobado se recupera por separado",
                "Se debe cada período con nota menor a la mínima. Una recuperación aprobada de ese período lo saca de la lista."),
    "todos": ("Se recuperan juntos todos los períodos desaprobados",
              "Se deben todos los períodos desaprobados hasta aprobar una instancia de diciembre, febrero o mesa de previa."),
    "ultimo": ("Se aprueba la materia si se aprueba el último período",
               "Aunque haya períodos anteriores desaprobados, la materia se aprueba si el último período está aprobado."),
    "promedio": ("Se aprueba la materia si el promedio alcanza la nota mínima",
                 "Se promedian todos los períodos. Si falta alguna nota no se calcula: la materia queda «sin datos» hasta que esté completa."),
}

# Instancias de recuperación posteriores al último período.
CONJUNTOS_INSTANCIAS = {
    "DIC,FEB": "Diciembre y febrero/marzo",
    "FEB": "Solo febrero/marzo",
}

NOMBRES_INSTANCIA = {"DIC": "Diciembre", "FEB": "Febrero/marzo", "PREVIA": "Mesa de previa"}
ORDINAL = {1: "1.er", 2: "2.º", 3: "3.er", 4: "4.º", 5: "5.º", 6: "6.º"}
TIPO = {"B": "bimestre", "T": "trimestre", "C": "cuatrimestre"}


def etiqueta(codigo):
    """«1C» → «1.er cuatrimestre»; «DIC» → «Diciembre»; «R2B» → «Recuperación del 2.º bimestre»."""
    if codigo in NOMBRES_INSTANCIA:
        return NOMBRES_INSTANCIA[codigo]
    if codigo.startswith("R") and len(codigo) > 1:
        return "Recuperación del " + etiqueta(codigo[1:])
    if len(codigo) == 2 and codigo[0].isdigit() and codigo[1] in TIPO:
        return f"{ORDINAL.get(int(codigo[0]), codigo[0] + '.º')} {TIPO[codigo[1]]}"
    return codigo


def regimen_de(periodos):
    return next((k for k, v in REGIMENES.items() if v["periodos"] == periodos), None)


def evaluar(notas, periodos, minima, modo="todos", instancias=INSTANCIAS, minima_rec=None):
    """Devuelve (estado, períodos_adeudados, períodos_sin_nota).

    Estados: aprobada, pendiente (todavía tiene instancias para recuperar), previa (agotó las instancias) y
    sin_datos (faltan notas: nunca se supone que está desaprobado).
    """
    rec = minima if minima_rec is None else minima_rec
    por_periodo = modo == "periodo"
    tiene = lambda p: p in notas or (por_periodo and "R" + p in notas)
    aprobado = lambda p: (p in notas and notas[p] >= minima) or (por_periodo and "R" + p in notas and notas["R" + p] >= rec)
    faltan = [p for p in periodos if not tiene(p)]
    bajos = [p for p in periodos if tiene(p) and not aprobado(p)]
    if any(i in notas and notas[i] >= rec for i in (*instancias, "PREVIA")):
        return "aprobada", [], []
    if modo == "ultimo":
        if periodos[-1] not in notas:
            return "sin_datos", [], faltan
        if notas[periodos[-1]] >= minima:
            return "aprobada", [], []
    if modo == "promedio":
        if faltan:
            return "sin_datos", [], faltan
        if sum(notas[p] for p in periodos) / len(periodos) >= minima:
            return "aprobada", [], []
        bajos = bajos or list(periodos)
    if not bajos:
        return ("sin_datos" if faltan else "aprobada"), [], faltan
    if not faltan and all(i in notas for i in instancias):
        return "previa", bajos, []
    return "pendiente", bajos, faltan


def promedio(notas, periodos):
    """Promedio de los períodos con nota, o None si no hay ninguna."""
    v = [notas[p] for p in periodos if p in notas]
    return sum(v) / len(v) if v else None


def config(inst):
    """Lee los ajustes de una institución (fila de la base) y devuelve lo que necesita evaluar()."""
    return {"periodos": inst["periodos"].split(","), "minima": inst["minima"], "modo": inst["modo"],
            "instancias": tuple(i for i in (inst["instancias"] or "DIC,FEB").split(",") if i),
            "minima_rec": inst["minima_rec"]}


def evaluar_inst(notas, inst, modo=None):
    c = config(inst)
    return evaluar(notas, c["periodos"], c["minima"], modo or c["modo"], c["instancias"], c["minima_rec"])
