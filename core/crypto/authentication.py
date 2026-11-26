"""
Authentication and Short Authentication String (SAS) Verification
"""
import hashlib
import hmac


class MessageAuthenticator:
    """Computes and verifies HMAC message tags and Short Authentication Strings."""

    @staticmethod
    def compute_hmac(key: bytes, message: bytes) -> bytes:
        return hmac.new(key, message, hashlib.sha256).digest()

    @staticmethod
    def verify_hmac(key: bytes, message: bytes, expected_tag: bytes) -> bool:
        calculated = hmac.new(key, message, hashlib.sha256).digest()
        return hmac.compare_digest(calculated, expected_tag)

    @staticmethod
    def derive_sas(shared_secret: bytes, context: bytes, digits: int = 4) -> str:
        digest = hashlib.sha256(shared_secret + context).digest()
        num = int.from_bytes(digest[:4], "big") % (10 ** digits)
        return f"{num:0{digits}d}"
