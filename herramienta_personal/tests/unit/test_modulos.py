"""Servicios de cada módulo sobre el vault temporal (sin red, sin agy, sin Laya)."""
from __future__ import annotations

import json
from datetime import date, datetime

import pytest

from cenit_personal.agenda.calendario import SinCalendario
from cenit_personal.agenda.ritmo import bloques_de
from cenit_personal.analisis.calibracion import aplicar, ece, grupo, pav
from cenit_personal.analisis.log import frases, por_secciones
from cenit_personal.consola.modelos.agy import OpcionesAgy, TraductorEventos
from cenit_personal.consola.modelos.cuotas import RegistroCuotas, segundos_reinicio
from cenit_personal.consola.restauracion import PoliticaPermisos
from cenit_personal.contenedor import construir
from cenit_personal.nucleo.errores import Expirado, Invalido, NoEncontrado


@pytest.fixture
def c(ajustes, db):
    return construir(ajustes, db=db, calendario=SinCalendario())


# ---------------------------------------------------------------- tablero
def test_tablero_y_privacidad_de_frentes(c):
    t = c.tablero.tablero()
    assert t["wip"] == 1 and t["limite"] == 3          # xtf-semillero es laboral: no cuenta
    sab = next(p for p in t["pilares"] if p["id"] == "sabiduria")
    assert sab["opcion"] == "Escribir el esquema del post 1"


def test_cambiar_frente_escribe_progress(c, boveda):
    c.tablero.cambiar_frente("jardin", estado="espera")
    assert "estado: espera" in boveda.leer("01-Proyectos/jardin/progress.md")
    with pytest.raises(Invalido):
        c.tablero.cambiar_frente("jardin", estado="inventado")
    with pytest.raises(NoEncontrado):
        c.tablero.cambiar_frente("no-existe", estado="activo")


# ---------------------------------------------------------------- estudio + sync
def test_estudio_lee_plan_y_sesiones(c):
    e = c.estudio.leer()
    assert [x["texto"] for x in e["cursos"]] == ["Python Avanzado (~10 h)", "Git y GitHub: fundamentos"]
    assert e["por_curso"] == {"Python Avanzado": 25}


def test_estudio_write_through_al_markdown(c, boveda):
    c.estudio.agregar("cursos", "Docker: Fundamentos")
    c.estudio.marcar("cursos", 0, True)
    plan = boveda.leer("03-Recursos/aprendizaje/plan-estudio.md")
    assert "- [x] Python Avanzado (~10 h)" in plan and "- [ ] Docker: Fundamentos" in plan
    assert "> Nota de cabecera que no se toca." in plan and "## Tareas" in plan


def test_edicion_en_obsidian_llega_a_la_base(c, boveda):
    c.estudio.leer()
    ruta = "03-Recursos/aprendizaje/plan-estudio.md"
    boveda.escribir(ruta, boveda.leer(ruta).replace("- [ ] Python Avanzado", "- [x] Python Avanzado"))
    assert c.estudio.leer()["cursos"][0]["hecho"] is True


def test_conflicto_visible_y_resoluble(c, boveda):
    c.estudio.leer()
    ruta = "03-Recursos/aprendizaje/plan-estudio.md"
    boveda.escribir(ruta, boveda.leer(ruta).replace("- [ ] Ver el primer video", "- [x] Ver el primer video"))
    clave = c.estudio.listas["tareas"].items()[0]["clave"]
    c.estudio.listas["tareas"].escribir_db({clave: {"texto": "Ver el primer video (20 min)", "hecho": False, "orden": 5}})
    estado = c.estudio.leer()
    assert estado["conflictos"] and estado["conflictos"][0]["entidad"] == "tareas"
    (conf,) = c.sync.conflictos()
    c.sync.resolver(conf["id"], "md")
    assert c.estudio.leer()["tareas"][0]["hecho"] is True and c.sync.conflictos() == []


def test_sesion_se_escribe_en_el_diario(c, boveda):
    r = c.estudio.registrar_sesion(50, "Docker", "Volúmenes (cap. 3)", "avanzar", ahora=datetime(2026, 11, 25, 9, 5))
    diario = boveda.leer("05-Diario/2026-11-25.md")
    assert "- ⏱ 50 min · avanzar · Docker — Volúmenes [cap. 3] (09:05)" in diario
    assert diario.index("(07:10)") < diario.index("(09:05)")   # ordenadas por hora
    assert "## Notas e ideas" in diario and r["ruta"] == "05-Diario/2026-11-25.md"
    with pytest.raises(Invalido):
        c.estudio.registrar_sesion(0, "x", "", "avanzar")


def test_nota_de_estudio_no_pisa_y_se_enlaza(c, boveda):
    a = c.estudio.guardar_nota("Patrón Repository", "Python", "contenido")
    b = c.estudio.guardar_nota("Patrón Repository", "Python", "otro")
    assert a != b and b.endswith("-2.md")
    assert "[[" + a.rsplit("/", 1)[1][:-3] + "]]" in boveda.leer("03-Recursos/aprendizaje/plan-estudio.md")


# ---------------------------------------------------------------- agenda
def test_ritmo_desde_agents():
    from tests.conftest import AGENTS
    lunes = bloques_de(AGENTS, date(2026, 11, 23))
    assert [b.inicio for b in lunes] == ["06:30", "08:30", "20:00", "22:15"]
    assert lunes[0].titulo == "Ventana de oro personal"
    assert any(b.titulo.startswith("Procedimiento") for b in bloques_de(AGENTS, date(2026, 11, 28)))


def test_eventos_markdown_ida_y_vuelta(c, boveda):
    r = c.agenda.crear("2026-12-01", "Revisar PR", "09:00", "10:00", "creacion", 15)
    archivo = boveda.leer("00-Meta/agenda/2026-12.md")
    assert f"- 2026-12-01 09:00–10:00 · Revisar PR · #creacion · ⏰15 ^{r['clave']}" in archivo
    boveda.escribir("00-Meta/agenda/2026-12.md", archivo.replace("Revisar PR", "Revisar PR 42"))
    assert c.agenda.dia(date(2026, 12, 1))["eventos"][0]["titulo"] == "Revisar PR 42"
    c.agenda.borrar(r["clave"])
    assert "^" + r["clave"] not in boveda.leer("00-Meta/agenda/2026-12.md")
    with pytest.raises(Invalido):
        c.agenda.crear("2026-12-01", "x", "10:00", "09:00")


def test_recordatorios_proximos(c):
    c.agenda.crear("2026-12-01", "Llamada", "10:00", "", "", 15)
    ahora = datetime(2026, 12, 1, 9, 40)
    assert [e["titulo"] for e in c.agenda.proximos(10, ahora)] == ["Llamada"]
    assert c.agenda.proximos(2, ahora) == []


def test_linea_de_tiempo(c):
    l = c.agenda.linea_tiempo(date(2026, 11, 25))
    assert l["diario"]["Victorias"] == ["Terminé la consola"] and l["sesiones"][0]["minutos"] == 25


# ---------------------------------------------------------------- análisis
def test_lupa_armar_analizar_ensamblar(c):
    a = c.lupa.armar("¿Qué estudio hoy en la ventana de oro?", [("A", "uno\n\ndos ventana de oro"), ("B", "Nunca escribas credenciales.")],
                     {"destino": "chat"})
    r = c.lupa.analizar(a["prompt"])
    assert r["motor"] == "reglas" and max(i["p"] for i in r["items"]) > 0
    assert c.lupa.ensamblar(a["prompt"], ["0.0"], []) == "dos ventana de oro\n\nNunca escribas credenciales."
    with pytest.raises(Invalido):
        c.lupa.ensamblar(a["prompt"], ["1.0"], [])           # 🔒 sin desbloquear
    with pytest.raises(Invalido):
        c.lupa.ensamblar(a["prompt"], ["9.9"], [])
    with pytest.raises(Expirado):
        c.lupa.analizar("0" * 32)


def test_calibracion_por_correcciones(c):
    a = c.lupa.armar("x", [("A", "uno")], {})
    # Orden mezclado (7·k mod 30): el 20 % reservado cae dentro del rango visto. La isotónica no
    # extrapola; con datos ordenados, el tramo final quedaría fuera de la curva.
    for k in ((7 * j) % 30 for j in range(30)):
        res = c.lupa.corregir(a["prompt"], "0.0", "reglas", k / 30, 0.5 + k / 60)
    assert res["faltan_para_calibrar"] == 0 and c.calibracion.curva("reglas")
    inf = c.calibracion.informe("reglas")
    assert inf["ece_prueba_despues"] <= inf["ece_prueba_antes"] + 1e-9


def test_importar_correcciones_de_la_consola_anterior(c, tmp_path):
    f = tmp_path / "cal.jsonl"
    fila = {"fecha": "2026-11-26T17:00:00", "motor": "reglas", "nivel": "parrafo", "pregunta": "q", "texto": "t",
            "crudo": 0.16, "p_moshe": 0.95, "grupo_moshe": 10}
    f.write_text(json.dumps(fila) + "\n{roto\n", encoding="utf-8")
    assert c.calibracion.importar_jsonl(f) == 1
    assert c.calibracion.importar_jsonl(f) == 0          # idempotente
    assert c.calibracion.contar("reglas") == 1


def test_calibracion_pura():
    assert [grupo(x) for x in (0, 0.299, 0.3, 1)] == [1, 3, 4, 10]
    curva = pav([(0.1, 0.5), (0.2, 0.3), (0.9, 0.9)])
    assert all(b >= a for a, b in zip([aplicar(curva, x / 10) for x in range(11)], [aplicar(curva, x / 10) for x in range(1, 12)]))
    assert ece([(0.05, 0.05)]) == 0


def test_log_clasifica_y_confirma(c):
    r = c.log.clasificar("- Terminé y envié el informe\n- Me bloqueé con un error de Docker")
    secciones = [f["seccion"] for f in r["frases"]]
    assert secciones == ["Enviado / terminado", "Fricciones"] and r["motor"] == "reglas"
    filas = [{"frase": f["frase"], "propuesta": f["seccion"], "seccion": f["seccion"], "p": f["p"]} for f in r["frases"]]
    assert c.log.confirmar("reglas", filas)["guardados"] == 2
    assert frases("a. B.") == ["a. B."] and "**Fricciones**" in por_secciones([{"frase": "x", "seccion": "Fricciones"}])


# ---------------------------------------------------------------- consola (sin lanzar procesos)
def test_traductor_de_eventos_agy(tmp_path):
    t = TraductorEventos(tmp_path)
    assert t.traducir('{"event":"step_update","step_update":{"step_type":"agent_response","text_delta":"Hola"}}') == {"tipo": "texto", "t": "Hola"}
    fin = t.traducir(json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "ok", "usage": {"total_tokens": 9}}}))
    assert fin["tipo"] == "fin" and fin["tokens"] == 9
    cuota = t.traducir("error: Individual quota reached. Resets in 2h3m")
    assert cuota == {"tipo": "cuota", "segundos": 7380, "t": "error: Individual quota reached. Resets in 2h3m"}
    assert t.traducir("RESOURCE_EXHAUSTED otra vez") is None          # se avisa una sola vez
    assert segundos_reinicio("sin dato") == 3600


def test_opciones_agy_nunca_saltan_permisos(tmp_path):
    args = OpcionesAgy(modo="normal", modelo="claude-sonnet-4-6", esfuerzo="low").argumentos(tmp_path / "agy.exe", "hola")
    assert "--sandbox" in args and "--dangerously-skip-permissions" not in args
    assert "--mode" not in args and "--effort" not in args            # Claude rechaza --effort
    with pytest.raises(Invalido):
        OpcionesAgy(modo="auto").argumentos(tmp_path / "agy.exe", "x")
    with pytest.raises(Invalido):
        OpcionesAgy(conversacion="no-es-uuid").argumentos(tmp_path / "agy.exe", "x")


def test_cuotas_circuit_breaker(tmp_path):
    r = RegistroCuotas(tmp_path / "cuotas.json", ["a", "b"])
    r.bloquear("a", 3600)
    assert r.libres() == ["b"] and not r.estado()[0]["libre"]


def test_politica_y_restauracion(c, boveda):
    pol = PoliticaPermisos.para("total", {"editar": True})
    assert pol.permite("editar") and not pol.permite("borrar") and PoliticaPermisos.para("plan", {}).escribe is False
    puntos = c.consola.puntos
    pid = puntos.crear()
    boveda.escribir("nuevo.md", "x")
    boveda.ruta("AGENTS.md").unlink()
    quedan, revertidos = puntos.hacer_cumplir(pid, pol)
    assert {r["ruta"] for r in revertidos} == {"nuevo.md", "AGENTS.md"} and quedan == []
    assert boveda.existe("AGENTS.md") and not boveda.existe("nuevo.md")
    with pytest.raises(Expirado):
        puntos.revertir("f" * 32, ["x"])


class AgyFalso:
    """Doble de prueba del relevo de Antigravity: escribe en el vault como lo haría el agente."""

    def __init__(self, boveda, eventos_extra=()):
        self.boveda, self.opciones, self.extra = boveda, [], list(eventos_extra)

    def eventos(self, prompt, op):
        self.opciones.append(op)
        self.boveda.escribir("01-Proyectos/jardin/progress.md", self.boveda.leer("01-Proyectos/jardin/progress.md") + "\nnota\n")
        self.boveda.escribir("borrador.md", "nuevo")
        self.boveda.escribir("01-Proyectos/xtf-semillero/progress.md", "tocado")
        yield {"tipo": "texto", "t": "hecho"}
        yield from self.extra
        yield {"tipo": "fin", "conversacion": None, "estado": "SUCCESS", "tokens": 5, "respuesta": "hecho"}


def test_console_turno_completo_con_checklist(c, boveda, monkeypatch):
    falso = AgyFalso(boveda, [{"tipo": "relevo", "t": "Sonnet sin cuota"}])
    monkeypatch.setattr(c.consola, "relevo", falso)
    monkeypatch.setattr(c.consola.proceso, "disponible", lambda: True)
    eventos = list(c.consola.ejecutar("edita", "total", permisos={"editar": True, "crear": False, "xertify": False}))
    tipos = [e["tipo"] for e in eventos]
    assert tipos[0] == "punto" and tipos[-1] == "cambios" and {"tipo": "error", "t": "↪ Sonnet sin cuota"} in eventos
    fin = eventos[-1]
    assert [x["ruta"] for x in fin["lista"]] == ["01-Proyectos/jardin/progress.md"]           # lo autorizado queda
    assert {r["ruta"] for r in fin["revertidos"]} == {"borrador.md", "01-Proyectos/xtf-semillero/progress.md"}
    assert not boveda.existe("borrador.md") and falso.opciones[0].modo == "accept-edits"
    assert c.consola.revertir(fin["punto"], ["01-Proyectos/jardin/progress.md"]) == ["01-Proyectos/jardin/progress.md"]
    # Solo leer: sin punto de restauración; con comandos: modo normal de agy.
    assert [e["tipo"] for e in c.consola.ejecutar("lee", "plan")][0] == "texto"
    list(c.consola.ejecutar("x", "total", permisos={"comandos": True, "editar": True, "crear": True, "xertify": True}))
    assert falso.opciones[-1].modo == "normal"


def test_console_con_prompt_de_la_lupa(c, boveda, monkeypatch):
    monkeypatch.setattr(c.consola, "relevo", AgyFalso(boveda))
    monkeypatch.setattr(c.consola.proceso, "disponible", lambda: True)
    bloques, politica = c.consola.bloques("hola", "plan", {})
    pid = c.lupa.armar("hola", bloques, {"destino": "consola", "modo": "plan", "permisos": {}})["prompt"]
    eventos = list(c.consola.ejecutar("ignorado", "total", permisos={"borrar": True}, prompt=pid))
    assert eventos[0]["tipo"] == "texto"          # el modo sale de lo guardado al armar (plan), no del cliente
    chat = c.lupa.armar("x", [("A", "y")], {"destino": "chat"})["prompt"]
    with pytest.raises(Invalido):
        c.consola.ejecutar("x", prompt=chat)


def test_chat_sin_modelo_responde_el_tablero(c):
    modelo, fuentes, flujo = c.chat.conversar([{"role": "user", "content": "ventana de oro"}])
    assert modelo.nombre == "sin modelo" and "Opción para hoy" in "".join(flujo)
    assert [f["ruta"] for f in fuentes] == ["AGENTS.md"]


def test_herramientas_catalogo_cerrado_y_ejecutable_propio(boveda, tmp_path):
    import sys

    from cenit_personal.consola.herramientas import CATALOGO, Comando, Herramientas
    assert CATALOGO["pruebas"].en_paquete and CATALOGO["pruebas"].ejecutable == sys.executable
    eco = Comando("eco", "prueba", ("-c", "import os; print(os.getcwd())"), ejecutable=sys.executable, en_paquete=True)
    h = Herramientas(boveda.raiz, {"eco": eco}, raiz_paquete=tmp_path)
    r = h.ejecutar("eco")
    assert r.fallo is None and r.salida == str(tmp_path)       # corre en la carpeta del paquete
    with pytest.raises(NoEncontrado):
        h.ejecutar("rm")


def test_diario_aplicar(c, boveda):
    rel = c.diario.aplicar("una nota")
    assert "## Nota de CENIT" in boveda.leer(rel)
    with pytest.raises(Invalido):
        c.diario.aplicar("   ")


# ---------------------------------------------------------------- conversaciones guardadas
def test_conversaciones_guardar_listar_buscar_borrar(c):
    cid, flujo = c.grabadora.chat(None, "¿Qué estudio hoy?", iter(["Python ", "Avanzado"]), [{"nombre": "plan", "ruta": "p.md", "extracto": "x"}])
    assert "".join(flujo) == "Python Avanzado"
    conv = c.conversaciones.obtener(cid)
    assert [m["rol"] for m in conv["mensajes"]] == ["user", "assistant"]
    assert conv["mensajes"][1]["contenido"] == "Python Avanzado" and conv["mensajes"][1]["fuentes"] == [{"nombre": "plan", "ruta": "p.md"}]
    mismo, flujo2 = c.grabadora.chat(cid, "¿Y mañana?", iter(["Docker"]), [])
    list(flujo2)
    assert mismo == cid and len(c.conversaciones.obtener(cid)["mensajes"]) == 4      # continúa la misma
    assert [x["id"] for x in c.conversaciones.listar(q="Docker")] == [cid]           # busca dentro de mensajes
    assert c.conversaciones.listar(q="nada-de-esto") == []
    c.conversaciones.borrar(cid)
    with pytest.raises(NoEncontrado):
        c.conversaciones.obtener(cid)


def test_conversacion_cortada_guarda_lo_que_llego(c):
    def flujo():
        yield "parte 1"
        raise ConnectionError("se cortó")
    cid, f = c.grabadora.chat(None, "hola", flujo(), [])
    with pytest.raises(ConnectionError):
        list(f)
    assert "respuesta cortada" in c.conversaciones.obtener(cid)["mensajes"][1]["contenido"]


def test_consola_guarda_la_respuesta_final(c):
    eventos = iter([{"tipo": "texto", "t": "par"}, {"tipo": "fin", "respuesta": "respuesta final completa"}])
    salida = list(c.grabadora.consola(None, "lee mi diario", eventos))
    assert salida[0]["tipo"] == "hilo"
    conv = c.conversaciones.obtener(salida[0]["id"])
    assert conv["tipo"] == "consola" and conv["mensajes"][1]["contenido"] == "respuesta final completa"


def test_importar_conversacion_del_navegador(c):
    cid = c.conversaciones.importar("chat", [{"rol": "user", "contenido": "hola"}, {"rol": "assistant", "contenido": "qué tal"}])
    assert c.conversaciones.obtener(cid)["titulo"] == "hola"
