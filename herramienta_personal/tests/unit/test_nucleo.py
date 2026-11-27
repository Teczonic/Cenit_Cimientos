from __future__ import annotations

import time

import pytest

from cenit_personal.nucleo.boveda import markdown as md
from cenit_personal.nucleo.boveda.indice import IndiceVault
from cenit_personal.nucleo.boveda.privacidad import es_xertify
from cenit_personal.nucleo.cache import CachePorMtime, CacheTTL
from cenit_personal.nucleo.errores import Invalido


# ---------------------------------------------------------------- base de datos
def test_migrar_es_idempotente(db):
    assert db.version() == 2
    assert db.migrar() == []


def test_transaccion_hace_rollback_si_falla(db):
    with pytest.raises(RuntimeError):
        with db.transaccion() as con:
            con.execute("INSERT INTO cursos VALUES ('a', 'A', 0, 0)")
            raise RuntimeError("boom")
    assert db.consultar("SELECT COUNT(*) AS n FROM cursos")[0]["n"] == 0


# ---------------------------------------------------------------- bóveda
def test_boveda_rechaza_rutas_fuera(boveda):
    with pytest.raises(Invalido):
        boveda.ruta("../fuera.md")


def test_escritura_atomica_y_crear_sin_pisar(boveda):
    assert boveda.crear_sin_pisar("03-Recursos/x.md", "uno") == "03-Recursos/x.md"
    assert boveda.crear_sin_pisar("03-Recursos/x.md", "dos") == "03-Recursos/x-2.md"
    assert boveda.leer("03-Recursos/x.md") == "uno"
    assert not list(boveda.raiz.rglob(".cenit-*.tmp"))


# ---------------------------------------------------------------- markdown
def test_frontmatter_y_campos(boveda):
    texto = boveda.leer("01-Proyectos/jardin/progress.md")
    doc = md.Documento.desde_texto(texto)
    assert doc.frontmatter["estado"] == "activo"
    nuevo = md.con_campos(texto, {"estado": "espera", "pilar": "sabiduria"})
    fm = md.Documento.desde_texto(nuevo).frontmatter
    assert fm["estado"] == "espera" and fm["pilar"] == "sabiduria" and fm["responsable"] == "moshe"
    assert nuevo.endswith("# Jardín — Progreso\n")


def test_secciones_y_casillas(boveda):
    texto = boveda.leer("03-Recursos/aprendizaje/plan-estudio.md")
    cursos = md.casillas(md.lineas_de_seccion(texto, "## Cursos"))
    assert [c.hecha for c in cursos] == [False, True]
    lineas = md.lineas_de_seccion(texto, "## Cursos")
    nuevo = md.reemplazar_seccion(texto, "## Cursos", md.con_casillas(lineas, cursos + [md.Casilla("Docker", False)]))
    assert "- [ ] Docker" in nuevo and "## Tareas" in nuevo and "> Nota de cabecera" in nuevo
    assert md.casillas(md.lineas_de_seccion(nuevo, "## Tareas"))[0].texto == "Ver el primer video (20 min)"


def test_wikilinks():
    assert md.wikilinks("ver [[a/b|alias]] y [[c#titulo]]") == ["b", "c"]


def test_privacidad():
    assert es_xertify("01-Proyectos/xtf-semillero/progress.md")
    assert es_xertify("03-Recursos/semillero-arquitectura.md")
    assert es_xertify("x.md", "---\narea: trabajo-xertify\n---")
    assert not es_xertify("01-Proyectos/jardin/progress.md", "area: aprendizaje")


# ---------------------------------------------------------------- caché
def test_cache_por_mtime(boveda):
    lecturas = []
    cache = CachePorMtime(lambda p: lecturas.append(p) or p.read_text(encoding="utf-8"))
    ruta = boveda.ruta("AGENTS.md")
    cache.obtener(ruta), cache.obtener(ruta)
    assert len(lecturas) == 1 and cache.aciertos == 1
    time.sleep(0.01)
    ruta.write_text("cambió", encoding="utf-8")
    assert cache.obtener(ruta) == "cambió" and len(lecturas) == 2


def test_cache_ttl():
    cache, llamadas = CacheTTL(60), []
    for _ in range(3):
        cache.obtener("k", lambda: llamadas.append(1) or 42)
    assert len(llamadas) == 1
    cache.invalidar("k")
    cache.obtener("k", lambda: llamadas.append(1) or 42)
    assert len(llamadas) == 2


# ---------------------------------------------------------------- índice
def test_indice_incremental_y_privacidad(db, boveda):
    indice = IndiceVault(db, boveda)
    primero = indice.actualizar()
    assert primero["nuevas_o_cambiadas"] == primero["total"] == 6
    assert indice.actualizar()["nuevas_o_cambiadas"] == 0
    assert [r.ruta for r in indice.buscar("ventana de oro")] == ["AGENTS.md"]
    assert indice.buscar("semillero progreso") == [] or all("xtf-" not in r.ruta for r in indice.buscar("progreso"))
    assert any("xtf-" in r.ruta for r in indice.buscar("progreso", incluir_xertify=True))
    boveda.ruta("AGENTS.md").unlink()
    assert indice.actualizar()["quitadas"] == 1
