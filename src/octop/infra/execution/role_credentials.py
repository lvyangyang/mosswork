"""Offline role credentials shared by Control and the installation helper."""

from __future__ import annotations

import hashlib
import hmac
import json
import re

from cryptography.fernet import Fernet


def role_digest(code: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", code):
        raise ValueError("invalid_role_join_code")
    return hashlib.sha256(code.encode("ascii")).hexdigest()


def edge_key(site: str, identity: str) -> str:
    """Give a standalone Edge a separate, read-only discovery credential."""
    return hmac.digest(identity.encode(), f"mosswork/edge/v1/{site}".encode(), "sha256").hex()


def seal_role(code: str, site: str, role: str, identity: str) -> str:
    material = edge_key(site, identity) if role == "edge" else identity
    payload = json.dumps([site, role, material]).encode()
    return Fernet(code + "=").encrypt(payload).decode("ascii")


def open_role(code: str, site: str, role: str, sealed: str) -> str:
    payload = Fernet(code + "=").decrypt(sealed.encode("ascii"))
    bound_site, bound_role, material = json.loads(payload)
    if (
        (bound_site, bound_role) != (site, role)
        or not isinstance(material, str)
        or len(material) < 32
    ):
        raise ValueError("invalid_role_material")
    return material
