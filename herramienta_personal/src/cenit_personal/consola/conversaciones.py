"""Conversaciones guardadas: cada chat de CENIT y cada hilo de la Console queda en SQLite para
revisarlo, buscarlo o continuarlo después (*Repository*).

Antes vivían en el localStorage del navegador: se perdían al borrar sus datos, no se veían desde
otro dispositivo y solo quedaban los últimos 40 mensajes. Viven en ~/.cenit (no en el vault ni en git).
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Iterator

from ..nucleo.db import BaseDatos
from ..nucleo.errores import Invalido, NoEncontrado

TIPOS = ("chat", "consola")
MAX_CONTENIDO = 200_000


def _ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def titulo_de(texto: str) -> str:
    t = " ".join(texto.split())
    return (t[:77] + "…") if len(t) > 80 else (t or "Conversación")


class RepoConversaciones:
    def __init__(self, db: BaseDatos) -> None:
        self.db = db

    def existe(self, cid: str) -> bool:
        return bool(self.db.consultar("SELECT 1 FROM conversaciones WHERE id = ?", (cid,)))

    def crear(self, tipo: str, titulo: str) -> str:
        if tipo not in TIPOS:
            raise Invalido(f"Tipo de conversación inválido: {tipo}")
        cid, ahora = uuid.uuid4().hex, _ahora()
        with self.db.transaccion() as con:
            con.execute("INSERT INTO conversaciones VALUES (?,?,?,?,?)", (cid, tipo, titulo_de(titulo), ahora, ahora))
        return cid

    def agregar(self, cid: str, rol: str, contenido: str, fuentes: list[dict] | None = None) -> None:
        if not self.existe(cid):
            raise NoEncontrado(f"No existe la conversación {cid}.")
        ahora = _ahora()
        with self.db.transaccion() as con:
            con.execute("INSERT INTO mensajes (conversacion_id, rol, contenido, fuentes, creado) VALUES (?,?,?,?,?)",
                        (cid, rol, contenido[:MAX_CONTENIDO], json.dumps(fuentes or [], ensure_ascii=False), ahora))
            con.execute("UPDATE conversaciones SET actualizada = ? WHERE id = ?", (ahora, cid))

    def listar(self, tipo: str | None = None, q: str = "", limite: int = 100) -> list[dict]:
        sql = ("SELECT c.id, c.tipo, c.titulo, c.creada, c.actualizada, COUNT(m.id) AS n "
               "FROM conversaciones c LEFT JOIN mensajes m ON m.conversacion_id = c.id WHERE 1=1")
        params: list = []
        if tipo:
            sql += " AND c.tipo = ?"
            params.append(tipo)
        if q.strip():
            sql += (" AND (c.titulo LIKE ? OR EXISTS (SELECT 1 FROM mensajes x WHERE x.conversacion_id = c.id "
                    "AND x.contenido LIKE ?))")
            patron = "%" + q.strip().replace("%", "").replace("_", "")[:100] + "%"
            params += [patron, patron]
        sql += " GROUP BY c.id ORDER BY c.actualizada DESC LIMIT ?"
        params.append(limite)
        return [dict(r) for r in self.db.consultar(sql, tuple(params))]

    def obtener(self, cid: str) -> dict:
        filas = self.db.consultar("SELECT * FROM conversaciones WHERE id = ?", (cid,))
        if not filas:
            raise NoEncontrado(f"No existe la conversación {cid}.")
        mensajes = [{"rol": m["rol"], "contenido": m["contenido"], "fuentes": json.loads(m["fuentes"]), "creado": m["creado"]}
                    for m in self.db.consultar("SELECT * FROM mensajes WHERE conversacion_id = ? ORDER BY id", (cid,))]
        return {**dict(filas[0]), "mensajes": mensajes}

    def borrar(self, cid: str) -> None:
        if not self.existe(cid):
            raise NoEncontrado(f"No existe la conversación {cid}.")
        with self.db.transaccion() as con:
            con.execute("DELETE FROM conversaciones WHERE id = ?", (cid,))   # ON DELETE CASCADE borra los mensajes

    def importar(self, tipo: str, mensajes: list[dict]) -> str:
        """Guarda de una vez una conversación que vivía solo en el navegador."""
        primero = next((m["contenido"] for m in mensajes if m["rol"] == "user"), "Conversación importada")
        cid = self.crear(tipo, primero)
        for m in mensajes:
            self.agregar(cid, m["rol"], m["contenido"], m.get("fuentes"))
        return cid

    def asegurar(self, cid: str | None, tipo: str, primer_texto: str) -> str:
        """Devuelve un id válido: el recibido si existe; si no, una conversación nueva."""
        return cid if cid and self.existe(cid) else self.crear(tipo, primer_texto)


class Grabadora:
    """Guarda cada turno mientras se transmite. La respuesta se escribe al cerrar el stream, en un
    `finally`: si la conexión se corta a mitad, queda lo que alcanzó a llegar (marcado como cortado)."""

    def __init__(self, repo: RepoConversaciones) -> None:
        self.repo = repo

    def chat(self, cid: str | None, pregunta: str, flujo: Iterator[str], fuentes: list[dict]) -> tuple[str, Iterator[str]]:
        cid = self.repo.asegurar(cid, "chat", pregunta)
        self.repo.agregar(cid, "user", pregunta)
        fuentes_min = [{"nombre": f["nombre"], "ruta": f["ruta"]} for f in fuentes]

        def grabar() -> Iterator[str]:
            partes: list[str] = []
            completo = False
            try:
                for trozo in flujo:
                    partes.append(trozo)
                    yield trozo
                completo = True
            finally:
                texto = "".join(partes) + ("" if completo else "\n\n_(respuesta cortada)_")
                if texto.strip():
                    self.repo.agregar(cid, "assistant", texto, fuentes_min)

        return cid, grabar()

    def consola(self, cid: str | None, texto: str, eventos: Iterator[dict]) -> Iterator[dict]:
        cid = self.repo.asegurar(cid, "consola", texto)
        self.repo.agregar(cid, "user", texto)
        yield {"tipo": "hilo", "id": cid}
        partes: list[str] = []
        final = None
        try:
            for e in eventos:
                if e.get("tipo") == "texto":
                    partes.append(e["t"])
                elif e.get("tipo") == "fin":
                    final = e.get("respuesta") or None
                yield e
        finally:
            texto_resp = final or "".join(partes)
            if texto_resp.strip():
                self.repo.agregar(cid, "assistant", texto_resp)
