# CLAUDE.md — CSVClinic

Instructions pour Claude Code dans ce dépôt.

Sources de vérité : [FUNCTIONAL_SPEC.md](FUNCTIONAL_SPEC.md) (règles CV-xx, critères CA-xx), [TECHNICAL_SPEC.md](TECHNICAL_SPEC.md) (architecture, API, intégrité), [README.md](README.md) (vue d'ensemble, installation). En cas de conflit, les règles CV-xx et critères CA-xx priment.

## 1. Produit

Nettoyeur de fichiers CSV (SaaS portfolio) : import UTF-8 / UTF-8 BOM, délimiteur `,` ou `;`, 10 Mo et 100 000 lignes max par défaut (réglables) → aperçu → règles (trim, valeurs vides, doublons stricts, première ligne), éventuellement enregistrées en profil versionné → traitement asynchrone par worker, par morceaux → rapport avant/après → export sécurisé → purge automatique.

- **Périmètre MVP** = M1 (auth, upload, aperçu), M2 (worker, règles, export), M3 (rapport, rétention, tests).
- **V2 (livrée)** = historique des règles et profils de nettoyage (versions, rattachement strict), traitement par morceaux avec déduplication exacte, limites réglables.
- **Hors périmètre** : Excel, détection de types / réparation par IA, pipelines ETL, traitement distribué. Les volumes au-delà du MVP restent bornés par `MAX_DATA_ROWS` (10 000 000 au plus) et ne sont pas mesurés à cette échelle.

## 2. Stack

- **Backend** `backend/` : Python 3.12, FastAPI, Pandas (lecture CSV en moteur `python`, `keep_default_na=False` et `na_values=[]` : une ligne trop courte est détectée exactement), SQLAlchemy 2 (ORM typé), Alembic, PostgreSQL 16, psycopg 3, pydantic-settings, SQLite (index temporaire de déduplication, sur disque). Tests : pytest, httpx. Qualité : ruff, mypy.
- **Frontend** `frontend/` : React 19, Vite, TypeScript strict, Tailwind CSS v4. Tests : Vitest + Testing Library, Playwright (E2E).
- **Conteneurs** `compose.yml` : `db` (PostgreSQL, volume nommé, réseau interne), `migrate` (Alembic, one-shot avant les services applicatifs), `api`, `worker`, `scheduler` (purge périodique), `frontend` (nginx : SPA + proxy `/api`).

## 3. Architecture (clean architecture + DDD)

Règle de dépendance : `interfaces` et `infrastructure` dépendent de `application`, qui dépend de `domain`. Le domaine n'importe ni FastAPI, ni SQLAlchemy, ni Pandas, ni Pydantic, ni aucune E/S.

```
backend/src/csvclinic/
├── domain/          # contextes bornés, sans framework
│   ├── identity/    # User, AuthSession, Email, PasswordHash
│   ├── workspace/   # Workspace, Membership, Role, RetentionPolicy, politiques d'accès
│   └── cleaning/    # CsvJob (agrégat), CleaningProfile, Table, CleaningOptions, CleaningReport, règles pures, StreamingCleaner
├── application/     # use cases (une classe, méthode execute) + ports (typing.Protocol)
├── infrastructure/  # adaptateurs : SQLAlchemy, Alembic, pandas, stockage local, index SQLite de déduplication, scrypt, horloge, logs, settings
├── interfaces/
│   ├── http/        # FastAPI : routes, schémas Pydantic (camelCase), erreurs, middlewares
│   ├── worker/      # boucle de traitement des jobs QUEUED
│   └── scheduler/   # purge périodique
└── bootstrap.py     # composition root : seul endroit qui câble les adaptateurs
```

Règles d'architecture :
- Les routes n'utilisent jamais de session SQL ni de repository : elles appellent un use case.
- Les repositories retournent des entités du domaine, jamais des modèles ORM (mapping dans `infrastructure/persistence`).
- Toute lecture ou écriture de ressource privée filtre par `workspace_id`. Ressource absente, supprimée ou hors espace → `404` sans détail.
- Les transitions de `CsvJob` passent par ses méthodes (`queue`, `claim`, `complete`, `fail`, `requeue`, `ensure_deletable`). Ne jamais affecter `status` directement.
- Une transaction = un `UnitOfWork` par use case, commit explicite.
- Le temps vient du port `Clock`, les identifiants du port `IdGenerator`. Aucun `datetime.now()` ni `uuid4()` dans domaine ou application.
- Une erreur métier est une `DomainError(kind, code, message, details)`. Le mapping `kind` → statut HTTP est fait uniquement dans `interfaces/http`.

## 4. Règles métier (non négociables)

- **CV-01** — 10 Mo max (`MAX_UPLOAD_MB`), 100 000 lignes de données max (`MAX_DATA_ROWS`, en-tête exclu) : valeurs par défaut du MVP, réglables dans les bornes de `settings.py` (1 à 1024 Mo ; 1 à 10 000 000 lignes). Dépassement → `413` explicite (`FILE_TOO_LARGE` avant lecture complète, `ROW_LIMIT_EXCEEDED` après comptage).
- **CV-02** — UTF-8 et UTF-8 BOM uniquement. Délimiteur `,` ou `;`, détecté sur le premier enregistrement (égalité → `,`). Autre encodage → `400 INVALID_ENCODING`.
- **CV-03** — Doublon = lignes identiques après normalisation, sur toutes les colonnes. On garde la première occurrence, l'ordre est préservé, l'en-tête n'est jamais dédoublonné.
- **CV-04** — Valeurs vides : après trim, comparaison insensible à la casse avec `""`, `N/A`, `null` ; la valeur devient `""`. Aucune conversion numérique : tout est lu en texte.
- **CV-05** — Rapport : `rowsIn`, `rowsOut`, `duplicatesRemoved`, `cellsModified`, `errorCount`. `formulaEscapedCells` est ajouté pour l'échappement CV-08.
- **CV-06** — Un job ne traite qu'un fichier immuable (SHA-256 vérifié par le worker) et une configuration figée au `run`. Un second `run` → `409 CONFLICT`. Un profil n'est référencé que si ses règles égalent exactement une version du profil (`RULES_MISMATCH` sinon). Un renommage ne crée pas de version.
- **CV-07** — `expires_at = created_at + rétention du workspace` (1 à 24 h, 24 h par défaut). La purge supprime fichiers et lignes SQL. Un téléchargement après expiration renvoie `404`, même avant la purge.
- **CV-08** — Export uniquement : toute cellule (en-tête compris) dont le premier caractère non blanc est `=`, `+`, `-` ou `@` reçoit un préfixe `'`.

**Ordre des transformations (figé et testé unitairement)** :
1. Décodage UTF-8 strict, BOM retiré, délimiteur et en-tête détectés, lecture 100 % texte.
2. Trim (si activé), cellules de données.
3. Harmonisation des valeurs vides (si activée), après trim.
4. Déduplication stricte (si activée), sur les lignes normalisées.
5. Comptage du rapport (cellules modifiées comptées sur les lignes conservées).
6. Échappement CV-08 à l'écriture de l'export, sans effet sur le dédoublonnage.

Les étapes 2 à 5 s'appliquent morceau par morceau. La déduplication (4) reste exacte sur tout le fichier : l'index SQLite temporaire garde la première occurrence de chaque ligne.

**Erreurs de traitement** : toute erreur structurelle (colonnes incohérentes, guillemets non fermés, fichier binaire, hash modifié) → job `FAILED` avec `failure.code` et `failure.message` lisible en français. Le worker ne plante jamais (CA-03).

**Worker** : claim `FOR UPDATE SKIP LOCKED` ; lease `JOB_LEASE_SECONDS` ; `attempts` borné par `MAX_ATTEMPTS` ; finalisation protégée par fencing sur `attempts` ; sortie écrite dans un fichier temporaire puis renommée atomiquement. Lecture par morceaux de `PROCESSING_CHUNK_ROWS` lignes ; `processedRows` mis à jour à chaque morceau.

**Critères d'acceptation à couvrir par des tests nommés** : CA-01 (doublons exacts), CA-02 (413 avant traitement), CA-03 (CSV mal formé → FAILED sans crash), CA-04 (lien expiré → 404).

## 5. Sécurité (non négociable)

- Aucun secret dans le dépôt, les logs ou les images. `.env` n'est jamais commité. Les valeurs `change-me` sont refusées au démarrage si `APP_ENV=production`.
- Sessions serveur : cookie `csvclinic_session` (HttpOnly, SameSite=Lax, Secure en production). Le jeton est stocké haché (HMAC avec `SESSION_SECRET`).
- CSRF : en-tête `X-CSRF-Token` obligatoire sur les méthodes non sûres authentifiées. Contrôle de l'en-tête `Origin` sur toutes les méthodes non sûres.
- Autorisation : `ADMIN` (administrateur du compte) gère rétention, membres et supprime n'importe quel job de son espace. `ANALYST` importe, lance, télécharge et supprime ses propres jobs.
- Stockage : hors webroot, clés générées par le serveur (UUID), jamais de chemin fourni par l'utilisateur, confinement vérifié dans `STORAGE_DIR`.
- Téléchargement : `Content-Disposition` sanitisé, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store`.
- Mots de passe : scrypt. Jamais journalisés. Échec de connexion : message générique.
- Erreurs : aucune trace ni détail interne dans les réponses ; `requestId` dans chaque erreur.

## 6. Conventions

- **Python** : annotations partout, mypy strict sur `domain` et `application`. Ruff pour lint et format. Value objects en `@dataclass(frozen=True)`, enums en `StrEnum`. Pas de `print` : logging avec `request_id`.
- **TypeScript** : `strict`, pas de `any`, composants fonctionnels. Types d'API centralisés dans `frontend/src/api/types.ts`. Chaque écran gère vide, chargement, succès et échec.
- **Design** : couleurs, polices et rayons passent par les tokens de `frontend/src/index.css` (`@theme`) ; aucun composant ne cite une teinte brute. Pas de cartes ombrées : des filets (`border-line`), des titres en serif (`font-display`), des données en monospace (`font-mono`).
- **Langue** : messages utilisateur et documentation en français. Identifiants de code en anglais. Codes d'erreur en MAJUSCULES (`FILE_TOO_LARGE`).
- **Tests** :
  - `backend/tests/unit` : aucune E/S, aucune base, aucun réseau. Fakes en mémoire pour les ports.
  - `backend/tests/integration` : PostgreSQL réel via `TEST_DATABASE_URL`, migrations Alembic appliquées. Skippés si la variable est absente.
  - `frontend/e2e` : parcours upload → règles → traitement → rapport → téléchargement → purge, parcours profil (création, application, nouvelle version), suivi de l'avancement, refus des fichiers trop lourds ou trop longs, écran de téléphone sans débordement. `e2e/guide.spec.ts` ne tourne qu'avec `CAPTURE_SCREENSHOTS=1` : il produit les captures du README, sur une pile fraîche.
  - Écrire d'abord les tests des règles métier, puis les adaptateurs.
- **Fixtures** CSV dans `backend/tests/fixtures/` : UTF-8 BOM, CSV vide, mauvais délimiteur, cellules dangereuses, CSV mal formé, doublons exacts.
- **Commentaires** : rares, uniquement pour expliquer le *pourquoi*.

## 7. Commandes

```bash
# Backend (depuis backend/) — uv installe aussi le groupe dev par défaut
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest tests/unit
TEST_DATABASE_URL=postgresql+psycopg://app:change-me@localhost:55544/csvclinic_test uv run pytest
uv run python scripts/export_openapi.py   # régénère docs/openapi.json après tout changement d'API

# Base de test (une fois) : docker run -d --name csvclinic-test-pg -e POSTGRES_USER=app \
#   -e POSTGRES_PASSWORD=change-me -e POSTGRES_DB=csvclinic_test -p 55544:5432 postgres:16-alpine

# Frontend (depuis frontend/)
npm ci
npm run lint && npm run typecheck
npm test
npm run build
E2E_BASE_URL=http://localhost:8080 npm run test:e2e   # stack Compose démarrée requise
CAPTURE_SCREENSHOTS=1 E2E_BASE_URL=http://localhost:8080 npx playwright test e2e/guide.spec.ts e2e/responsive.spec.ts   # captures du README, pile fraîche uniquement

# Stack complète (racine)
cp .env.example .env
docker compose up --build -d
docker compose ps
curl -fsS http://localhost:8080/api/v1/health/ready
```

## 8. Git et livraison

- Ne pas `git commit`, `git push` ni créer de PR sans demande explicite. Le dépôt n'est pas encore initialisé en git.
- README tenu à jour : installation, architecture, décisions et trade-offs (pourquoi Python et Pandas), limites connues.
- Ne jamais dépasser ce que l'application fait réellement dans la documentation (DoD de la spec fonctionnelle).

## 9. Définition de terminé

- Tests unit, integration et E2E verts ; `ruff`, `mypy`, `tsc`, ESLint verts ; build frontend OK.
- `docker compose up --build -d` démarre les six services, et `/api/v1/health/ready` répond `200`.
- CA-01 à CA-04 couverts par des tests nommés.
- Aucune fonction P0 n'exige une intervention SQL.
- Les limites connues sont documentées dans le README, sans promesse au-delà du comportement réel.
