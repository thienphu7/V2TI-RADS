"""Password hashing with scrypt from the standard library (no extra dependency).

Stored form: ``scrypt$<n>$<r>$<p>$<salt>$<key>`` (base64). The parameters travel with the hash,
so the work factor can be raised later without invalidating existing passwords.
"""

import base64
import hashlib
import hmac
import secrets

SCRYPT_R = 8
SCRYPT_P = 3
KEY_BYTES = 32


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    # scrypt needs 128 * n * r bytes; OpenSSL refuses above maxmem (default 32 MB)
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=256 * n * r, dklen=KEY_BYTES
    )


def hash_password(password: str, n: int = 2**15) -> str:
    """Hash a password with a fresh random salt."""
    salt = secrets.token_bytes(16)
    key = _derive(password, salt, n, SCRYPT_R, SCRYPT_P)
    encoded = (base64.b64encode(part).decode("ascii") for part in (salt, key))
    return "$".join(["scrypt", str(n), str(SCRYPT_R), str(SCRYPT_P), *encoded])


def verify_password(password: str, stored: str) -> bool:
    """True when the password matches the stored hash; False for a malformed hash."""
    try:
        scheme, n, r, p, salt, key = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(key)
        actual = _derive(password, base64.b64decode(salt), int(n), int(r), int(p))
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)
