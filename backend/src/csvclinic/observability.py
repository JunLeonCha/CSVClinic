"""Contexte de journalisation partagé : identifiant de requête propagé jusqu'aux logs."""

from __future__ import annotations

from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
