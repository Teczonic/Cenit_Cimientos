"""Catálogo y diagnóstico de códigos HTTP basado en el glosario del proyecto."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher


@dataclass(frozen=True)
class HTTPStatusInfo:
    code: int
    name: str
    family: str
    description: str
    api_usage: str
    when_to_use: str
    action: str
    source_page: int

    @property
    def is_error(self) -> bool:
        return self.code >= 400


FAMILIES = {
    1: ("Informacional", "La petición fue recibida y el proceso continúa."),
    2: ("Éxito", "La petición fue recibida, entendida y procesada correctamente."),
    3: ("Redirección", "Se requiere una acción adicional para completar la petición."),
    4: ("Error del cliente", "La petición contiene errores o no puede ser procesada."),
    5: ("Error del servidor", "El servidor falló al procesar una petición válida."),
}


def _status(code: int, name: str, description: str, api_usage: str,
            when_to_use: str, action: str, page: int) -> HTTPStatusInfo:
    return HTTPStatusInfo(
        code=code,
        name=name,
        family=FAMILIES[code // 100][0],
        description=description,
        api_usage=api_usage,
        when_to_use=when_to_use,
        action=action,
        source_page=page,
    )


HTTP_STATUSES = {
    item.code: item
    for item in (
        _status(100, "Continue", "El servidor recibió los encabezados y el cliente puede enviar el cuerpo.",
                "Confirmación previa al cuerpo de la petición; es raro en APIs REST.",
                "Antes de enviar cargas de datos grandes.",
                "Continúa enviando el cuerpo solo después de recibir esta respuesta.", 1),
        _status(101, "Switching Protocols", "El servidor acepta cambiar al protocolo solicitado por el cliente.",
                "Actualizaciones de HTTP a WebSocket.",
                "Al establecer WebSockets o cambiar de versión de protocolo.",
                "Verifica los encabezados Upgrade y Connection y continúa con el nuevo protocolo.", 1),
        _status(200, "OK", "La petición fue exitosa y el servidor devolvió la información solicitada.",
                "Respuesta estándar para GET, PUT y PATCH exitosos.",
                "Al obtener datos, actualizar un recurso o ejecutar una acción correctamente.",
                "Consume el cuerpo de la respuesta y valida que tenga el formato esperado.", 2),
        _status(201, "Created", "La petición fue exitosa y creó un recurso nuevo.",
                "Respuesta estándar para POST que crea recursos.",
                "Después de crear un usuario, producto, orden u otro recurso.",
                "Lee el recurso creado y, si existe, el encabezado Location.", 2),
        _status(202, "Accepted", "La petición fue aceptada, pero su procesamiento aún no termina.",
                "Operaciones asíncronas o procesos de larga duración.",
                "Envío de correos, procesamiento de archivos y operaciones por lotes.",
                "Consulta el estado de la operación; no asumas que ya finalizó.", 2),
        _status(204, "No Content", "La petición fue exitosa y no hay contenido que devolver.",
                "Operaciones DELETE exitosas.",
                "Al eliminar o actualizar sin necesitar un cuerpo de respuesta.",
                "No intentes interpretar un cuerpo; actualiza el estado local con el resultado.", 2),
        _status(301, "Moved Permanently", "El recurso se movió permanentemente a una URL nueva.",
                "Cambio definitivo de ubicación de un endpoint.",
                "Migración de versiones o reestructuración de endpoints.",
                "Actualiza la URL almacenada y revisa el encabezado Location.", 3),
        _status(302, "Found", "El recurso se encuentra temporalmente en otra ubicación.",
                "Redirecciones temporales.",
                "Mantenimiento temporal o balanceo de carga.",
                "Sigue Location sin reemplazar permanentemente la URL original.", 3),
        _status(304, "Not Modified", "El recurso no cambió desde la petición anterior.",
                "Optimización de caché; el cliente conserva su copia.",
                "Con encabezados ETag o Last-Modified.",
                "Usa la copia en caché y no esperes un cuerpo nuevo.", 3),
        _status(400, "Bad Request", "La petición está mal formada o contiene parámetros inválidos.",
                "Error genérico para peticiones malformadas.",
                "JSON inválido, parámetros ausentes o formatos incorrectos.",
                "Revisa cuerpo, tipos, parámetros y Content-Type antes de reenviar.", 3),
        _status(401, "Unauthorized", "La petición requiere autenticación válida.",
                "Falta el token de acceso o las credenciales son inválidas.",
                "Token vencido, credenciales incorrectas o falta Authorization.",
                "Renueva o corrige las credenciales y verifica el encabezado Authorization.", 4),
        _status(403, "Forbidden", "El servidor entendió la petición, pero se niega a autorizarla.",
                "El usuario está autenticado, pero no tiene permiso para la acción.",
                "Acceso denegado por rol, recurso privado o límite del plan.",
                "Comprueba roles, permisos, propiedad del recurso y políticas de acceso.", 4),
        _status(404, "Not Found", "No se encontró el recurso solicitado.",
                "Recurso inexistente o endpoint incorrecto.",
                "ID inválido, endpoint inexistente o datos eliminados.",
                "Verifica URL, versión del endpoint, identificador y existencia del recurso.", 4),
        _status(405, "Method Not Allowed", "El método HTTP no está permitido para este recurso.",
                "Se usó, por ejemplo, POST en un endpoint que solo acepta GET.",
                "Cuando el método no corresponde al endpoint.",
                "Consulta el encabezado Allow y cambia GET, POST, PUT, PATCH o DELETE según corresponda.", 4),
        _status(409, "Conflict", "La petición entra en conflicto con el estado actual del recurso.",
                "Violación de reglas de negocio o restricciones.",
                "Datos duplicados, conflictos de versión o recursos existentes.",
                "Lee el estado actual, resuelve la colisión y reintenta solo si la operación sigue siendo válida.", 4),
        _status(422, "Unprocessable Entity", "La petición está bien formada, pero contiene errores semánticos.",
                "Errores específicos de validación de datos.",
                "Correo inválido, edad negativa o validaciones de negocio.",
                "Muestra los errores por campo, corrige los datos y vuelve a validar.", 5),
        _status(429, "Too Many Requests", "El cliente envió demasiadas peticiones en un periodo determinado.",
                "Se activó un límite de solicitudes.",
                "Protección contra abuso o límites por usuario o plan.",
                "Respeta Retry-After y aplica espera exponencial antes de reintentar.", 5),
        _status(500, "Internal Server Error", "El servidor encontró un error interno no específico.",
                "Excepciones no manejadas o fallos en el código.",
                "Bugs, errores de base de datos o excepciones no capturadas.",
                "Busca el identificador de la petición en logs, revisa la excepción y evita exponer detalles internos.", 5),
        _status(501, "Not Implemented", "El servidor no implementa la funcionalidad requerida.",
                "Funcionalidad todavía no desarrollada.",
                "Endpoints planificados o métodos no soportados.",
                "Confirma el contrato y usa una alternativa disponible; no reintentes sin un cambio del servidor.", 5),
        _status(502, "Bad Gateway", "Un servidor intermediario recibió una respuesta inválida del servicio de origen.",
                "Problemas entre microservicios o APIs externas.",
                "Servicios dependientes inaccesibles o proxies mal configurados.",
                "Revisa salud del servicio dependiente, DNS, proxy, TLS y trazas distribuidas.", 6),
        _status(503, "Service Unavailable", "El servidor no está disponible temporalmente.",
                "Mantenimiento programado o sobrecarga.",
                "Despliegues, mantenimiento o picos temporales de carga.",
                "Respeta Retry-After, reduce carga y revisa capacidad y salud del servicio.", 6),
        _status(504, "Gateway Timeout", "El servidor no recibió a tiempo la respuesta de un servicio upstream.",
                "Timeouts al llamar servicios externos.",
                "APIs lentas, bases de datos sin respuesta o problemas de red.",
                "Mide la dependencia lenta, revisa timeouts y evita reintentos simultáneos sin control.", 6),
    )
}


def _normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def family_for(code: int) -> tuple[str, str] | None:
    """Devuelve la familia de cualquier código HTTP de tres dígitos válido."""
    return FAMILIES.get(code // 100) if 100 <= code <= 599 else None


def extract_http_codes(value: str) -> list[int]:
    """Extrae códigos HTTP únicos de texto libre conservando su orden."""
    codes = (int(match) for match in re.findall(r"(?<!\d)([1-5]\d{2})(?!\d)", value))
    return list(dict.fromkeys(codes))


def search_http_statuses(query: str, limit: int = 6) -> list[HTTPStatusInfo]:
    """Busca por código o por texto, incluso dentro de una línea de log."""
    query = query.strip()
    if not query:
        return []

    codes = extract_http_codes(query)
    exact = [HTTP_STATUSES[code] for code in codes if code in HTTP_STATUSES]
    if exact:
        return exact[:limit]
    if codes:
        # Un código explícito siempre gana a coincidencias vagas como la palabra "error".
        return []

    normalized_query = _normalize(query)
    query_words = {word for word in re.findall(r"[a-z0-9]+", normalized_query) if len(word) > 2}
    scored: list[tuple[float, HTTPStatusInfo]] = []
    for item in HTTP_STATUSES.values():
        haystack = _normalize(" ".join((
            str(item.code), item.name, item.family, item.description,
            item.api_usage, item.when_to_use, item.action,
        )))
        word_hits = sum(1 for word in query_words if word in haystack)
        phrase_bonus = 4 if normalized_query in haystack else 0
        name_similarity = SequenceMatcher(None, normalized_query, _normalize(item.name)).ratio()
        score = word_hits * 2 + phrase_bonus + name_similarity
        if word_hits or phrase_bonus or name_similarity >= 0.62:
            scored.append((score, item))

    scored.sort(key=lambda pair: (-pair[0], pair[1].code))
    return [item for _, item in scored[:limit]]


def response_example(item: HTTPStatusInfo) -> str:
    """Construye una respuesta HTTP breve y segura para mostrar en la UI."""
    first_line = f"HTTP/1.1 {item.code} {item.name}"
    if item.code in (100, 101, 204, 304):
        return first_line

    if item.code < 400:
        body = {"status": item.code, "message": item.description}
    else:
        body = {
            "error": {
                "status": item.code,
                "type": item.name,
                "message": item.description,
            }
        }
    return f"{first_line}\nContent-Type: application/json\n\n{json.dumps(body, ensure_ascii=False, indent=2)}"
