# Content Security Policy — SOMAPRO

## État actuel

La CSP est déployée en **Report-Only** :

```http
Content-Security-Policy-Report-Only: ...
```

Elle ne bloque rien encore. Le navigateur envoie les violations à :

```http
POST /api/v1/security/csp-report/
```

L'API journalise un résumé du rapport avec le `request_id` et limite la taille
et la fréquence des envois.

## Politique initiale

Directives principales :

- `default-src 'self'`
- `script-src 'self' https://www.google.com https://www.gstatic.com` (reCAPTCHA)
- `style-src 'self' 'unsafe-inline' https://fonts.googleapis.com`
- `font-src 'self' data: https://fonts.gstatic.com`
- `img-src 'self' data: blob: https:`
- `media-src 'self' blob: https:`
- `connect-src 'self' API + WebSocket + Google`
- `frame-src` YouTube, Vimeo, Google Drive, Jitsi, Google
- `object-src 'none'`
- `base-uri 'self'`
- `form-action 'self'`
- `frame-ancestors 'none'`

`style-src 'unsafe-inline'` est temporaire : Angular et certains contenus
importés utilisent des styles inline.

## Fichiers concernés

- `backend-api-master2/deploy/nginx/somapro.conf`
- `master-frontend/public/.htaccess`
- `backend-api-master2/core/csp.py`
- `backend-api-master2/master_backend_api/urls.py`

## Procédure de passage en mode bloquant

1. Déployer en `Report-Only`.
2. Laisser tourner plusieurs jours et consulter les logs `CSP violation`.
3. Corriger les directives manquantes : Jitsi, vidéos, polices, API.
4. Vérifier les parcours :
   - connexion et reCAPTCHA ;
   - lecteur de cours ;
   - vidéos YouTube/Vimeo/Drive ;
   - Jitsi ;
   - MFA ;
   - exports et téléchargements.
5. Remplacer `Content-Security-Policy-Report-Only` par
   `Content-Security-Policy`.
6. Conserver `report-uri` pour la surveillance.

## Limites

- Certains contenus HTML importés utilisent encore des styles inline.
- Une CSP stricte sans `unsafe-inline` nécessitera des nonces ou des hashs
  pour les styles générés dynamiquement.
- Le site statique cPanel doit avoir le module Apache `mod_headers` activé.
