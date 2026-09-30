"""Fallos de endpoint que nunca llegan a producir un código de estado HTTP.

El glosario del proyecto cubre los 22 códigos de estado, pero buena parte de los
errores que ve un desarrollador al llamar un endpoint ocurren antes de que exista
una respuesta: DNS, TLS, timeouts, CORS. Sin esta capa, esos casos se confunden
con un 500 o un 403.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


@dataclass(frozen=True)
class FalloTransporte:
    clave: str
    nombre: str
    capa: str
    sintoma: str
    causa: str
    comprobaciones: tuple[str, ...]
    distincion: str
    patrones: tuple[str, ...] = field(default=(), repr=False)

    @property
    def hay_respuesta_http(self) -> bool:
        """Indica si el servidor alcanzó a devolver un estado HTTP."""
        return self.clave in ("cors", "cuerpo_no_json")


FALLOS_TRANSPORTE: dict[str, FalloTransporte] = {
    fallo.clave: fallo
    for fallo in (
        FalloTransporte(
            clave="dns",
            nombre="Host no resuelto (DNS)",
            capa="Resolución de nombres",
            sintoma="ConnectionError con NameResolutionError o getaddrinfo failed; en el navegador ERR_NAME_NOT_RESOLVED.",
            causa="El host está mal escrito, la URL base apunta a un entorno inexistente o el dominio solo resuelve dentro de la red interna.",
            comprobaciones=(
                "Imprime la URL base efectiva: casi siempre viene de una variable de entorno equivocada.",
                "Resuelve el nombre a mano con nslookup o ping para confirmar que el problema es DNS y no la aplicación.",
                "Si el dominio es interno, verifica VPN y servidores DNS configurados.",
            ),
            distincion="No hay código de estado: la petición nunca salió hacia un servidor.",
            patrones=("dns", "getaddrinfo", "nameresolution", "name or service not known",
                      "err_name_not_resolved", "no resuelve", "nombre de host"),
        ),
        FalloTransporte(
            clave="conexion_rechazada",
            nombre="Conexión rechazada",
            capa="TCP",
            sintoma="ConnectionRefusedError, ECONNREFUSED o ERR_CONNECTION_REFUSED.",
            causa="El host existe pero nada escucha en ese puerto: el servicio está caído, arrancó en otro puerto o escucha solo en 127.0.0.1.",
            comprobaciones=(
                "Confirma que el proceso esté vivo y en qué puerto quedó escuchando.",
                "Compara el puerto del cliente con el del servidor; es el error típico de 3000 contra 8000.",
                "En contenedores, revisa el mapeo de puertos y usa el nombre del servicio, no localhost.",
            ),
            distincion="Falla el saludo TCP, así que no existe respuesta ni cuerpo que leer.",
            patrones=("connection refused", "econnrefused", "conexion rechazada",
                      "err_connection_refused", "rechaz"),
        ),
        FalloTransporte(
            clave="timeout_conexion",
            nombre="Timeout al conectar",
            capa="TCP",
            sintoma="ConnectTimeout o ETIMEDOUT antes de enviar la petición.",
            causa="Un firewall o grupo de seguridad descarta los paquetes en silencio, o la IP no es alcanzable desde esta red.",
            comprobaciones=(
                "Prueba la misma URL desde otra red para separar el bloqueo local del problema de red.",
                "Revisa reglas de firewall, security groups y listas de IP permitidas.",
                "Distingue el timeout de conexión del de lectura: el primero nunca llega a enviar la petición.",
            ),
            distincion="Se agota el tiempo antes de que exista una petición HTTP; no confundir con 504.",
            patrones=("connecttimeout", "etimedout", "timeout al conectar", "connection timeout",
                      "tiempo de espera de conexion"),
        ),
        FalloTransporte(
            clave="timeout_lectura",
            nombre="Timeout de lectura",
            capa="HTTP (cliente)",
            sintoma="ReadTimeout o Read timed out tras enviar la petición.",
            causa="El endpoint tarda más que el timeout del cliente: consulta sin índice, lote pesado o dependencia lenta.",
            comprobaciones=(
                "Mide el tiempo real del endpoint fuera del cliente para saber si tarda o si está colgado.",
                "Revisa si la operación debería ser asíncrona y responder 202 en lugar de bloquear.",
                "Sube el timeout solo después de entender la causa; si no, esconde el problema.",
            ),
            distincion="Lo declara el cliente por impaciencia. El 504 lo emite un gateway que sí respondió.",
            patrones=("readtimeout", "read timed out", "timeout de lectura", "tardo demasiado",
                      "se queda colgado"),
        ),
        FalloTransporte(
            clave="tls",
            nombre="Error de certificado TLS",
            capa="TLS",
            sintoma="SSLError, CERTIFICATE_VERIFY_FAILED o ERR_CERT_AUTHORITY_INVALID.",
            causa="Certificado vencido o autofirmado, cadena intermedia incompleta, o reloj del equipo desfasado.",
            comprobaciones=(
                "Mira la fecha de expiración y la cadena completa del certificado del host.",
                "Verifica la hora del sistema: un reloj atrasado invalida certificados válidos.",
                "No desactives la verificación TLS para salir del paso: oculta el fallo y abre un riesgo real.",
            ),
            distincion="La conexión se corta durante el handshake, antes de cualquier código de estado.",
            patrones=("sslerror", "certificate_verify_failed", "certificado", "tls", "ssl",
                      "err_cert", "self signed"),
        ),
        FalloTransporte(
            clave="cors",
            nombre="Bloqueo por CORS",
            capa="Navegador",
            sintoma="blocked by CORS policy o No Access-Control-Allow-Origin en la consola del navegador.",
            causa="El servidor no devuelve los encabezados CORS para el origen del front, o no responde al preflight OPTIONS.",
            comprobaciones=(
                "Repite la llamada con curl: si funciona, el endpoint está bien y el problema es solo CORS.",
                "Revisa la petición OPTIONS previa y los encabezados Access-Control-Allow-Origin, -Methods y -Headers.",
                "Con cookies o credenciales, el origen debe ser explícito: el comodín no sirve.",
            ),
            distincion="El servidor sí respondió, a veces con 200; quien bloquea la lectura es el navegador. Se confunde con un 403.",
            patrones=("cors", "access-control-allow-origin", "preflight", "cross-origin",
                      "bloqueado por el navegador"),
        ),
        FalloTransporte(
            clave="conexion_reiniciada",
            nombre="Conexión reiniciada por el servidor",
            capa="TCP",
            sintoma="ConnectionResetError, ECONNRESET o Remote end closed connection without response.",
            causa="El proceso del servidor murió a mitad de la respuesta, o un proxy cortó la conexión por límite de tiempo o de tamaño.",
            comprobaciones=(
                "Busca en los logs del servidor una caída del worker o una muerte por falta de memoria a esa hora.",
                "Revisa límites de tamaño de cuerpo y de tiempo en el proxy o balanceador.",
                "Si ocurre solo con cargas grandes, el límite del intermediario es el sospechoso principal.",
            ),
            distincion="La respuesta se corta a medias, así que no hay estado que registrar aunque el servidor sí recibió la petición.",
            patrones=("connection reset", "econnreset", "remote end closed", "conexion reiniciada",
                      "broken pipe"),
        ),
        FalloTransporte(
            clave="redirecciones",
            nombre="Bucle de redirecciones",
            capa="HTTP",
            sintoma="TooManyRedirects o ERR_TOO_MANY_REDIRECTS.",
            causa="Dos reglas de redirección se devuelven la petición entre sí, casi siempre por http a https mal configurado o una barra final.",
            comprobaciones=(
                "Sigue la cadena de Location paso a paso hasta ver dónde se repite.",
                "Revisa reglas de proxy o framework que fuercen https y la barra final de la ruta.",
                "Llama al endpoint sin seguir redirecciones para ver el primer 301 o 302 real.",
            ),
            distincion="Sí hay códigos 3xx, pero el cliente aborta antes de llegar a una respuesta final.",
            patrones=("too many redirects", "err_too_many_redirects", "bucle de redirec",
                      "redirect loop"),
        ),
        FalloTransporte(
            clave="cuerpo_no_json",
            nombre="Respuesta que no es JSON",
            capa="Contrato",
            sintoma="JSONDecodeError o un token inesperado al parsear la respuesta.",
            causa="Llegó HTML en lugar de JSON: una página de error del proxy, una pantalla de login o una ruta que cayó en el front.",
            comprobaciones=(
                "Imprime el estado y los primeros caracteres del cuerpo antes de parsear.",
                "Revisa el Content-Type real de la respuesta.",
                "Si el cuerpo es una página de login, el fallo verdadero es de autenticación, no de formato.",
            ),
            distincion="Hay código de estado, muchas veces 200, pero el cuerpo no cumple el contrato acordado.",
            patrones=("jsondecodeerror", "unexpected token", "no es json", "expecting value",
                      "html en lugar de json"),
        ),
        FalloTransporte(
            clave="proxy",
            nombre="Proxy corporativo interpuesto",
            capa="Red",
            sintoma="ProxyError, tunnel connection failed o un 407 Proxy Authentication Required.",
            causa="Un proxy obligatorio intercepta la salida y la petición no lo atraviesa o no se autentica ante él.",
            comprobaciones=(
                "Revisa las variables HTTP_PROXY, HTTPS_PROXY y NO_PROXY del entorno.",
                "Confirma si el host interno debería quedar excluido del proxy.",
                "Compara el comportamiento dentro y fuera de la red corporativa.",
            ),
            distincion="El error lo genera el intermediario, no el endpoint; el 407 no forma parte del glosario del proyecto.",
            patrones=("proxyerror", "tunnel connection failed", "http_proxy", "https_proxy"),
        ),
    )
}


def normalizar(valor: str) -> str:
    """Minúsculas sin acentos, para comparar texto escrito de cualquier forma."""
    descompuesto = unicodedata.normalize("NFKD", valor.casefold())
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def detectar_fallos(texto: str) -> list[FalloTransporte]:
    """Detecta fallos de transporte mencionados en un log o en una descripción libre."""
    normalizado = normalizar(texto)
    if not normalizado.strip():
        return []

    encontrados: list[tuple[int, FalloTransporte]] = []
    for fallo in FALLOS_TRANSPORTE.values():
        aciertos = sum(1 for patron in fallo.patrones if normalizar(patron) in normalizado)
        if aciertos:
            encontrados.append((aciertos, fallo))

    encontrados.sort(key=lambda par: (-par[0], par[1].clave))
    return [fallo for _, fallo in encontrados]


def buscar_fallos(consulta: str, limite: int = 5) -> list[FalloTransporte]:
    """Busca fallos por clave, nombre o cualquier palabra de su explicación."""
    normalizada = normalizar(consulta).strip()
    if not normalizada:
        return []

    directos = detectar_fallos(consulta)
    if directos:
        return directos[:limite]

    palabras = {p for p in re.findall(r"[a-z0-9]+", normalizada) if len(p) > 2}
    puntuados: list[tuple[int, FalloTransporte]] = []
    for fallo in FALLOS_TRANSPORTE.values():
        pajar = normalizar(" ".join((
            fallo.clave, fallo.nombre, fallo.capa, fallo.sintoma,
            fallo.causa, fallo.distincion, " ".join(fallo.comprobaciones),
        )))
        aciertos = sum(1 for palabra in palabras if palabra in pajar)
        if aciertos:
            puntuados.append((aciertos, fallo))

    puntuados.sort(key=lambda par: (-par[0], par[1].clave))
    return [fallo for _, fallo in puntuados[:limite]]
