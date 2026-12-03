"""Identidad del personal (TEN-06): usuarios por concesionaria y rol, contraseñas cifradas y sesiones firmadas.

- Contraseñas: PBKDF2-HMAC-SHA256 (200 000 iteraciones, sal aleatoria) de la biblioteca estándar; nunca en claro.
- Sesión: cookie firmada con HMAC (`SESION_SECRETO` en .env; sin él, un secreto aleatorio por arranque: las sesiones
  caducan al reiniciar). La sesión lleva usuario, concesionaria y rol: el rol de las decisiones HITL sale de aquí,
  no de un comando como `/rol`.
- En AWS: Amazon Cognito con el claim `tenant_id` (docs de despliegue).
Los usuarios de la demo los crea `python scripts/usuarios_demo.py` (contraseñas aleatorias en un archivo local que no se
sube al repositorio).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
import time

from autoland.config import env, settings

ROLES_PERSONAL = ("asesor", "jefe", "analista", "admin")
ITERACIONES = 200_000
DURACION_S = 8 * 3600
_lock = threading.RLock()
_cache: dict[str, sqlite3.Connection] = {}
_SECRETO_ARRANQUE = secrets.token_hex(32)


def _db() -> sqlite3.Connection:
    ruta = str(settings.runtime_dir / "usuarios.sqlite")  # de la plataforma: cada usuario pertenece a una concesionaria
    with _lock:
        if ruta not in _cache:
            settings.runtime_dir.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None)
            con.row_factory = sqlite3.Row
            con.execute("CREATE TABLE IF NOT EXISTS usuarios (usuario TEXT PRIMARY KEY, tenant TEXT, nombre TEXT, "
                        "rol TEXT, sal TEXT, hash TEXT, activo INTEGER DEFAULT 1)")
            _cache[ruta] = con
        return _cache[ruta]


def _hash(clave: str, sal: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", clave.encode(), bytes.fromhex(sal), ITERACIONES).hex()


def crear_usuario(usuario: str, tenant_id: str, nombre: str, rol: str, clave: str) -> None:
    from autoland import tenant

    if rol not in ROLES_PERSONAL:
        raise ValueError(f"Rol inválido: {rol}")
    if not tenant.valido(tenant_id):
        raise ValueError(f"Concesionaria desconocida: {tenant_id}")
    if len(clave) < 8:
        raise ValueError("La contraseña debe tener al menos 8 caracteres")
    sal = secrets.token_hex(16)
    with _lock:
        _db().execute("INSERT OR REPLACE INTO usuarios VALUES (?,?,?,?,?,?,1)",
                      (usuario.strip().lower(), tenant_id, nombre, rol, sal, _hash(clave, sal)))


def autenticar(usuario: str, clave: str) -> dict | None:
    """{usuario, tenant, nombre, rol} si la contraseña es correcta; None si no (sin revelar cuál falló)."""
    with _lock:
        f = _db().execute("SELECT * FROM usuarios WHERE usuario=? AND activo=1", ((usuario or "").strip().lower(),)).fetchone()
    if f is None:
        _hash(clave or "", "00" * 16)  # mismo costo de tiempo exista o no el usuario
        return None
    if not hmac.compare_digest(_hash(clave or "", f["sal"]), f["hash"]):
        return None
    return {"usuario": f["usuario"], "tenant": f["tenant"], "nombre": f["nombre"], "rol": f["rol"]}


def usuarios(tenant_id: str | None = None) -> list[dict]:
    sql, args = "SELECT usuario, tenant, nombre, rol, activo FROM usuarios", ()
    if tenant_id:
        sql, args = sql + " WHERE tenant=?", (tenant_id,)
    with _lock:
        return [dict(r) for r in _db().execute(sql + " ORDER BY tenant, rol, usuario", args).fetchall()]


# ---------------- sesiones firmadas ----------------
def _secreto() -> bytes:
    return (env("SESION_SECRETO") or _SECRETO_ARRANQUE).encode()


def firmar(datos: dict) -> str:
    cuerpo = base64.urlsafe_b64encode(json.dumps({**datos, "exp": int(time.time()) + DURACION_S}).encode()).decode()
    firma = hmac.new(_secreto(), cuerpo.encode(), hashlib.sha256).hexdigest()
    return f"{cuerpo}.{firma}"


def verificar(token: str | None) -> dict | None:
    """Datos de la sesión si la firma es válida y no venció; None en otro caso."""
    if not token or "." not in token:
        return None
    cuerpo, firma = token.rsplit(".", 1)
    if not hmac.compare_digest(hmac.new(_secreto(), cuerpo.encode(), hashlib.sha256).hexdigest(), firma):
        return None
    try:
        datos = json.loads(base64.urlsafe_b64decode(cuerpo.encode()))
    except ValueError:
        return None
    return datos if datos.get("exp", 0) > time.time() else None
