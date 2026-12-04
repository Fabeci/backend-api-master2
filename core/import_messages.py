"""Messages d'erreur communs aux imports de documents."""

MESSAGE_FICHIER_INVALIDE = "Fichier invalide ou corrompu."


def detail_fichier_invalide(fichier) -> str:
    """Retourne une explication lisible selon l'extension du fichier importé."""
    nom = (getattr(fichier, "name", "") or "").lower()
    if nom.endswith((".xlsx", ".xlsm")):
        return (
            "Le fichier Excel est illisible ou corrompu. "
            "Vérifiez qu'il s'agit bien d'un fichier .xlsx valide."
        )
    if nom.endswith(".docx"):
        return (
            "Le fichier Word est illisible ou corrompu. "
            "Vérifiez qu'il s'agit bien d'un fichier .docx valide."
        )
    if nom.endswith(".pdf"):
        return (
            "Le fichier PDF est illisible ou corrompu. "
            "Vérifiez qu'il s'agit bien d'un PDF valide."
        )
    if nom.endswith(".csv"):
        return (
            "Le fichier CSV est illisible. Vérifiez son encodage (UTF-8) "
            "et son séparateur (virgule ou point-virgule)."
        )
    return (
        "Le fichier est illisible ou corrompu. "
        "Vérifiez son format et qu'il n'est pas endommagé."
    )
