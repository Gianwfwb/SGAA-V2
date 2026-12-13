"""Avisos de planillas vencidas. Se puede ejecutar muchas veces sin duplicar."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
import reglas

def hoy():
    return datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()

def revisar(c, dia):
    nuevos = 0
    for p in c.execute("SELECT * FROM plazos").fetchall():
        atraso = (dia - date.fromisoformat(p["limite"])).days - p["gracia"]
        if atraso <= 0:
            continue
        ids = lambda sql, *a: [r[0] for r in c.execute(sql, a)]
        todos = lambda rol: ids("SELECT id FROM usuarios WHERE inst_id=? AND rol=?", p["inst_id"], rol)
        for k in c.execute("""SELECT k.* FROM cursos k LEFT JOIN planillas l ON l.curso_id=k.id AND l.periodo=?
                WHERE k.inst_id=? AND COALESCE(l.completa,0)=0""", (p["periodo"], p["inst_id"])).fetchall():
            destino = ids("SELECT usuario_id FROM fijados WHERE curso_id=?", k["id"]) or todos("preceptor")
            if atraso > p["cada"]:  # sigue pendiente: avisar a dirección
                destino += todos("admin")
            for u in destino:
                ult = c.execute("SELECT MAX(fecha) FROM avisos WHERE usuario_id=? AND curso_id=? AND periodo=?",
                                (u, k["id"], p["periodo"])).fetchone()[0]
                if ult and (dia - date.fromisoformat(ult)).days < p["cada"]:
                    continue
                c.execute("INSERT INTO avisos(usuario_id,curso_id,periodo,texto,fecha) VALUES(?,?,?,?,?)",
                          (u, k["id"], p["periodo"], f"Falta la planilla de {k['nombre']}, {reglas.etiqueta(p['periodo'])} (vencía el {date.fromisoformat(p['limite']):%d/%m/%Y})", dia.isoformat()))
                nuevos += 1
    return nuevos
