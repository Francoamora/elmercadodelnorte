# Mensajeria/antivirus.py
from __future__ import annotations
import os
from typing import Tuple, Optional
from django.conf import settings

def _scan_with_clamd(path: str) -> Tuple[Optional[bool], Optional[str]]:
    """
    Devuelve (clean, virus_name)
      clean=True  => OK
      clean=False => FOUND (virus_name != None)
      clean=None  => no se pudo escanear / error
    """
    try:
      import clamd  # pip install clamd
    except Exception:
      return (None, None)

    try:
        mode = getattr(settings, "CLAMAV_MODE", "clamd")
        # Preferimos socket TCP si está configurado (útil en Docker/WSL/Windows)
        host = getattr(settings, "CLAMD_HOST", None)
        port = int(getattr(settings, "CLAMD_PORT", 3310)) if getattr(settings, "CLAMD_PORT", None) else None
        sock = getattr(settings, "CLAMD_UNIX_SOCKET", None)

        if host:
            cd = clamd.ClamdNetworkSocket(host=host, port=port or 3310, timeout=5)
        elif sock:
            cd = clamd.ClamdUnixSocket(path=sock, timeout=5)
        else:
            # fallback común
            cd = clamd.ClamdNetworkSocket(host='127.0.0.1', port=3310, timeout=5)

        result = cd.scan(path)  # {'/path/file': ('OK'|'FOUND', 'Trojan...')}
        if not isinstance(result, dict):
            return (None, None)

        status, name = next(iter(result.values()))
        if status == 'OK':
            return (True, None)
        if status == 'FOUND':
            return (False, name or "UNKNOWN")
        return (None, None)
    except Exception:
        return (None, None)


def _scan_with_clamscan(path: str) -> Tuple[Optional[bool], Optional[str]]:
    """
    Fallback usando binario `clamscan`. Requiere ClamAV instalado en el sistema.
    """
    import subprocess, shlex
    bin_path = getattr(settings, "CLAMSCAN_PATH", "clamscan")
    try:
        # --no-summary: salida simple; --stdout: resultados por stdout
        cmd = f'{bin_path} --stdout --no-summary {shlex.quote(path)}'
        proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if "OK" in out and "FOUND" not in out:
            return (True, None)
        if "FOUND" in out:
            # Typical: "/path/file: Eicar-Test-Signature FOUND"
            virus = None
            try:
                # último token antes de FOUND suele ser el nombre
                virus = out.strip().split()[-2]
            except Exception:
                virus = "FOUND"
            return (False, virus)
        # No se pudo determinar
        return (None, None)
    except Exception:
        return (None, None)


def scan_path(path: str) -> Tuple[Optional[bool], Optional[str]]:
    """
    Intento con clamd; si no, fallback clamscan.
    """
    if not os.path.exists(path):
        return (None, None)
    # clamd
    clean, virus = _scan_with_clamd(path)
    if clean is not None:
        return (clean, virus)
    # fallback clamscan
    return _scan_with_clamscan(path)
