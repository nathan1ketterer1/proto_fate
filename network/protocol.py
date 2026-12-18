"""Lightweight UDP JSON protocol and LAN discovery helpers."""

from __future__ import annotations

import json
import socket
from typing import Any, Dict, Optional

MAGIC = b"AETH"


def encode_packet(payload: Dict[str, Any]) -> bytes:
    """Serialize packet dictionary to wire bytes."""
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return MAGIC + body


def decode_packet(data: bytes) -> Optional[Dict[str, Any]]:
    """Deserialize wire bytes if valid AETH packet."""
    if not data or len(data) < 6 or not data.startswith(MAGIC):
        return None
    try:
        obj = json.loads(data[4:].decode("utf-8"))
        if isinstance(obj, dict) and isinstance(obj.get("t"), str):
            return obj
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return None


def get_local_lan_ip() -> str:
    """Best-effort detection of the host's LAN IPv4 address."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(0.2)
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        sock.close()
    return "127.0.0.1"
