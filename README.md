# CSVClinic

> **Nettoyeur de fichiers CSV** — importez un CSV, choisissez quelques règles, récupérez un fichier corrigé avec un rapport reproductible.

Projet portfolio complet : API Python (FastAPI, Pandas, SQLAlchemy), worker asynchrone, frontend React, PostgreSQL, Docker Compose, tests unitaires, d'intégration et de bout en bout.

## Pourquoi ce SaaS ?

Les CSV exportés depuis des outils différents contiennent souvent des doublons, des encodages problématiques, des colonnes inattendues ou des valeurs manquantes écrites de plusieurs façons (`N/A`, `null`, cellules blanches…).

**Proposition de valeur :** importer un CSV, choisir les règles, obtenir un fichier corrigé et un rapport avant/après.

## Démarrage rapide

Prérequis : Docker et Docker Compose.

```bash
cp .env.example .env          # puis remplacer les valeurs « change-me » hors démo
docker compose up --build -d
docker compose ps             # db, api, worker, scheduler, frontend : tous « Up », api « healthy »
```

- Interface : <http://localhost:8080>
- Sonde de disponibilité : `curl -fsS http://localhost:8080/api/v1/health/ready`
- Documentation OpenAPI : `docs/openapi.json` (et `/api/v1/docs` si `DOCS_ENABLED=true`)

Vérifié sur une pile neuve (volumes vides) : tous les services démarrent, la migration se termine avant l'API, et `/api/v1/health/ready` répond `ok`.

Créez un compte depuis l'écran d'inscription : un espace personnel vous est attribué, dont vous êtes l'administrateur.

**Dataset de démonstration** : [`samples/clients_demo.csv`](samples/clients_demo.csv) (22 lignes, données fictives). Après nettoyage, le rapport attendu est : 22 lignes entrantes, 20 sortantes, 2 doublons supprimés, 7 cellules modifiées, 4 formules neutralisées.

## Utiliser CSVClinic, étape par étape

Chaque étape correspond à une capture, produite par le guide de documentation ([`frontend/e2e/guide.spec.ts`](frontend/e2e/guide.spec.ts)) sur une pile fraîche.

### 1. Créer un compte

Depuis l'écran de connexion, cliquez sur « Créer un compte », puis saisissez une adresse e-mail et un mot de passe. Un espace personnel est créé, et vous en êtes l'administrateur.

![Création de compte](docs/screenshots/01-inscription.png)

### 2. Importer un fichier

Glissez un CSV dans la zone prévue, ou cliquez pour le choisir. Le fichier doit être encodé en UTF-8 (avec ou sans BOM) et séparé par des virgules ou des points-virgules. La page rappelle les limites du serveur : 10 Mo et 100 000 lignes de données au maximum, par défaut.

![Importer un fichier](docs/screenshots/02-importer.png)

Un fichier qui dépasse une limite est refusé dès l'import, avec le message du serveur, et rien n'est traité :

![Fichier refusé : trop de lignes](docs/screenshots/03-limites.png)

### 3. Configurer le nettoyage

L'aperçu des 20 premières lignes et la détection de l'en-tête permettent de vérifier le fichier avant de le traiter. Cochez les règles voulues : espaces, valeurs vides, doublons stricts, première ligne. Les règles sont figées au lancement.

Les règles peuvent aussi être enregistrées comme **profil**, nommé et réutilisable (étape 8).

![Configurer le nettoyage](docs/screenshots/04-configurer.png)

### 4. Lancer et suivre le traitement

« Lancer le nettoyage » met le fichier en file d'attente. La page se met à jour seule : « En file d'attente », puis « En cours de traitement » avec le nombre de lignes déjà traitées, puis le rapport, sans rechargement.

### 5. Lire le rapport

Le rapport compare le fichier avant et après : lignes entrantes et sortantes, doublons supprimés, cellules modifiées, formules neutralisées, erreurs. Il rappelle les règles appliquées et le profil utilisé. Le bouton « Télécharger le fichier nettoyé » donne l'export.

![Rapport de nettoyage](docs/screenshots/05-rapport.png)

### 6. Télécharger le fichier nettoyé

L'export est en UTF-8 avec BOM. Les cellules qui commencent par `=`, `+`, `-` ou `@` reçoivent une apostrophe, pour ne pas être exécutées comme des formules dans un tableur (CV-08).

### 7. Retrouver ses fichiers

La page **Historique** liste vos fichiers avec leur statut, leur date d'import et leur nombre de lignes. « Ouvrir » donne accès au rapport.

![Historique des fichiers](docs/screenshots/06-historique.png)

### 8. Réutiliser et faire évoluer un profil

La page **Profils** liste les profils de l'espace. Modifier les règles d'un profil crée une nouvelle version ; un simple renommage n'en crée pas. L'historique indique, pour chaque version, les règles qui ont changé.

![Liste des profils](docs/screenshots/07-profils.png)

![Historique d'un profil](docs/screenshots/08-profil.png)

Un fichier n'est rattaché à un profil que si ses règles sont exactement celles d'une version. Si vous modifiez une règle après avoir choisi un profil, l'écran de configuration le signale, et le rapport n'indique aucun profil.

### 9. Comprendre un échec

Un CSV mal formé n'empêche pas le lancement : si l'aperçu ne peut pas être affiché, la configuration reste utilisable. Le traitement se termine alors en « Échec », avec le numéro de la ligne fautive.

![Traitement en échec](docs/screenshots/09-echec.png)

### 10. Supprimer un fichier

La suppression demande une confirmation explicite. Sans suppression, les fichiers sont purgés automatiquement à expiration : 24 h par défaut, durée réglable par l'administrateur.

![Confirmation de suppression](docs/screenshots/10-suppression.png)

### 11. Régler la rétention et les membres (administrateur)

La page **Espace** permet à l'administrateur de choisir la durée de conservation des nouveaux fichiers (de 1 à 24 h) et d'ajouter ou de retirer des membres ayant déjà un compte. Un analyste voit ces réglages sans pouvoir les modifier.

![Espace de travail](docs/screenshots/11-espace.png)

### Sur téléphone

Les écrans principaux tiennent sur 390 px de large : aucune page ne déborde, et le tableau d'aperçu défile dans son propre cadre.

![Configurer le nettoyage sur téléphone](docs/screenshots/12-mobile-configurer.png)

### Régénérer les captures

Sur une pile fraîche (le guide crée le compte `analyste@example.com`), depuis le dossier `frontend/` :

```bash
CAPTURE_SCREENSHOTS=1 E2E_BASE_URL=http://localhost:8080 npx playwright test e2e/guide.spec.ts e2e/responsive.spec.ts
```

## Architecture

```text
Navigateur (React / Vite / Tailwind)
        │  HTTPS, même origine (nginx)
        ▼
  frontend (nginx) ── /api ──▶ api (FastAPI)  ──▶  PostgreSQL (db)
                                  │   ▲
                 fichiers hors    │   │ jobs QUEUED (FOR UPDATE SKIP LOCKED)
                 webroot ◀────────┘   │
                 (volume uploads)  worker (traitement par morceaux, pandas)
                                  scheduler (purge quotidienne)
```

Le backend suit une **architecture hexagonale** (clean architecture) : les dépendances pointent vers le domaine.

| Couche | Rôle | Contenu |
|---|---|---|
| `domain/` | Règles métier, sans framework | Agrégat `CsvJob`, pipeline de nettoyage pur, profils et versions, rôles, rétention, erreurs métier |
| `application/` | Use cases et ports | Une classe par cas d'usage, `Protocol` pour la base, le stockage, le codec |
| `infrastructure/` | Adaptateurs | SQLAlchemy, Alembic, pandas, stockage local, index de déduplication SQLite, scrypt, journaux JSON |
| `interfaces/` | Points d'entrée | Routes FastAPI, worker, planificateur |

Contextes bornés (DDD) : `identity` (comptes, sessions), `workspace` (espaces, membres, rôles, rétention), `cleaning` (jobs CSV, règles, profils, rapport).

### Traitement par morceaux (V2)

Le fichier n'est jamais chargé en entier en mémoire :

- **Import** : le fichier est lu par blocs de 1 Mio pour calculer son SHA-256 (vérifié ensuite par le worker), contrôler l'encodage, les octets NUL et les fichiers vides, puis compter les lignes sans les conserver.
- **Traitement** : le worker lit `PROCESSING_CHUNK_ROWS` lignes à la fois (20 000 par défaut), applique les règles morceau par morceau et écrit la sortie au fur et à mesure dans un fichier temporaire, renommé à la fin.
- **Doublons entre morceaux** : une ligne est un doublon si une ligne identique a déjà été conservée, même dans un autre morceau. Les empreintes (BLAKE2b, 16 octets) sont stockées dans une base SQLite temporaire sur disque : la mémoire ne dépend pas du nombre de lignes distinctes.
- **Progression** : `processedRows` est mis à jour à chaque morceau et affiché sur la page du fichier.

### Structure du dépôt

```text
.
├── backend/            API, worker, planificateur, migrations Alembic, tests Python
├── frontend/           SPA React + Vite + TypeScript + Tailwind, tests Vitest et Playwright
├── samples/            Jeu de données synthétique
├── docs/openapi.json   Contrat OpenAPI généré par le backend
├── docs/screenshots/   Captures du guide d'utilisation
├── compose.yml         Pile complète : db, migrate, api, worker, scheduler, frontend
├── .env.example        Variables de configuration (à copier en .env)
├── .github/workflows/  Pipeline CI
├── CLAUDE.md           Règles de travail pour l'assistant de développement
├── FUNCTIONAL_SPEC.md  Spécification fonctionnelle
└── TECHNICAL_SPEC.md   Spécification technique
```

## Règles métier implémentées

| Règle | Mise en œuvre |
|---|---|
| CV-01 — 10 Mo, 100 000 lignes | Valeurs par défaut, réglables (`MAX_UPLOAD_MB`, `MAX_DATA_ROWS`). `413 FILE_TOO_LARGE` (avant lecture complète) et `413 ROW_LIMIT_EXCEEDED` (après comptage) |
| CV-02 — UTF-8 / BOM, `,` ou `;` | Décodage strict, délimiteur détecté sur le premier enregistrement, `400 INVALID_ENCODING` sinon |
| CV-03 — doublons stricts | Lignes identiques après normalisation, sur toutes les colonnes, première occurrence conservée (y compris entre morceaux) |
| CV-04 — valeurs vides | `""`, `N/A`, `null` (insensible à la casse, après trim) → cellule vide ; tout est lu en texte |
| CV-05 — rapport | `rowsIn`, `rowsOut`, `duplicatesRemoved`, `cellsModified`, `errorCount` (+ `formulaEscapedCells`) |
| CV-06 — job immuable | SHA-256 du fichier vérifié par le worker ; configuration figée au `run` ; second `run` → `409`. Profil référencé seulement si les règles correspondent exactement à sa version, sinon `RULES_MISMATCH` |
| CV-07 — rétention | `expires_at = création + rétention de l'espace` (1 à 24 h) ; téléchargement expiré → `404` |
| CV-08 — injection de formules | En export, les cellules commençant par `=`, `+`, `-` ou `@` reçoivent un préfixe `'` |

Ordre des transformations (figé et testé) : décodage → trim → harmonisation des vides → déduplication → comptage → échappement de l'export. Les étapes trim à comptage s'appliquent morceau par morceau ; la déduplication reste exacte sur tout le fichier.

### Critères d'acceptation

| Critère | Couverture automatisée |
|---|---|
| CA-01 — deux lignes identiques ⇒ une ligne et un signalement | `test_identical_rows_collapse_into_one_and_the_report_says_so`, `test_exact_duplicates_are_removed_and_the_first_occurrence_is_kept`, parcours E2E |
| CA-02 — 413 avant traitement | `test_a_file_above_the_limit_is_refused_before_it_is_processed`, `test_files_above_the_size_limit_are_refused_and_leave_nothing_behind` |
| CA-03 — CSV mal formé ⇒ FAILED lisible, worker vivant | `test_a_malformed_file_ends_as_a_visible_failure`, `test_a_malformed_csv_fails_with_a_readable_error_and_the_worker_keeps_going`, E2E |
| CA-04 — lien expiré ⇒ inactif | `test_an_expired_download_link_stops_working` (unitaire), `test_an_expired_download_link_stops_working_after_expiry` (PostgreSQL) |

## Sécurité et confidentialité

- **Sessions serveur** : cookie `csvclinic_session` (HttpOnly, SameSite=Lax, Secure en production). Seule l'empreinte HMAC du jeton est stockée.
- **CSRF** : jeton de session renvoyé dans l'en-tête `X-CSRF-Token` pour toute requête non sûre ; contrôle de l'en-tête `Origin`.
- **Autorisation côté API** : toute ressource est filtrée par espace ; une ressource absente ou hors espace renvoie `404` sans détail.
- **Rôles** : l'administrateur gère la rétention et les membres, et peut supprimer tout fichier et tout profil de son espace ; l'analyste importe, lance, télécharge et supprime ses propres fichiers, et modifie ses propres profils.
- **Mots de passe** : scrypt, jamais journalisés, messages de connexion génériques, limitation de tentatives.
- **Journaux** : JSON structuré, `requestId` dans chaque log et chaque erreur, aucun secret ni contenu de fichier.
- **Conteneurs** : utilisateur non-root, base sur réseau interne sans port publié, en-têtes de sécurité (CSP, nosniff, frame-ancestors).
- **Configuration** : au démarrage, `APP_ENV=production` refuse les valeurs `change-me` et exige des cookies `Secure`.

## Configuration

Toutes les variables sont listées dans [`.env.example`](.env.example). Principales :

| Variable | Défaut | Rôle |
|---|---|---|
| `DATABASE_URL` | — | URL SQLAlchemy (`db` dans Compose, pas `localhost`) |
| `STORAGE_DIR` | `/data/uploads` | Dossier des fichiers, hors webroot |
| `MAX_UPLOAD_MB` | `10` | Taille maximale d'un import (1 à 1024) |
| `MAX_DATA_ROWS` | `100000` | Lignes de données maximales, en-tête exclu (1 à 10 000 000) |
| `PROCESSING_CHUNK_ROWS` | `20000` | Lignes lues à chaque passe du worker (1 000 à 500 000) |
| `DEFAULT_RETENTION_HOURS` | `24` | Rétention initiale d'un espace |
| `SESSION_SECRET` | — | Clé HMAC des sessions (à changer) |
| `COOKIE_SECURE` | `false` | `true` obligatoire derrière HTTPS |
| `MAX_ATTEMPTS` / `JOB_LEASE_SECONDS` | `3` / `300` | Reprise après crash du worker |
| `PURGE_INTERVAL_SECONDS` | `86400` | Fréquence de la purge |

Les valeurs de CV-01 (10 Mo, 100 000 lignes) restent celles par défaut. Les modifier change la limite de toute l'instance, pas d'un seul espace.

## API

Préfixe `/api/v1`, JSON en camelCase, erreurs au format stable `{"error": {"code", "message", "requestId", "fields"?}}`, listes paginées `{"items", "page", "pageSize", "total"}`.

| Méthode | Route | Objet |
|---|---|---|
| `POST` | `/auth/register`, `/auth/login`, `/auth/logout` | Compte et session |
| `GET` | `/auth/me` | Session courante, espace, rôle, jeton CSRF |
| `GET` | `/limits` | Limites d'import publiées (taille, lignes) |
| `GET` / `PATCH` | `/workspace` | Espace et rétention (admin pour la modification) |
| `GET` / `POST` / `DELETE` | `/workspace/members[/{userId}]` | Membres (admin) |
| `POST` | `/csv/jobs` | Import (multipart `file`) → `UPLOADED` |
| `GET` | `/csv/jobs` | Historique paginé |
| `GET` | `/csv/jobs/{id}` | Statut, profil, configuration, règles appliquées, progression, rapport |
| `GET` | `/csv/jobs/{id}/preview` | Aperçu limité à 20 lignes |
| `POST` | `/csv/jobs/{id}/run` | Figer les règles (avec `profileId` et `profileVersion` optionnels) et mettre en file → `QUEUED` |
| `GET` | `/csv/jobs/{id}/download` | Export si `COMPLETED` |
| `DELETE` | `/csv/jobs/{id}` | Purge des fichiers et de la ligne |
| `GET` / `POST` | `/cleaning-profiles` | Profils de l'espace (liste paginée, création) |
| `GET` / `PATCH` / `DELETE` | `/cleaning-profiles/{id}` | Lecture, modification (nouvelle version si les règles changent), suppression |
| `GET` | `/cleaning-profiles/{id}/versions` | Historique des versions, la plus récente en premier |
| `GET` | `/health/live`, `/health/ready` | Sondes de santé |

## Développement local

### Backend

```bash
cd backend
uv sync                                   # Python 3.12, dépendances dev incluses
uv run alembic upgrade head               # nécessite DATABASE_URL (voir ci-dessous)
uv run uvicorn csvclinic.interfaces.http.app:create_app --factory --reload
uv run python -m csvclinic.interfaces.worker    # dans un second terminal
```

### Frontend

```bash
cd frontend
npm ci
npm run dev                               # proxy /api vers http://127.0.0.1:8000
```

## Tests

| Niveau | Commande | Contenu |
|---|---|---|
| Backend unitaire | `uv run pytest tests/unit` | Domaine, règles, profils et versions, use cases avec adaptateurs en mémoire, codec pandas, fixtures CSV, sécurité, API HTTP (contrat) |
| Backend intégration | `TEST_DATABASE_URL=… uv run pytest tests/integration` | PostgreSQL réel : migrations vs modèles, verrous `SKIP LOCKED`, workers concurrents, reprise après crash, purge, profils, gros fichiers traités par morceaux (doublons entre morceaux), parcours HTTP |
| Frontend unitaire | `npm test` | Client HTTP, validation, règles, import, configuration, profils, rapport, routage protégé |
| Bout en bout | `E2E_BASE_URL=http://localhost:8080 npm run test:e2e` | Stack Compose : inscription, import (refus d'un fichier non CSV, de plus de 10 Mo, de plus de 100 000 lignes), règles, avancement, rapport, export, suppression, profil (création, application, nouvelle version), CSV mal formé, écran de téléphone sans débordement |

Le test d'avancement simule une fois l'état « en cours » : un fichier de 22 lignes est traité plus vite que l'intervalle d'interrogation de la page. Le reste du suivi est réel.

Qualité : `uv run ruff check . && uv run ruff format --check . && uv run mypy` (mypy strict sur `src`), `npm run lint && npm run typecheck`. Au dernier passage : 297 tests backend (couverture 93 %), 56 tests frontend, 8 scénarios E2E verts, plus le guide de documentation (exécuté seulement avec `CAPTURE_SCREENSHOTS=1`).

Les tests d'intégration utilisent une base PostgreSQL éphémère. Exemple local :

```bash
docker run -d --name csvclinic-test-pg -e POSTGRES_USER=app -e POSTGRES_PASSWORD=change-me \
  -e POSTGRES_DB=csvclinic_test -p 55544:5432 postgres:16-alpine
TEST_DATABASE_URL=postgresql+psycopg://app:change-me@localhost:55544/csvclinic_test \
  uv run pytest --cov=csvclinic
```

## Intégration continue

`.github/workflows/ci.yml` exécute, à chaque push et pull request : lint, types et tests backend (avec un service PostgreSQL), lint, types, tests, build et audit des dépendances frontend, puis démarre la pile Compose, vérifie la sonde de disponibilité et lance le parcours E2E.

## Décisions et compromis

- **Python et pandas** : l'écosystème CSV est mature, pandas lit de gros volumes de façon vectorisée, et FastAPI apporte la validation et la documentation OpenAPI. Le compromis : pandas est plus lent que le module `csv` seul, et son moteur `python` (voir ci-dessous) l'est encore davantage.
- **Lecture par morceaux et déduplication exacte (V2)** : la mémoire est bornée par `PROCESSING_CHUNK_ROWS`, pas par la taille du fichier. Les doublons entre morceaux sont détectés exactement grâce à un index SQLite temporaire sur disque, qui ne contient qu'une empreinte par ligne distincte et disparaît à la fin du traitement. Le compromis : une écriture par ligne distincte, et un fichier temporaire qui grandit avec le nombre de lignes distinctes.
- **Moteur `python` de pandas pour la détection des lignes courtes (V2)** : le moteur C complète silencieusement une ligne trop courte par des cellules vides, ce qui rend une ligne tronquée indiscernable d'une ligne réelle. Lu avec `keep_default_na=False` et `na_values=[]`, le moteur `python` complète par `NaN` et laisse les cellules vides réelles en `""` : la détection est exacte. Mesure locale sur 15 Mio et 200 000 lignes : moteur C 0,24 s, moteur `python` 0,64 s, module `csv` seul 0,18 s. Le surcoût est accepté pour l'exactitude.
- **Profils versionnés et rattachement strict (V2)** : un fichier n'est rattaché à un profil que si ses règles sont exactement celles d'une version, sinon `RULES_MISMATCH`. Un renommage ne crée pas de version. Supprimer un profil remet sa clé à vide sur les fichiers déjà lancés, mais leur nom et leur numéro de version sont copiés : leur trace ne dépend pas de la présence du profil.
- **Limites réglables (V2)** : 10 Mo et 100 000 lignes restent les valeurs par défaut de CV-01. Les bornes fixent ce que l'instance accepte. Le navigateur lit les limites publiées par l'API au lieu de les coder en dur.
- **Aperçu non bloquant** : un aperçu refusé (fichier mal formé) n'empêche pas le lancement. C'est le traitement qui signale le problème, avec un état `FAILED` lisible (CA-03).
- **Interface « paillasse »** : titres en serif, données en monospace, filets fins au lieu de cartes et d'ombres, un seul vert pour les actions et les états. Le compromis : une identité marquée, moins neutre qu'un tableau de bord standard. Les polices sont celles du système : aucune police externe, donc une CSP stricte sans exception.
- **Worker en base de données plutôt qu'une file dédiée (Redis, RabbitMQ)** : PostgreSQL est déjà la source de vérité. `FOR UPDATE SKIP LOCKED`, un bail (`locked_at`) et un compteur de tentatives suffisent à garantir qu'un job n'est traité qu'une fois et reprend après un crash. Le compromis : le débit reste celui d'une base relationnelle, largement suffisant pour ce périmètre.
- **Sessions serveur plutôt que JWT** : révocation immédiate (déconnexion, retrait d'un membre), pas de secret côté navigateur. Le compromis : une lecture en base par requête authentifiée.
- **Fencing par tentative** : si un worker lent finit après la reprise d'un autre, son résultat est écarté. Sans cela, deux workers pourraient écrire un état incohérent.
- **Export neutralisé pour tableurs (CV-08)** : un nombre négatif (`-5`) reçoit aussi le préfixe `'`. C'est une conséquence assumée de la règle : la protection contre l'injection de formules prime sur la pureté numérique du fichier exporté.
- **Un compte, un espace** : simplifie l'autorisation et évite de devoir choisir un espace actif. Le compromis : pas de partage entre espaces, donc pas de profil partagé entre espaces.
- **Rattachement sur compte existant** : sans envoi d'e-mail, l'administrateur ajoute un membre déjà inscrit. Une invitation par lien serait l'évolution naturelle.
- **Rétention appliquée à la création** : changer la rétention n'affecte que les nouveaux fichiers ; les échéances existantes restent figées, ce qui est prévisible pour l'utilisateur.
- **Stockage local (volume Docker)** : simple et suffisant pour une démo. Un déploiement multi-machines remplacerait l'adaptateur par un stockage objet, sans toucher au domaine.

## Limites connues

- **CI non exécutée à distance** : `.github/workflows/ci.yml` n'a pas tourné sur GitHub, le projet n'ayant pas de dépôt distant pendant le développement. Ses commandes ont été rejouées en local.
- **Accessibilité non auditée** : pas d'audit par outil, pas de parcours clavier complet, contrastes non mesurés. Le focus, les libellés et les messages de champ sont gérés dans les composants.
- **Mobile contrôlé en partie** : le test vérifie l'absence de débordement horizontal à 390 px sur les écrans principaux ; chaque écran n'a pas fait l'objet d'une revue visuelle.
- **Base indisponible** : `/health/ready` répond `503` (testé). Le comportement d'une écriture pendant une panne de base n'est pas testé.
- **Limitation de débit en mémoire** : elle est propre à chaque instance de l'API. Avec plusieurs réplicas, il faudrait un stockage partagé (Redis).
- **Pas de HTTPS dans la pile locale** : `COOKIE_SECURE=false` pour la démo en `http://localhost`. En production, HTTPS est fourni par un reverse proxy, et `COOKIE_SECURE=true` est imposé.
- **Un seul processus de purge** : la purge est idempotente, mais la planification est une boucle simple, sans verrou distribué.
- **Pas de réparation automatique** ni de détection de types : hors périmètre.
- **Énumération possible à l'inscription** : un message indique qu'une adresse est déjà utilisée. La limitation de tentatives et l'usage d'un e-mail réel en limitent la portée.
- **Erreurs non fatales** : le traitement fait échouer le job à la première erreur structurelle. Le champ `errorCount` est donc `0` pour un job terminé, et réservé aux évolutions.
- **Gros fichiers à l'échelle maximale non mesurés** : les tests couvrent 60 000 lignes avec doublons entre morceaux sur PostgreSQL, et le refus d'un fichier au-delà de la limite configurée. La configuration accepte jusqu'à 1 Gio et 10 000 000 de lignes, mais ces bornes n'ont pas été mesurées dans ce dépôt.
- **Numéro de ligne d'une erreur de structure** : quand plusieurs lignes sont fautives, le numéro signalé peut varier selon la taille des morceaux (ligne 3 ou 4 selon le cas). Le message reste lisible et le job échoue.
- **Profils** : pas de partage entre espaces ; un analyste ne modifie ni ne supprime les profils créés par d'autres.
- **Animation non enregistrée** : les captures sont produites par le guide, mais l'animation du parcours reste à enregistrer.
- **Licence** : à choisir au moment de la publication (par exemple MIT). Aucune licence n'est présumée.

## Étapes de réalisation

- [x] M1 — Auth, upload et aperçu
- [x] M2 — Worker, règles de nettoyage et export
- [x] M3 — Rapport, rétention et tests
- [x] V2 — Historique des règles, profils de nettoyage, gros fichiers par chunks

## Documentation

- [Spécification fonctionnelle](FUNCTIONAL_SPEC.md) : utilisateurs, parcours, règles métier et critères d'acceptation.
- [Spécification technique](TECHNICAL_SPEC.md) : architecture, modèle de données, endpoints, intégrité, sécurité.
- [Contrat OpenAPI](docs/openapi.json) : généré par `uv run python scripts/export_openapi.py`.
