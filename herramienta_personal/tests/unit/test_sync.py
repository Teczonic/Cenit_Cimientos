"""El motor de sincronización con una entidad de juguete: dos diccionarios en memoria."""
from __future__ import annotations

import pytest

from cenit_personal.nucleo.errores import Invalido, NoEncontrado
from cenit_personal.nucleo.sync import MotorSync


class Juguete:
    entidad = "juguete"

    def __init__(self) -> None:
        self.md: dict = {}
        self.db: dict = {}

    def leer_md(self): return dict(self.md)
    def leer_db(self): return dict(self.db)

    def escribir_md(self, cambios):
        for k, v in cambios.items():
            self.md.pop(k, None) if v is None else self.md.__setitem__(k, v)

    def escribir_db(self, cambios):
        for k, v in cambios.items():
            self.db.pop(k, None) if v is None else self.db.__setitem__(k, v)


@pytest.fixture
def motor(db):
    m = MotorSync(db)
    j = Juguete()
    m.registrar(j)
    return m, j


def test_primera_sync_copia_en_ambos_sentidos(motor):
    m, j = motor
    j.md["a"] = {"t": "de md"}
    j.db["b"] = {"t": "de db"}
    inf = m.sincronizar()[0]
    assert inf.a_db == ["a"] and inf.a_md == ["b"]
    assert j.md == j.db == {"a": {"t": "de md"}, "b": {"t": "de db"}}
    assert m.sincronizar()[0].como_dict() == {"entidad": "juguete", "a_md": [], "a_db": [], "conflictos": []}


def test_cambio_solo_en_un_lado(motor):
    m, j = motor
    j.md["a"] = {"t": 1}
    m.sincronizar()
    j.md["a"] = {"t": 2}                      # editado en Obsidian
    assert m.sincronizar()[0].a_db == ["a"] and j.db["a"] == {"t": 2}
    j.db["a"] = {"t": 3}                      # editado en CENIT
    assert m.sincronizar()[0].a_md == ["a"] and j.md["a"] == {"t": 3}


def test_borrados_se_propagan(motor):
    m, j = motor
    j.md.update(a={"t": 1}, b={"t": 2})
    m.sincronizar()
    del j.md["a"]
    del j.db["b"]
    m.sincronizar()
    assert j.md == j.db == {}


def test_conflicto_no_toca_ningun_lado_y_se_resuelve(motor):
    m, j = motor
    j.md["a"] = {"t": 1}
    m.sincronizar()
    j.md["a"], j.db["a"] = {"t": "obsidian"}, {"t": "cenit"}
    assert m.sincronizar()[0].conflictos == ["a"]
    assert j.md["a"] == {"t": "obsidian"} and j.db["a"] == {"t": "cenit"}
    assert m.sincronizar()[0].conflictos == []            # no se duplica mientras esté abierto
    (c,) = m.conflictos()
    assert c["md"] == {"t": "obsidian"} and c["db"] == {"t": "cenit"}
    m.resolver(c["id"], "db")
    assert j.md["a"] == j.db["a"] == {"t": "cenit"} and m.conflictos() == []
    assert m.sincronizar()[0].como_dict()["a_md"] == []


def test_conflicto_borrado_contra_edicion(motor):
    m, j = motor
    j.md["a"] = {"t": 1}
    m.sincronizar()
    del j.md["a"]
    j.db["a"] = {"t": 2}
    assert m.sincronizar()[0].conflictos == ["a"]
    m.resolver(m.conflictos()[0]["id"], "md")
    assert "a" not in j.db and "a" not in j.md


def test_errores(motor):
    m, _ = motor
    with pytest.raises(NoEncontrado):
        m.sincronizar("otra")
    with pytest.raises(Invalido):
        m.resolver(1, "ambos")
    with pytest.raises(NoEncontrado):
        m.resolver(999, "md")
