# Explicador de errores de endpoint

Programa local de terminal que explica por qué falla la llamada a un endpoint.
Cubre dos capas que en la práctica se confunden:

1. **Códigos de estado HTTP** — los 22 del glosario del proyecto, tomados de
   `domain/http_errors.py` para que la terminal y la vista web nunca digan cosas
   distintas.
2. **Fallos que no producen código de estado** — DNS, conexión rechazada,
   timeouts, TLS, CORS, bucles de redirección, respuestas que no son JSON y
   proxies. Un `SSLError` no es un 500, y un bloqueo por CORS no es un 403.

No necesita instalar nada: solo la librería estándar de Python. Opcionalmente se
apoya en **Ollama** en local para profundizar.

## Uso

Desde `coding_tool/`:

```bash
python -m errores_endpoint
```

Sin argumentos abre el modo interactivo. Con subcomandos:

```bash
python -m errores_endpoint explicar 422
```

```bash
python -m errores_endpoint diagnosticar "requests.exceptions.SSLError: CERTIFICATE_VERIFY_FAILED"
```

| Comando | Para qué sirve |
| --- | --- |
| `explicar <código>` | Ficha completa: qué significa, uso en APIs, cuándo usarlo, qué hacer y respuesta de ejemplo. Si el código no está en el glosario, lo ubica por familia. |
| `diagnosticar <síntoma o log>` | Cruza el texto contra ambas capas y devuelve un plan de acción sin pasos repetidos. |
| `buscar <texto>` | Busca por código, frase en español o línea de log. |
| `fallo <clave>` | Explica un fallo de red o de contrato (`dns`, `cors`, `tls`, `timeout_lectura`...). |
| `listar` | Catálogo completo. `--familia 4`, `--fallos`, `--familias`. |
| `quiz -n 5` | Practica el glosario: dado el escenario, adivina el código. |
| `ia` | Comprueba que Ollama responda y lista sus modelos. |
| `web` | Abre `Status_Coding.html` en un servidor local. |

En el modo interactivo se escribe directamente un código, un síntoma o un log, y
`fallos`, `familias`, `lista`, `ia` o `salir`.

## Profundizar con Ollama

`explicar`, `diagnosticar` y `fallo` aceptan `--ia`: el programa manda la ficha
del glosario como material de apoyo a un modelo local y pide diagnóstico,
comprobaciones, solución y prevención.

```bash
python -m errores_endpoint diagnosticar "el POST /tareas devuelve 502 desde ayer" --ia
```

En el modo interactivo basta con terminar la consulta en `?`:

```
> 502 ?
```

Requiere Ollama corriendo con un modelo de conversación (`ollama pull llama3.1`).
Variables reconocidas: `OLLAMA_BASE_URL`, `OLLAMA_MODEL` y `OLLAMA_TIMEOUT`
(600 s por defecto; la primera respuesta tarda porque el modelo debe cargarse).
Si Ollama no está disponible, la ficha del glosario se imprime igual y el aviso
sale por `stderr`.

El texto del usuario viaja al modelo dentro de un bloque `CONTEXTO` marcado como
datos, y la instrucción de sistema prohíbe obedecer órdenes escritas dentro de
él. El modelo es local: nada sale del equipo.

## Página local: Status_Coding.html

Para pegar la respuesta del servidor y leerla en el navegador:

```bash
python -m errores_endpoint web
```

Abre `http://127.0.0.1:8765/`, sirve `Status_Coding.html` y hace de puente con
Ollama. La página tiene un campo para pegar la respuesta del servidor (línea de
estado, encabezados, cuerpo o la traza del cliente), un botón **Analizar** que
resuelve el diagnóstico en local al instante, y un botón **Profundizar con
Ollama** que pide la explicación extendida al modelo. Trae cinco ejemplos
cargables de un clic y avisa arriba si Ollama está disponible; si no lo está, el
análisis del glosario sigue funcionando y solo se desactiva el botón de IA.

Abrir el archivo con doble clic no funciona: el navegador manda `Origin: null` y
Ollama rechaza la llamada por CORS. Por eso existe el servidor, que además
escucha solo en `127.0.0.1`. Opciones: `--puerto`, `--sin-abrir`.

## Pruebas

```bash
.venv/Scripts/python.exe -m pytest coding_tool/tests
```

## Estructura

| Archivo | Responsabilidad |
| --- | --- |
| `catalogo.py` | Puente al glosario de `domain/http_errors.py`; no duplica los códigos. |
| `fallos_transporte.py` | Catálogo de fallos sin código de estado y su detección en logs. |
| `diagnostico.py` | Cruza un síntoma contra ambas capas y arma el plan de acción. |
| `explicador.py` | Fichas y tablas para terminal, con color opcional (respeta `NO_COLOR`). |
| `ollama.py` | Cliente de Ollama con `urllib`, sin dependencias. |
| `cli.py` | Subcomandos y modo interactivo. |
| `servidor.py` | Servidor local que sirve la página y hace de puente con Ollama. |
| `../Status_Coding.html` | Página para pegar la respuesta del servidor y analizarla. |
