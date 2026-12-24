"""Shared RSA keypair for the offline JWT demo.

Generated once into key.json so the server (verifier) and the client (token
minter) agree. In production the private key lives with your identity provider
and the server only ever sees the PUBLIC key.

key.json is gitignored — it is a throwaway demo key, never a real credential.
"""

import json
from pathlib import Path

from fastmcp.server.auth.providers.jwt import RSAKeyPair
from pydantic import SecretStr

KEY_FILE = Path(__file__).parent / "key.json"

ISSUER = "https://demo.local"
AUDIENCE = "library-api"


def _secret(value) -> str:
    """RSAKeyPair stores the private key as a SecretStr."""
    return value.get_secret_value() if hasattr(value, "get_secret_value") else str(value)


def load_or_create() -> RSAKeyPair:
    if KEY_FILE.exists():
        raw = json.loads(KEY_FILE.read_text())
        # NOTE: private_key must be a SecretStr, not a plain str, or
        # create_token() fails with "'str' object has no attribute
        # 'get_secret_value'".
        return RSAKeyPair(
            private_key=SecretStr(raw["private_key"]),
            public_key=raw["public_key"],
        )

    pair = RSAKeyPair.generate()
    KEY_FILE.write_text(
        json.dumps(
            {
                "private_key": _secret(pair.private_key),
                "public_key": str(pair.public_key),
            },
            indent=2,
        )
    )
    return pair
