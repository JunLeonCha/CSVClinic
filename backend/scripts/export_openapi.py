"""Exporte le contrat OpenAPI vers docs/openapi.json. À relancer après tout changement d'API."""

from __future__ import annotations

import json
from pathlib import Path

from csvclinic.infrastructure.settings import Settings
from csvclinic.interfaces.http.app import create_app

OUTPUT = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"


def main() -> None:
    # Aucune connexion n'est ouverte : la base n'est sollicitée qu'à la première requête.
    app = create_app(Settings(_env_file=None))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"OpenAPI écrit dans {OUTPUT}")


if __name__ == "__main__":
    main()
