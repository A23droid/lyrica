"""Shared backend URL configuration and loopback validation for Lyrica core."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEFAULT_BACKEND_URL = f"http://{DEFAULT_HOST}:{DEFAULT_PORT}"
ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def parse_port(raw_port: object) -> int:
    """Parse and validate a TCP port number in [1, 65535]."""
    if isinstance(raw_port, bool):
        raise ValueError(f"Invalid Lyrica port: {raw_port!r}")
    if isinstance(raw_port, int):
        port = raw_port
    elif isinstance(raw_port, str):
        text = raw_port.strip()
        if not text:
            raise ValueError("Empty Lyrica port")
        port = int(text)
    else:
        raise ValueError(f"Invalid Lyrica port: {raw_port!r}")

    if not 1 <= port <= 65535:
        raise ValueError(f"Lyrica port out of range (1-65535): {port}")
    return port


def normalize_backend_url(raw_url: str) -> tuple[str, str, int]:
    """Validate and normalize a loopback HTTP backend URL into (url, host, port)."""
    if not isinstance(raw_url, str):
        raise ValueError("Backend URL must be a string")

    trimmed = raw_url.strip()
    if not trimmed:
        raise ValueError("Backend URL cannot be empty")

    parsed = urlparse(trimmed)
    if parsed.scheme.lower() != "http":
        raise ValueError(f"Backend URL must use http:// scheme: {raw_url!r}")
    if parsed.username or parsed.password:
        raise ValueError(f"Backend URL must not include credentials: {raw_url!r}")
    if parsed.path not in ("", "/") or parsed.params or parsed.query or parsed.fragment:
        raise ValueError(f"Backend URL must be a base origin without path/query: {raw_url!r}")

    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_LOOPBACK_HOSTS:
        raise ValueError(f"Backend URL host must be loopback (127.0.0.1, localhost, ::1): {raw_url!r}")

    port = parsed.port if parsed.port is not None else DEFAULT_PORT
    port = parse_port(port)
    formatted_host = f"[{host}]" if ":" in host else host
    return f"http://{formatted_host}:{port}", host, port


def default_config_path(environ: Mapping[str, str] | None = None) -> Path:
    """Return the portable XDG config file path for Lyrica."""
    env = os.environ if environ is None else environ
    explicit = env.get("LYRICA_CONFIG_FILE", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    xdg_home = env.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg_home).expanduser() if xdg_home else Path.home() / ".config"
    return base / "lyrica" / "config.json"


def _load_file_config(config_path: Path) -> tuple[str | None, int | None]:
    if not config_path.is_file():
        return None, None

    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Failed to read Lyrica config file {config_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"Lyrica config file {config_path} must contain a JSON object")

    raw_url = data.get("backendUrl")
    if isinstance(raw_url, str) and raw_url.strip():
        _, host, port = normalize_backend_url(raw_url)
        return host, port

    host = data.get("host")
    port = data.get("port")
    resolved_host: str | None = None
    resolved_port: int | None = None

    if host is not None:
        if not isinstance(host, str) or not host.strip():
            raise ValueError(f"Invalid 'host' in {config_path}")
        candidate_host = host.strip().lower()
        if candidate_host not in ALLOWED_LOOPBACK_HOSTS:
            raise ValueError(f"Config host must be loopback in {config_path}: {host!r}")
        resolved_host = candidate_host

    if port is not None:
        resolved_port = parse_port(port)

    return resolved_host, resolved_port


def resolve_backend_config(
    environ: Mapping[str, str] | None = None,
    config_path: Path | None = None,
) -> tuple[str, int, str]:
    """Resolve (host, port, base_url) from env vars, XDG config, and defaults.

    Precedence:
      1. LYRICA_URL
      2. LYRICA_HOST / LYRICA_PORT (merging unset fields with config file, then defaults)
      3. XDG config file (~/.config/lyrica/config.json or LYRICA_CONFIG_FILE)
      4. Default 127.0.0.1:8765
    """
    env = os.environ if environ is None else environ

    raw_url = env.get("LYRICA_URL", "").strip()
    if raw_url:
        base_url, host, port = normalize_backend_url(raw_url)
        return host, port, base_url

    cfg_path = default_config_path(env) if config_path is None else config_path
    file_host, file_port = _load_file_config(cfg_path)

    raw_host = env.get("LYRICA_HOST", "").strip()
    raw_port = env.get("LYRICA_PORT", "").strip()

    if raw_host:
        candidate_host = raw_host.lower()
        if candidate_host not in ALLOWED_LOOPBACK_HOSTS:
            raise ValueError(
                f"LYRICA_HOST must be loopback (127.0.0.1, localhost, ::1): {raw_host!r}"
            )
        host = candidate_host
    else:
        host = file_host or DEFAULT_HOST

    if raw_port:
        port = parse_port(raw_port)
    else:
        port = file_port if file_port is not None else DEFAULT_PORT

    formatted_host = f"[{host}]" if ":" in host else host
    return host, port, f"http://{formatted_host}:{port}"
