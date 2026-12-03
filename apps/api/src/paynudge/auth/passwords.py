"""Password hashing with Argon2id (FR-01).

argon2-cffi's defaults are the RFC 9106 "low memory" profile: Argon2id, 64 MiB of memory,
3 iterations, 4 lanes. The parameters are stored inside each hash, so they can be raised later
and old hashes are upgraded the next time their owner logs in (``needs_rehash``).
"""

from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return _hasher.hash("timing-equaliser-never-a-real-password")


def verify_password(stored_hash: str | None, password: str) -> bool:
    """Check a password. Pass ``None`` for an unknown account.

    An unknown account still costs one full Argon2 verification against a dummy hash, so the
    response time does not reveal whether an email address is registered.
    """
    try:
        matches = _hasher.verify(stored_hash or _dummy_hash(), password)
    except (VerificationError, InvalidHashError):
        return False
    return matches and stored_hash is not None


def needs_rehash(stored_hash: str) -> bool:
    return _hasher.check_needs_rehash(stored_hash)
