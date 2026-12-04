"""Endpoints MFA/TOTP de SOMAPRO."""
from __future__ import annotations

from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core.cache import cache
from rest_framework import permissions, status
from rest_framework.authtoken.models import Token
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .mfa import (
    confirm_device,
    consume_recovery_code,
    create_or_reset_device,
    generate_recovery_codes,
    provisioning_uri,
    qr_code_data_uri,
    user_has_confirmed_mfa,
    user_requires_mfa,
    verify_totp,
)
from .models import MfaDevice, User
from .views import api_error, api_success, build_login_payload


class MfaVerifyRateThrottle(AnonRateThrottle):
    scope = "mfa_verify"


class MfaStatusAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        device = getattr(request.user, "mfa_device", None)
        return api_success(
            "Statut MFA récupéré.",
            {
                "enabled": bool(device and device.is_confirmed),
                "required": user_requires_mfa(request.user),
                "recovery_codes_remaining": len(device.recovery_codes_hash or []) if device else 0,
            },
        )


class MfaSetupAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if user_has_confirmed_mfa(request.user):
            return api_error(
                "La MFA est déjà activée. Désactivez-la avant de la reconfigurer.",
                http_status=status.HTTP_409_CONFLICT,
            )

        try:
            device, secret = create_or_reset_device(request.user)
        except ValueError as exc:
            return api_error(str(exc), http_status=status.HTTP_409_CONFLICT)

        uri = provisioning_uri(request.user, secret)
        return api_success(
            "Scannez le QR code puis validez un premier code.",
            {
                "secret": secret,
                "otpauth_uri": uri,
                "qr_code": qr_code_data_uri(uri),
            },
        )


class MfaEnableAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        code = str(request.data.get("code") or "").strip()
        device = getattr(request.user, "mfa_device", None)
        if device is None:
            return api_error("Aucune configuration MFA en attente. Relancez la configuration.")
        if not code:
            return api_error("Le code TOTP est requis.")

        ok, recovery_codes = confirm_device(device, code)
        if not ok:
            return api_error("Code invalide ou expiré.", http_status=status.HTTP_400_BAD_REQUEST)

        return api_success(
            "MFA activée. Conservez vos codes de secours.",
            {"recovery_codes": recovery_codes},
        )


class MfaVerifyAPIView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [MfaVerifyRateThrottle]

    def post(self, request):
        challenge = str(request.data.get("challenge") or "").strip()
        code = str(request.data.get("code") or "").strip()
        recovery_code = str(request.data.get("recovery_code") or "").strip()
        if not challenge:
            return api_error("Challenge MFA manquant.", http_status=status.HTTP_400_BAD_REQUEST)
        if not code and not recovery_code:
            return api_error("Code MFA requis.", http_status=status.HTTP_400_BAD_REQUEST)

        cache_key = f"mfa_challenge:{challenge}"
        user_id = cache.get(cache_key)
        if not user_id:
            return api_error(
                "Challenge MFA expiré. Reconnectez-vous.",
                http_status=status.HTTP_401_UNAUTHORIZED,
            )

        user = User.objects.select_related("role", "institution", "pays_residence", "annee_scolaire_active").filter(pk=user_id).first()
        device = getattr(user, "mfa_device", None) if user else None
        if user is None or not user.is_active or device is None or not device.is_confirmed:
            cache.delete(cache_key)
            return api_error("Compte ou MFA indisponible.", http_status=status.HTTP_401_UNAUTHORIZED)

        valid = consume_recovery_code(device, recovery_code) if recovery_code else verify_totp(device, code)
        if not valid:
            attempts_key = f"mfa_attempts:{challenge}"
            attempts = int(cache.get(attempts_key, 0)) + 1
            max_attempts = int(getattr(settings, "MFA_MAX_ATTEMPTS", 5))
            ttl = int(getattr(settings, "MFA_CHALLENGE_TTL", 300))
            if attempts >= max_attempts:
                cache.delete(cache_key)
                cache.delete(attempts_key)
                return api_error(
                    "Trop de codes invalides. Reconnectez-vous.",
                    http_status=status.HTTP_429_TOO_MANY_REQUESTS,
                )
            cache.set(attempts_key, attempts, timeout=ttl)
            return api_error("Code invalide ou expiré.", http_status=status.HTTP_400_BAD_REQUEST)

        cache.delete(cache_key)
        cache.delete(f"mfa_attempts:{challenge}")

        token, _ = Token.objects.get_or_create(user=user)
        from django.contrib.auth.signals import user_logged_in
        user_logged_in.send(sender=user.__class__, request=request, user=user)

        data = build_login_payload(user, request, token.key)
        data["mfa_setup_required"] = False
        return api_success("Authentification MFA réussie.", data=data)


class MfaDisableAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if user_requires_mfa(request.user):
            return api_error(
                "La MFA est obligatoire pour ce rôle et ne peut pas être désactivée.",
                http_status=status.HTTP_403_FORBIDDEN,
            )

        password = str(request.data.get("password") or "")
        code = str(request.data.get("code") or "").strip()
        recovery_code = str(request.data.get("recovery_code") or "").strip()

        if not password or not check_password(password, request.user.password):
            return api_error("Mot de passe incorrect.", http_status=status.HTTP_400_BAD_REQUEST)

        device = getattr(request.user, "mfa_device", None)
        if device is None or not device.is_confirmed:
            return api_error("La MFA n'est pas activée.", http_status=status.HTTP_400_BAD_REQUEST)

        valid = consume_recovery_code(device, recovery_code) if recovery_code else verify_totp(device, code)
        if not valid:
            return api_error("Code MFA invalide.", http_status=status.HTTP_400_BAD_REQUEST)

        device.delete()
        return api_success("MFA désactivée.")


class MfaRecoveryCodesAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        password = str(request.data.get("password") or "")
        code = str(request.data.get("code") or "").strip()
        if not password or not check_password(password, request.user.password):
            return api_error("Mot de passe incorrect.", http_status=status.HTTP_400_BAD_REQUEST)

        device = getattr(request.user, "mfa_device", None)
        if device is None or not device.is_confirmed:
            return api_error("La MFA n'est pas activée.", http_status=status.HTTP_400_BAD_REQUEST)
        if not verify_totp(device, code):
            return api_error("Code MFA invalide.", http_status=status.HTTP_400_BAD_REQUEST)

        plain_codes, hashed_codes = generate_recovery_codes()
        device.recovery_codes_hash = hashed_codes
        device.save(update_fields=["recovery_codes_hash"])
        return api_success(
            "Nouveaux codes de secours générés. Ils ne seront plus affichés.",
            {"recovery_codes": plain_codes},
        )
