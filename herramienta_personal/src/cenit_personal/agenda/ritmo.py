"""Ritmo del día leído de la tabla «Ritmo y energía» de AGENTS.md (§5). AGENTS.md manda: si Moshe
cambia una franja allí, la agenda cambia sola."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

_FILA = re.compile(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*$")
_HORA = re.compile(r"(\d{1,2}):(\d{2})")
_DIAS = {"lunes": 0, "martes": 1, "miércoles": 2, "miercoles": 2, "jueves": 3, "viernes": 4, "sábado": 5,
         "sabado": 5, "domingo": 6}


@dataclass(frozen=True)
class Bloque:
    inicio: str      # HH:MM ("" si es todo el día)
    fin: str
    titulo: str
    energia: str

    def como_dict(self) -> dict:
        return {"inicio": self.inicio, "fin": self.fin, "titulo": self.titulo, "energia": self.energia}


def _hhmm(h: str, m: str) -> str:
    return f"{int(h):02d}:{m}"


def bloques_de(agents: str, dia: date) -> list[Bloque]:
    lineas = agents.splitlines()
    ini = next((i for i, l in enumerate(lineas) if re.match(r"^##\s+\d*\.?\s*Ritmo", l)), None)
    if ini is None:
        return []
    salida = []
    for l in lineas[ini + 1:]:
        if l.startswith("## "):
            break
        m = _FILA.match(l)
        if not m or set(m.group(1)) <= set("-: ") or m.group(1).lower().startswith("franja"):
            continue
        franja, que, energia = (x.strip() for x in m.groups())
        titulo = re.sub(r"\*\*|\[\[|\]\]", "", que).split("(")[0].strip(" .")
        nombre_dia = franja.lower().strip()
        if nombre_dia in _DIAS:
            if _DIAS[nombre_dia] == dia.weekday():
                salida.append(Bloque("", "", titulo, energia))
            continue
        horas = _HORA.findall(franja)
        if not horas:
            continue
        inicio = _hhmm(*horas[0])
        fin = _hhmm(*horas[1]) if len(horas) > 1 else ""
        salida.append(Bloque(inicio, fin, titulo, energia))
    return sorted(salida, key=lambda b: b.inicio or "99")
