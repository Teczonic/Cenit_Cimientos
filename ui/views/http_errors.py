"""Buscador explicativo de códigos HTTP con análisis opcional mediante Ollama."""

from __future__ import annotations

import os

import streamlit as st

from domain.http_errors import (
    HTTP_STATUSES,
    extract_http_codes,
    family_for,
    response_example,
    search_http_statuses,
)
from ui.ollama_client import OllamaClient, OllamaError


FAMILY_ICONS = {
    "Informacional": "ℹ️",
    "Éxito": "✅",
    "Redirección": "↪️",
    "Error del cliente": "⚠️",
    "Error del servidor": "🔥",
}


@st.cache_data(ttl=15, show_spinner=False)
def _ollama_models(base_url: str) -> tuple[list[str], str | None]:
    try:
        return OllamaClient(base_url=base_url).list_models(), None
    except OllamaError as exc:
        return [], str(exc)


def _show_status(item) -> None:
    icon = FAMILY_ICONS.get(item.family, "🔎")
    st.markdown(f"## {icon} {item.code} {item.name}")
    if item.is_error:
        st.error(f"Tipo: {item.family}", icon="⚠️" if item.code < 500 else "🔥")
    else:
        st.success(f"Tipo: {item.family}")

    left, right = st.columns(2)
    with left:
        st.markdown("**Qué significa**")
        st.write(item.description)
        st.markdown("**Uso habitual en APIs**")
        st.write(item.api_usage)
    with right:
        st.markdown("**Cuándo aparece**")
        st.write(item.when_to_use)
        st.markdown("**Qué revisar primero**")
        st.write(item.action)

    st.markdown("**Respuesta HTTP de ejemplo**")
    st.code(response_example(item), language="http")
    st.caption(f"Fuente local: Glosario HTTP, página {item.source_page}.")


def _show_ollama(item) -> None:
    st.divider()
    st.subheader("Profundizar con Ollama")
    st.caption(
        "Añade el endpoint, método, mensaje y fragmentos de log relevantes. "
        "Quita contraseñas, tokens y datos personales antes de analizar."
    )
    context = st.text_area(
        "Contexto del caso",
        placeholder=(
            "Ejemplo: POST /api/usuarios devuelve 422. "
            "Respuesta: {\"detail\": [{\"loc\": [\"body\", \"email\"], ...}]}"
        ),
        height=150,
        key=f"http_context_{item.code}",
    )

    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    models, connection_error = _ollama_models(base_url)
    if connection_error:
        st.warning(connection_error)
        st.code("ollama serve\nollama pull llama3.1", language="bash")
        st.caption("Si Cenit corre en Docker, configura OLLAMA_BASE_URL=http://host.docker.internal:11434.")
        return
    if not models:
        st.warning("Ollama está activo, pero no hay un modelo de conversación instalado.")
        st.code("ollama pull llama3.1", language="bash")
        return

    configured_model = os.getenv("OLLAMA_MODEL")
    default_index = models.index(configured_model) if configured_model in models else 0
    c1, c2 = st.columns([2, 1])
    with c1:
        model = st.selectbox("Modelo", models, index=default_index, key=f"http_model_{item.code}")
    with c2:
        st.caption("Conexión")
        st.success(f"Ollama activo · {base_url}")

    if st.button("Analizar en profundidad", type="primary", key=f"http_analyze_{item.code}"):
        with st.spinner(f"{model} está analizando el caso..."):
            try:
                analysis = OllamaClient(base_url=base_url).analyze(item, context, model)
            except OllamaError as exc:
                st.error(str(exc))
            else:
                st.session_state[f"http_analysis_{item.code}"] = analysis

    analysis = st.session_state.get(f"http_analysis_{item.code}")
    if analysis:
        st.markdown("### Análisis profundo")
        st.markdown(analysis)
        st.caption("Respuesta generada por un modelo. Verifica las recomendaciones antes de aplicarlas.")


def render() -> None:
    st.subheader("Buscador de errores HTTP")
    st.caption(
        "Pega un código, mensaje o línea de log. Primero obtendrás una explicación del glosario; "
        "después podrás investigar el caso con Ollama."
    )

    query = st.text_input(
        "¿Qué respuesta recibiste?",
        placeholder="Ej.: 404, token expirado, Method Not Allowed o una línea completa del log",
    )
    if not query.strip():
        st.info("Escribe un código HTTP o una descripción para comenzar.")
        with st.expander("Ver códigos disponibles"):
            st.write(" · ".join(f"{code} {item.name}" for code, item in HTTP_STATUSES.items()))
        return

    matches = search_http_statuses(query)
    if not matches:
        raw_codes = extract_http_codes(query)
        raw_code = raw_codes[0] if raw_codes else None
        family = family_for(raw_code) if raw_code is not None else None
        if family:
            st.warning(
                f"El código {raw_code} pertenece a **{family[0]}**, pero no está incluido "
                "en el glosario adjunto."
            )
            st.write(family[1])
        else:
            st.warning("No encontré una coincidencia. Prueba con el código de tres dígitos o palabras del mensaje.")
        return

    item = matches[0]
    if len(matches) > 1:
        options = {f"{match.code} — {match.name}": match for match in matches}
        selected = st.selectbox("Coincidencias", list(options))
        item = options[selected]

    _show_status(item)
    _show_ollama(item)
