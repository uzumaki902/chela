import uuid
from typing import Optional
from cryptography.fernet import Fernet
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from app.core.config import settings

_fernet = Fernet(settings.TOKEN_ENCRYPTION_KEY.encode("utf-8"))
_serializer = URLSafeTimedSerializer(settings.SESSION_SECRET, salt="chela-session-v1")


def encrypt_token(plain_text: str) -> str:
    return _fernet.encrypt(plain_text.encode("utf-8")).decode("utf-8")


def decrypt_token(cipher_text: str) -> str:
    return _fernet.decrypt(cipher_text.encode("utf-8")).decode("utf-8")


def create_session_token(user_id: uuid.UUID) -> str:
    return _serializer.dumps({"user_id": str(user_id)})


def verify_session_token(token: str) -> Optional[uuid.UUID]:
    try:
        data = _serializer.loads(token, max_age=settings.SESSION_MAX_AGE_SECONDS)
        raw_id = data.get("user_id")
        return uuid.UUID(raw_id) if raw_id else None
    except (BadSignature, SignatureExpired, ValueError):
        return None