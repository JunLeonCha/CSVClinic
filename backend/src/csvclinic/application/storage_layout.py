"""Disposition des fichiers sur le stockage. Clés générées par le serveur uniquement."""

from __future__ import annotations

from uuid import UUID


def folder_for(job_id: UUID) -> str:
    return str(job_id)


def input_key_for(job_id: UUID) -> str:
    return f"{job_id}/input.csv"


def output_key_for(job_id: UUID) -> str:
    return f"{job_id}/output.csv"
