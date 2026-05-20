from datetime import datetime, timedelta, timezone
import jwt
from pwdlib import PasswordHash
import string
import secrets

from app.core.settings import get_api_auth_settings

password_hash = PasswordHash.recommended()


def create_random_password(length: int = 20) -> str:
    """Generate a secure random password.

    Args:
        length (int): Length of the generated password. Default is 20.
    Returns:
        str: The generated password.
    """
    alphabet = string.ascii_letters + string.digits + "!#$^&*"
    return "".join(secrets.choice(alphabet) for _ in range(length))

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_hash.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return password_hash.hash(password)


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """
    Create a JWT access token.

    Args:
        data: The payload data to encode in the token
        expires_delta: Optional custom expiration time

    Returns:
        Encoded JWT token string
    """
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    auth_settings = get_api_auth_settings()
    encoded_jwt = jwt.encode(
        to_encode,
        auth_settings.passwd_secret_key,
        algorithm=auth_settings.passwd_algorithm,
    )
    return encoded_jwt
