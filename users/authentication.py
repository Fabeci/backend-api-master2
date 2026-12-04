"""
Authentification DRF par token AVEC expiration.

On conserve le schéma `Authorization: Token <clé>` et la réponse de login
existante (`data.token`) → **compatible** avec le frontend actuel, tout en
ajoutant une durée de vie configurable (`AUTH_TOKEN_TTL`, en secondes).
"""
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied


class _ImpersonationToken:
    """Jeton éphémère de session de support, stocké uniquement en cache."""

    is_impersonation = True

    def __init__(self, key: str):
        self.key = key


class ExpiringTokenAuthentication(TokenAuthentication):
    """Token DRF à expiration GLISSANTE.

    `AUTH_TOKEN_TTL` est un délai d'INACTIVITÉ (et non une durée de vie fixe) :
    chaque requête authentifiée repousse l'échéance. Un utilisateur actif n'est
    donc jamais déconnecté ; seule une longue inactivité ferme la session.
    """

    keyword = "Token"

    def authenticate(self, request):
        result = super().authenticate(request)
        if result:
            user, token = result

            # Une session d'impersonation est déjà ouverte par un Admin
            # authentifié : elle ne doit pas être bloquée par l'obligation MFA
            # du compte cible (support/recette).
            if getattr(token, "is_impersonation", False):
                return result

            from .mfa import user_has_confirmed_mfa, user_requires_mfa

            # Les comptes à privilèges doivent configurer leur MFA avant
            # d'accéder au reste de l'API. Les routes /mfa/ restent accessibles
            # pour permettre l'enrôlement, ainsi que la déconnexion.
            allowed = (
                request.path.startswith("/api/v1/mfa/")
                or request.path.startswith("/api/v1/logout/")
            )
            if user_requires_mfa(user) and not user_has_confirmed_mfa(user) and not allowed:
                raise PermissionDenied(
                    "Configuration MFA requise. Activez la double authentification pour continuer."
                )
        return result

    def authenticate_credentials(self, key):
        # Jeton d'impersonation : il n'existe pas en base, uniquement en cache.
        target_id = cache.get(f"impersonation_token:{key}")
        if target_id is not None:
            from users.models import User

            try:
                user = User.objects.get(pk=target_id, is_active=True)
            except User.DoesNotExist:
                raise AuthenticationFailed(
                    "Session de support expirée. Reconnectez-vous."
                )
            return user, _ImpersonationToken(key)

        user, token = super().authenticate_credentials(key)

        ttl = getattr(settings, "AUTH_TOKEN_TTL", None)
        if not ttl:
            return user, token

        now = timezone.now()
        ttl = int(ttl)

        # 1) Inactivité trop longue -> session expirée
        if token.created < now - timedelta(seconds=ttl):
            token.delete()
            raise AuthenticationFailed(
                "Votre session a expiré. Veuillez vous reconnecter."
            )

        # 2) Activité -> on repousse l'échéance (écriture limitée : au plus
        #    une fois par `AUTH_TOKEN_RENEW_AFTER` secondes).
        renew_after = int(getattr(settings, "AUTH_TOKEN_RENEW_AFTER", 300))
        if token.created < now - timedelta(seconds=renew_after):
            token.created = now
            token.save(update_fields=["created"])

        return user, token
