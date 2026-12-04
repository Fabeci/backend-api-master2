# courses/models_ai.py
# ============================================================================
# PROXY IA — Réexporte les modèles d'analytics.models
# Les vrais modèles (AIAnalysisRequest, ContenuGenere, QuizGenereIA)
# sont définis dans analytics.models
# ============================================================================

from analytics.models import (
    AIAnalysisRequest,
    ContenuGenere,
    QuizGenereIA,
)

__all__ = [
    'AIAnalysisRequest',
    'ContenuGenere',
    'QuizGenereIA',
]