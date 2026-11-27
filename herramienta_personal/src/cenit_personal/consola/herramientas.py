"""Catálogo cerrado de herramientas del vault (scripts de PowerShell, solo lectura o idempotentes).

La interfaz dibuja sus botones desde `listar()`: agregar un comando aquí lo hace aparecer.
Nada que borre, empuje o despliegue. La interfaz solo envía un id; nunca texto ejecutable.
"""
from __future__ import annotations

import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from ..nucleo.errores import NoEncontrado

_PS = "powershell.exe"
TIMEOUT_SEG = 120


@dataclass(frozen=True, slots=True)
class Comando:
    titulo: str
    descripcion: str
    args: tuple[str, ...]
    ejecutable: str | None = None   # None = PowerShell; si no, el programa a lanzar (sin shell)
    en_paquete: bool = False        # True = corre en la carpeta del paquete; False = en el vault


@dataclass(frozen=True, slots=True)
class Resultado:
    id: str
    titulo: str
    salida: str
    fallo: str | None
    segundos: float


CATALOGO: dict[str, Comando] = {
    "verify": Comando("verify-vault", "Wikilinks rotos, frontmatter y WIP (informativo)",
                      ("-NoProfile", "-File", "00-Meta/scripts/verify-vault.ps1")),
    "cierre": Comando("check-cierre", "Propuestas abiertas de cierres anteriores",
                      ("-NoProfile", "-File", "00-Meta/scripts/check-cierre.ps1", "-Verbose")),
    "inicio": Comando("build-inicio", "Regenera el Tablero de Flujo (INICIO.md)",
                      ("-NoProfile", "-File", "00-Meta/scripts/build-inicio.ps1")),
    "repos": Comando("repos pendientes", "Commits sin empujar y archivos sin commitear", (
        "-NoProfile", "-Command",
        'Get-ChildItem "$HOME\\Documents\\GitHub" -Directory | ForEach-Object { '
        'if(Test-Path (Join-Path $_.FullName ".git")){ '
        '$a=(git -C $_.FullName rev-list --count "@{u}..HEAD" 2>$null); '
        '$s=(git -C $_.FullName status --porcelain 2>$null | Measure-Object -Line).Lines; '
        'if(($a -and $a -ne "0") -or $s -gt 0){ '
        '"{0,-30} sin-push:{1,-4} sucios:{2}" -f $_.Name,$a,$s } } }')),
    "estado": Comando("estado de git", "Rama, cambios y últimos commits del vault", (
        "-NoProfile", "-Command",
        'git status -sb; Write-Host ""; git log -5 --oneline --date=short --format="%ad %h %s"')),
    # Mismo Python que corre CENIT (el de su .venv, donde está pytest). Las pruebas usan un vault
    # temporal y una base en memoria: no tocan el vault real ni ~/.cenit.
    "pruebas": Comando("pruebas de CENIT", "Corre pytest del paquete (vault temporal, no toca tus notas)",
                       ("-m", "pytest", "-q", "-p", "no:warnings", "-p", "no:cacheprovider"),
                       ejecutable=sys.executable, en_paquete=True),
}
# src/cenit_personal/consola/herramientas.py → herramienta_personal/
RAIZ_PAQUETE = Path(__file__).resolve().parents[3]


def _decodificar(crudo: bytes) -> str:
    """PowerShell escribe en UTF-8 o en cp1252: sin esto los acentos salen como rombos."""
    for codec in ("utf-8", "cp1252"):
        try:
            return crudo.decode(codec)
        except UnicodeDecodeError:
            continue
    return crudo.decode("utf-8", errors="replace")


class Herramientas:
    def __init__(self, raiz: Path, catalogo: dict[str, Comando] | None = None,
                 raiz_paquete: Path = RAIZ_PAQUETE) -> None:
        self.raiz, self.catalogo, self.raiz_paquete = raiz, catalogo or CATALOGO, raiz_paquete

    def listar(self) -> list[dict[str, str]]:
        return [{"id": cid, "titulo": c.titulo, "descripcion": c.descripcion} for cid, c in self.catalogo.items()]

    def ejecutar(self, id_comando: str) -> Resultado:
        comando = self.catalogo.get(id_comando)
        if comando is None:
            raise NoEncontrado(f"No está en el catálogo: {id_comando}")
        inicio = time.perf_counter()
        try:
            p = subprocess.run([comando.ejecutable or _PS, *comando.args],
                               cwd=self.raiz_paquete if comando.en_paquete else self.raiz,
                               capture_output=True, timeout=TIMEOUT_SEG, check=False,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            return Resultado(id_comando, comando.titulo, "", f"Se agotó el tiempo ({TIMEOUT_SEG} s)",
                             time.perf_counter() - inicio)
        salida, error = _decodificar(p.stdout), _decodificar(p.stderr).strip()
        # verify-vault sale con 1 cuando hay errores duros: es información, no un fallo del ejecutor.
        fallo = None if p.returncode == 0 else f"Terminó con código {p.returncode}"
        return Resultado(id_comando, comando.titulo, (f"{salida}\n{error}" if error else salida).strip(),
                         fallo, time.perf_counter() - inicio)
