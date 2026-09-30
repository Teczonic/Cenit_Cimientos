"""Interfaz de línea de comandos del explicador de errores de endpoint."""

from __future__ import annotations

import argparse
import random
import sys

from errores_endpoint.catalogo import HTTP_STATUSES, familia_de
from errores_endpoint.diagnostico import diagnosticar, plan_de_accion
from errores_endpoint.explicador import (
    ficha_codigo,
    ficha_fallo,
    render_diagnostico,
    tabla_codigos,
    tabla_fallos,
    tabla_familias,
)
from errores_endpoint.fallos_transporte import FALLOS_TRANSPORTE, buscar_fallos
from errores_endpoint.ollama import ClienteOllama, OllamaNoDisponible
from errores_endpoint.servidor import Ajustes, servir

SEPARADOR = "-" * 78


def _imprimir(*bloques: str) -> None:
    print("\n".join(bloques))


def _profundizar(tema: str, contexto: str, modelo: str | None, base_url: str | None) -> int:
    """Consulta a Ollama y devuelve el código de salida del proceso."""
    cliente = ClienteOllama(base_url=base_url)
    try:
        print(SEPARADOR)
        print("Consultando a Ollama en local (la primera respuesta tarda)...", flush=True)
        print(cliente.profundizar(tema, contexto, modelo))
    except OllamaNoDisponible as exc:
        print(f"\n[IA no disponible] {exc}", file=sys.stderr)
        return 1
    return 0


def _contexto_de_codigo(code: int) -> tuple[str, str]:
    item = HTTP_STATUSES[code]
    tema = (
        f"Explica en profundidad el error HTTP {item.code} {item.name} en una API REST: "
        "causas frecuentes, cómo reproducirlo y cómo evitarlo."
    )
    contexto = (
        f"Definición del glosario: {item.description}\n"
        f"Uso habitual en APIs: {item.api_usage}\n"
        f"Cuándo usarlo: {item.when_to_use}\n"
        f"Acción recomendada: {item.action}"
    )
    return tema, contexto


def cmd_explicar(args) -> int:
    code = args.codigo
    if code in HTTP_STATUSES:
        _imprimir(ficha_codigo(HTTP_STATUSES[code], con_ejemplo=not args.sin_ejemplo))
        if args.ia:
            tema, contexto = _contexto_de_codigo(code)
            return _profundizar(tema, contexto, args.modelo, args.url_ollama)
        return 0

    familia = familia_de(code)
    if not familia:
        print(f"{code} no es un código HTTP válido (van de 100 a 599).", file=sys.stderr)
        return 2

    nombre, descripcion = familia
    print(f"El código {code} no está en el glosario del proyecto.")
    print(f"Pertenece a la familia {code // 100}xx ({nombre}): {descripcion}")
    print("\nCódigos de esa familia que sí documenta el glosario:")
    print(tabla_codigos(familia=code // 100))
    return 0


def cmd_listar(args) -> int:
    if args.fallos:
        _imprimir(tabla_fallos())
        return 0
    if args.familias:
        _imprimir(tabla_familias())
        return 0
    _imprimir(tabla_codigos(familia=args.familia))
    return 0


def cmd_buscar(args) -> int:
    consulta = " ".join(args.texto)
    diag = diagnosticar(consulta, limite=args.limite)
    if diag.vacio:
        print(f"Sin coincidencias para: {consulta}")
        print("Prueba con un código (404), una frase (token expirado) o una línea de log.")
        return 1

    for item in diag.codigos:
        _imprimir(ficha_codigo(item, con_ejemplo=False), SEPARADOR)
    for fallo in diag.fallos:
        _imprimir(ficha_fallo(fallo), SEPARADOR)
    return 0


def cmd_diagnosticar(args) -> int:
    consulta = " ".join(args.sintoma)
    diag = diagnosticar(consulta, limite=args.limite)
    _imprimir(render_diagnostico(diag))
    if args.ia:
        tema = (
            "Diagnostica este fallo al llamar un endpoint y propón los siguientes pasos "
            "concretos, en orden de probabilidad."
        )
        contexto = (
            f"Síntoma reportado: {consulta}\n"
            f"Coincidencias del catálogo: {diag.resumen}\n"
            f"Plan de acción ya sugerido: {'; '.join(plan_de_accion(diag))}"
        )
        return _profundizar(tema, contexto, args.modelo, args.url_ollama)
    return 0


def cmd_fallo(args) -> int:
    clave = args.clave.lower()
    fallo = FALLOS_TRANSPORTE.get(clave)
    if not fallo:
        coincidencias = buscar_fallos(args.clave, limite=3)
        if not coincidencias:
            print(f"No conozco el fallo '{args.clave}'.", file=sys.stderr)
            _imprimir(tabla_fallos())
            return 2
        fallo = coincidencias[0]

    _imprimir(ficha_fallo(fallo))
    if args.ia:
        tema = f"Explica en profundidad el fallo de endpoint '{fallo.nombre}' ({fallo.capa})."
        contexto = (
            f"Síntoma: {fallo.sintoma}\nCausa habitual: {fallo.causa}\n"
            f"Cómo distinguirlo: {fallo.distincion}\n"
            f"Comprobaciones conocidas: {'; '.join(fallo.comprobaciones)}"
        )
        return _profundizar(tema, contexto, args.modelo, args.url_ollama)
    return 0


def cmd_quiz(args) -> int:
    """Práctica corta: dado el escenario, adivinar el código correcto."""
    codigos = [item for item in HTTP_STATUSES.values() if item.code >= 400] \
        if args.solo_errores else list(HTTP_STATUSES.values())
    preguntas = random.sample(codigos, min(args.cantidad, len(codigos)))

    aciertos = 0
    for numero, item in enumerate(preguntas, start=1):
        print(f"\n{numero}/{len(preguntas)} · {item.when_to_use}")
        try:
            respuesta = input("¿Qué código corresponde? ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nQuiz interrumpido.")
            return 1
        if respuesta == str(item.code):
            aciertos += 1
            print(f"Correcto: {item.code} {item.name}.")
        else:
            print(f"Era {item.code} {item.name}. {item.description}")

    print(f"\nResultado: {aciertos} de {len(preguntas)}.")
    return 0


def cmd_web(args) -> int:
    """Levanta Status_Coding.html en un servidor local de solo lectura."""
    return servir(
        puerto=args.puerto,
        ajustes=Ajustes(url_ollama=args.url_ollama, modelo=args.modelo),
        abrir=not args.sin_abrir,
    )


def cmd_ia(args) -> int:
    cliente = ClienteOllama(base_url=args.url_ollama)
    try:
        modelos = cliente.modelos()
    except OllamaNoDisponible as exc:
        print(f"[IA no disponible] {exc}", file=sys.stderr)
        return 1

    print(f"Ollama responde en {cliente.base_url}")
    if not modelos:
        print("No hay modelos de conversación instalados. Descarga uno con `ollama pull llama3.1`.")
        return 1
    print("Modelos disponibles:")
    for modelo in modelos:
        print(f"  - {modelo}")
    print(f"\nModelo por defecto: {cliente.modelo_por_defecto()}")
    print("Cámbialo con --modelo o con la variable de entorno OLLAMA_MODEL.")
    return 0


AYUDA_INTERACTIVA = """
Comandos: <código> | <síntoma o log> | fallos | familias | lista | ia | salir
Agrega ' ?' al final de una consulta para profundizar con Ollama. Ejemplo: 502 ?
""".strip()


def modo_interactivo(args) -> int:
    print("Explicador de errores de endpoint · glosario HTTP del proyecto")
    print(AYUDA_INTERACTIVA)
    while True:
        try:
            entrada = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not entrada:
            continue
        if entrada.lower() in ("salir", "exit", "quit", "q"):
            return 0
        if entrada.lower() in ("ayuda", "help", "?"):
            print(AYUDA_INTERACTIVA)
            continue
        if entrada.lower() == "fallos":
            _imprimir(tabla_fallos())
            continue
        if entrada.lower() == "familias":
            _imprimir(tabla_familias())
            continue
        if entrada.lower() in ("lista", "listar"):
            _imprimir(tabla_codigos())
            continue
        if entrada.lower() == "ia":
            cmd_ia(args)
            continue

        con_ia = entrada.endswith("?") and len(entrada) > 1
        consulta = entrada[:-1].strip() if con_ia else entrada

        if consulta.isdigit() and consulta in {str(c) for c in HTTP_STATUSES}:
            _imprimir(ficha_codigo(HTTP_STATUSES[int(consulta)]))
        else:
            _imprimir(render_diagnostico(diagnosticar(consulta)))

        if con_ia:
            if consulta.isdigit() and int(consulta) in HTTP_STATUSES:
                tema, contexto = _contexto_de_codigo(int(consulta))
            else:
                tema = "Diagnostica este fallo al llamar un endpoint y propón los siguientes pasos."
                contexto = f"Síntoma reportado: {consulta}"
            _profundizar(tema, contexto, args.modelo, args.url_ollama)


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="errores_endpoint",
        description="Explica los tipos de error de un endpoint: códigos HTTP del glosario "
                    "del proyecto y fallos de red que nunca devuelven un código.",
        epilog="Sin argumentos abre el modo interactivo.",
    )
    parser.add_argument("--modelo", help="Modelo de Ollama a usar con --ia.")
    parser.add_argument("--url-ollama", dest="url_ollama",
                        help="URL de Ollama (por defecto http://localhost:11434).")

    sub = parser.add_subparsers(dest="comando")

    def con_ia(sp):
        sp.add_argument("--ia", action="store_true",
                        help="Profundiza el tema con el modelo local de Ollama.")
        return sp

    p = con_ia(sub.add_parser("explicar", help="Explica un código HTTP del glosario."))
    p.add_argument("codigo", type=int)
    p.add_argument("--sin-ejemplo", action="store_true", help="Omite la respuesta de ejemplo.")
    p.set_defaults(func=cmd_explicar)

    p = sub.add_parser("listar", help="Lista el catálogo completo.")
    p.add_argument("--familia", type=int, choices=[1, 2, 3, 4, 5],
                   help="Filtra por familia (por ejemplo 4 para los 4xx).")
    p.add_argument("--fallos", action="store_true", help="Lista los fallos sin código HTTP.")
    p.add_argument("--familias", action="store_true", help="Resume las cinco familias.")
    p.set_defaults(func=cmd_listar)

    p = sub.add_parser("buscar", help="Busca por código, frase o línea de log.")
    p.add_argument("texto", nargs="+")
    p.add_argument("--limite", type=int, default=3)
    p.set_defaults(func=cmd_buscar)

    p = con_ia(sub.add_parser("diagnosticar", help="Analiza un síntoma y propone un plan."))
    p.add_argument("sintoma", nargs="+")
    p.add_argument("--limite", type=int, default=3)
    p.set_defaults(func=cmd_diagnosticar)

    p = con_ia(sub.add_parser("fallo", help="Explica un fallo de red, TLS, CORS o contrato."))
    p.add_argument("clave", help="Clave o nombre del fallo (por ejemplo cors o dns).")
    p.set_defaults(func=cmd_fallo)

    p = sub.add_parser("quiz", help="Practica el glosario con escenarios.")
    p.add_argument("-n", "--cantidad", type=int, default=5)
    p.add_argument("--solo-errores", action="store_true", help="Solo códigos 4xx y 5xx.")
    p.set_defaults(func=cmd_quiz)

    p = sub.add_parser("web", help="Abre Status_Coding.html en un servidor local.")
    p.add_argument("--puerto", type=int, default=8765, help="Puerto local (0 elige uno libre).")
    p.add_argument("--sin-abrir", action="store_true", help="No abre el navegador solo.")
    p.set_defaults(func=cmd_web)

    p = sub.add_parser("ia", help="Verifica el estado de Ollama y lista sus modelos.")
    p.set_defaults(func=cmd_ia)

    return parser


def _forzar_utf8() -> None:
    """Evita que una consola de Windows en cp1252 rompa los acentos del glosario."""
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass


def main(argv: list[str] | None = None) -> int:
    _forzar_utf8()
    parser = construir_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "comando", None):
        return modo_interactivo(args)
    return args.func(args)
