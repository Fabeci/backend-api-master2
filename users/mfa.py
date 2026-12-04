"""Helpers TOTP/MFA pour SOMAPRO.

Le secret TOTP est chiffré avec Fernet. Si ``MFA_ENCRYPTION_KEY`` n'est pas
fourni, une clé dérivée de ``SECRET_KEY`` est utilisée pour le développement ;
en production, une clé dédiée doit être configurée dans l'environnement.
"""
from __future__ import annotations

import base64
import hashlib
import io
import secrets
import time

import pyotp
import qrcode
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

from .models import MfaDevice


def _fernet() -> Fernet:
    configured = str(getattr(settings, "MFA_ENCRYPTION_KEY", "") or "").strip()
    if configured:
        key = configured.encode("ascii")
    else:
        digest = hashlib.sha256(str(settings.SECRET_KEY).encode("utf-8")).digest()
        key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode("utf-8")).decode("ascii")


def decrypt_secret(device: MfaDevice) -> str:
    try:
        return _fernet().decrypt(device.secret_encrypted.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError) as exc:
        raise ValueError("Secret MFA illisible. Contactez un administrateur.") from exc


def provisioning_uri(user, secret: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(
        name=user.email,
        issuer_name="SOMAPRO",
    )


def qr_code_data_uri(uri: str) -> str:
    image = qrcode.make(uri)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    payload = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{payload}"


def generate_recovery_codes(count: int = 8) -> tuple[list[str], list[str]]:
    plain = [secrets.token_hex(4) for _ in range(count)]
    return plain, [make_password(code) for code in plain]


def consume_recovery_code(device: MfaDevice, code: str) -> bool:
    normalized = (code or "").strip().lower()
    if not normalized:
        return False
    for index, hashed in enumerate(device.recovery_codes_hash or []):
        if check_password(normalized, hashed):
            remaining = list(device.recovery_codes_hash)
            remaining.pop(index)
            device.recovery_codes_hash = remaining
            device.save(update_fields=["recovery_codes_hash"])
            return True
    return False


def verify_totp(device: MfaDevice, code: str) -> bool:
    """Vérifie un code TOTP et empêche le rejeu du même pas de temps."""
    normalized = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(normalized) != 6:
        return False

    secret = decrypt_secret(device)
    totp = pyotp.TOTP(secret)
    if not totp.verify(normalized, valid_window=1):
        return False

    current_step = int(time.time() // 30)
    if device.last_used_step is not None and current_step <= device.last_used_step:
        return False

    device.last_used_step = current_step
    device.save(update_fields=["last_used_step"])
    return True


def user_requires_mfa(user) -> bool:
    role = getattr(getattr(user, "role", None), "name", None)
    if not role:
        return False
    key = role.lower().replace(" ", "").replace("-", "").replace("_", "")
    required = getattr(settings, "MFA_ENFORCED_ROLES", []) or []
    return any(
        key == str(item).lower().replace(" ", "").replace("-", "").replace("_", "")
        for item in required
    )


def user_has_confirmed_mfa(user) -> bool:
    device = getattr(user, "mfa_device", None)
    return bool(device and device.is_confirmed)


def create_or_reset_device(user) -> tuple[MfaDevice, str]:
    secret = pyotp.random_base32()
    device, _ = MfaDevice.objects.get_or_create(
        user=user,
        defaults={"secret_encrypted": encrypt_secret(secret)},
    )
    if device.is_confirmed:
        raise ValueError("La MFA est déjà activée pour ce compte.")
    device.secret_encrypted = encrypt_secret(secret)
    device.is_confirmed = False
    device.confirmed_at = None
    device.last_used_step = None
    device.save(update_fields=["secret_encrypted", "is_confirmed", "confirmed_at", "last_used_step"])
    return device, secret


def confirm_device(device: MfaDevice, code: str) -> tuple[bool, list[str]]:
    if device.is_confirmed:
        return False, []
    if not verify_totp(device, code):
        return False, []
    plain_codes, hashed_codes = generate_recovery_codes()
    device.is_confirmed = True
    device.confirmed_at = timezone.now()
    device.recovery_codes_hash = hashed_codes
    device.save(update_fields=["is_confirmed", "confirmed_at", "recovery_codes_hash"])
    return True, plain_codes
