"""Contexte de requête partagé par les logs et la supervision."""
from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
