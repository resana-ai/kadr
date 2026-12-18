import base64
import json
import os
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from kadr_api.settings import get_settings

_VERSION = b"k1"


def _tenant_kek(tenant_id: str) -> bytes:
    master = get_settings().encryption_master_key.get_secret_value().encode()
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=b"kadr-tenant-kek", info=tenant_id.encode()
    ).derive(master)


def seal(tenant_id: str, value: dict[str, Any]) -> bytes:
    dek = AESGCM.generate_key(bit_length=256)
    wrap_nonce, data_nonce = os.urandom(12), os.urandom(12)
    wrapped = AESGCM(_tenant_kek(tenant_id)).encrypt(wrap_nonce, dek, tenant_id.encode())
    ciphertext = AESGCM(dek).encrypt(data_nonce, json.dumps(value).encode(), tenant_id.encode())
    return (
        _VERSION + wrap_nonce + len(wrapped).to_bytes(2, "big") + wrapped + data_nonce + ciphertext
    )


def unseal(tenant_id: str, blob: bytes) -> dict[str, Any]:
    if blob[:2] != _VERSION:
        raise ValueError("unknown envelope version")
    wrap_nonce = blob[2:14]
    size = int.from_bytes(blob[14:16], "big")
    wrapped = blob[16 : 16 + size]
    data_nonce = blob[16 + size : 28 + size]
    ciphertext = blob[28 + size :]
    dek = AESGCM(_tenant_kek(tenant_id)).decrypt(wrap_nonce, wrapped, tenant_id.encode())
    value = json.loads(AESGCM(dek).decrypt(data_nonce, ciphertext, tenant_id.encode()))
    if not isinstance(value, dict):
        raise TypeError("sealed value is not an object")
    return value


def fingerprint(value: str) -> str:
    return base64.urlsafe_b64encode(
        HKDF(algorithm=hashes.SHA256(), length=18, salt=b"kadr-fp", info=b"").derive(value.encode())
    ).decode()
