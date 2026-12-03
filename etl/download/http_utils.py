"""Utilidades HTTP comunes a todos los descargadores (solo librería estándar).

Cada descarga queda registrada en data/raw/_manifest.json (fuente, URL, fecha,
tamaño) para poder documentar el origen de los datos.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from config.enums import Fuente
from config.settings import MANIFEST_PATH, RAW_DIR, USER_AGENT


def raw_dir(fuente: Fuente) -> Path:
    """Carpeta data/raw/<fuente>/, creada si no existe."""
    path = RAW_DIR / fuente.value
    path.mkdir(parents=True, exist_ok=True)
    return path


def _request(url, params=None, data=None, timeout=120):
    if params:
        url = f"{url}?{urllib.parse.urlencode(params, doseq=True)}"
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(req, timeout=timeout), url


def get_bytes(url, params=None, data=None, retries=4, backoff=5, timeout=120):
    """GET (o POST si hay `data`) con reintentos y espera exponencial."""
    for intento in range(1, retries + 1):
        try:
            resp, full_url = _request(url, params, data, timeout)
            with resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError) as e:
            code = getattr(e, "code", None)
            if code is not None and 400 <= code < 500 and code != 429:
                raise
            if intento == retries:
                raise
            espera = backoff * 2 ** (intento - 1)
            print(f"  ! {e} -> reintento {intento}/{retries - 1} en {espera}s")
            time.sleep(espera)


def get_json(url, params=None, data=None, intentos_json=3, **kwargs):
    """Como get_bytes, pero reintenta también si la respuesta llega cortada (JSON inválido)."""
    for intento in range(1, intentos_json + 1):
        try:
            return json.loads(get_bytes(url, params, data, **kwargs))
        except json.JSONDecodeError as e:
            if intento == intentos_json:
                raise
            print(
                f"  ! respuesta incompleta ({e}) -> reintento {intento}/{intentos_json - 1}"
            )
            time.sleep(10)


def download_file(url, dest: Path, chunk=1 << 20, retries=4, backoff=15):
    """Descarga un fichero grande en streaming. No re-descarga si ya existe.

    Reintenta si la conexión se corta o se cuelga (algunos servidores públicos, como
    el del SEPE, dejan de enviar a mitad) y comprueba que llega completo.
    """
    if dest.exists() and dest.stat().st_size > 0:
        print(f"  = ya existe {dest.name}, se omite")
        return dest
    tmp = dest.with_suffix(dest.suffix + ".part")
    for intento in range(1, retries + 1):
        try:
            resp, _ = _request(url, timeout=120)
            total = int(resp.headers.get("Content-Length", 0))
            done = 0
            with resp, open(tmp, "wb") as f:
                while block := resp.read(chunk):
                    f.write(block)
                    done += len(block)
                    if total:
                        print(
                            f"\r  {done / total:6.1%} de {total / 1e6:.0f} MB", end=""
                        )
            print()
            if total and done < total:
                raise ConnectionError(f"incompleto: {done} de {total} bytes")
            tmp.replace(dest)
            return dest
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500 and e.code != 429:
                raise
            error = e
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            error = e
        if intento == retries:
            raise error
        espera = backoff * 2 ** (intento - 1)
        print(f"  ! {error} -> reintento {intento}/{retries - 1} en {espera}s")
        time.sleep(espera)


def find_links(page_url, patron):
    """Enlaces de una página HTML que cumplen la regex `patron` (grupo 1 = href).

    Para ficheros cuyo nombre cambia en cada publicación (p. ej. lleva la fecha).
    """
    import re

    html = get_bytes(page_url).decode("utf-8", errors="replace")
    return sorted(set(re.findall(patron, html)))


def save_json(obj, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return dest


def register(fuente: Fuente, url: str, files, notas: str = ""):
    """Añade (o actualiza) la entrada de una fuente en el manifiesto."""
    manifest = {}
    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    files = [Path(f) for f in files]
    manifest[fuente.value] = {
        "url": url,
        "descargado": datetime.now(UTC).isoformat(timespec="seconds"),
        "ficheros": len(files),
        "bytes": sum(f.stat().st_size for f in files if f.exists()),
        "notas": notas,
    }
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
