"""Puerto `Calendario` y adaptador opcional de Google Calendar (cuenta PERSONAL de Moshe).

Moshe crea el cliente OAuth de escritorio en Google Cloud y deja el JSON en su máquina; CENIT solo
recibe la RUTA por GOOGLE_CLIENT_SECRET_FILE y nunca muestra su contenido. El token queda en
~/.cenit/google-token.json. Dependencia opcional: `pip install .[google]`. Sin ella, la agenda
funciona en local y este adaptador responde "no disponible".
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Protocol

from ..nucleo.errores import NoDisponible

ALCANCE = ["https://www.googleapis.com/auth/calendar.events"]


class Calendario(Protocol):
    def estado(self) -> dict: ...
    def conectar(self) -> dict: ...
    def listar(self, desde: date, hasta: date) -> list[dict]: ...
    def crear(self, fecha: str, inicio: str, fin: str, titulo: str) -> str: ...


class SinCalendario:
    def estado(self) -> dict:
        return {"conectado": False, "motivo": "Google Calendar no está configurado."}

    def conectar(self) -> dict:
        raise NoDisponible("Google Calendar no está configurado.")

    def listar(self, desde: date, hasta: date) -> list[dict]:
        return []

    def crear(self, fecha: str, inicio: str, fin: str, titulo: str) -> str:
        raise NoDisponible("Google Calendar no está configurado.")


class GoogleCalendar:
    def __init__(self, client_secret: Path | None, token: Path) -> None:
        self.client_secret, self.token = client_secret, token

    @staticmethod
    def _librerias() -> bool:
        try:
            import google_auth_oauthlib  # noqa: F401
            import googleapiclient  # noqa: F401
            return True
        except ImportError:
            return False

    def estado(self) -> dict:
        if not self._librerias():
            return {"conectado": False, "motivo": "Falta instalar: pip install .[google]"}
        if not (self.client_secret and self.client_secret.exists()):
            return {"conectado": False, "motivo": "Define GOOGLE_CLIENT_SECRET_FILE con la ruta del JSON de OAuth."}
        return {"conectado": self.token.exists(), "motivo": None if self.token.exists() else "Falta autorizar: pulsa Conectar."}

    def _credenciales(self, interactivo: bool = False):
        if not self._librerias():
            raise NoDisponible("Falta instalar las librerías de Google: pip install .[google]")
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow

        cred = Credentials.from_authorized_user_file(str(self.token), ALCANCE) if self.token.exists() else None
        if cred and cred.expired and cred.refresh_token:
            cred.refresh(Request())
        if not cred or not cred.valid:
            if not interactivo:
                raise NoDisponible("Google Calendar no está autorizado. Pulsa Conectar en la Agenda.")
            if not (self.client_secret and self.client_secret.exists()):
                raise NoDisponible("Define GOOGLE_CLIENT_SECRET_FILE con la ruta del JSON de OAuth.")
            # Abre el navegador: Moshe inicia sesión y autoriza él mismo. CENIT no ve la contraseña.
            cred = InstalledAppFlow.from_client_secrets_file(str(self.client_secret), ALCANCE).run_local_server(port=0)
        self.token.parent.mkdir(parents=True, exist_ok=True)
        self.token.write_text(cred.to_json(), encoding="utf-8")
        return cred

    def conectar(self) -> dict:
        self._credenciales(interactivo=True)
        return self.estado()

    def _servicio(self):
        from googleapiclient.discovery import build
        return build("calendar", "v3", credentials=self._credenciales(), cache_discovery=False)

    def listar(self, desde: date, hasta: date) -> list[dict]:
        zona = datetime.now().astimezone().tzinfo
        r = self._servicio().events().list(
            calendarId="primary", singleEvents=True, orderBy="startTime", maxResults=250,
            timeMin=datetime.combine(desde, time.min, zona).isoformat(),
            timeMax=datetime.combine(hasta + timedelta(days=1), time.min, zona).isoformat()).execute()
        salida = []
        for e in r.get("items", []):
            ini, fin = e.get("start", {}), e.get("end", {})
            if "dateTime" in ini:
                di, df = datetime.fromisoformat(ini["dateTime"]), datetime.fromisoformat(fin.get("dateTime", ini["dateTime"]))
                salida.append({"google_id": e["id"], "fecha": di.date().isoformat(), "inicio": f"{di:%H:%M}",
                               "fin": f"{df:%H:%M}", "titulo": e.get("summary", "(sin título)")})
            else:
                salida.append({"google_id": e["id"], "fecha": ini.get("date", desde.isoformat()), "inicio": "",
                               "fin": "", "titulo": e.get("summary", "(sin título)")})
        return salida

    def crear(self, fecha: str, inicio: str, fin: str, titulo: str) -> str:
        zona = datetime.now().astimezone().tzinfo
        if inicio:
            di = datetime.fromisoformat(f"{fecha}T{inicio}").replace(tzinfo=zona)
            df = datetime.fromisoformat(f"{fecha}T{fin}").replace(tzinfo=zona) if fin else di + timedelta(hours=1)
            cuerpo = {"summary": titulo, "start": {"dateTime": di.isoformat()}, "end": {"dateTime": df.isoformat()}}
        else:
            cuerpo = {"summary": titulo, "start": {"date": fecha},
                      "end": {"date": (date.fromisoformat(fecha) + timedelta(days=1)).isoformat()}}
        return self._servicio().events().insert(calendarId="primary", body=cuerpo).execute()["id"]
