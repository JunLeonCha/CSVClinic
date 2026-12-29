"""Assemblage des use cases avec des adaptateurs en mémoire, pour les tests d'application."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from csvclinic.application.access import Principal
from csvclinic.application.csv_job_use_cases import (
    DeleteCsvJob,
    DownloadCsvJob,
    GetCsvJob,
    ListCsvJobs,
    PreviewCsvJob,
    RunCsvJob,
    UploadCsv,
)
from csvclinic.application.identity_use_cases import (
    AuthenticateUser,
    EndSession,
    GetCurrentSession,
    RegisterUser,
    SessionView,
)
from csvclinic.application.policies import AuthPolicy, ProcessingPolicy, UploadPolicy
from csvclinic.application.ports import FileStorage, SeenRowsStore, TableCodec
from csvclinic.application.processing_use_cases import ProcessNextCsvJob, PurgeExpiredJobs
from csvclinic.application.profile_use_cases import (
    CreateCleaningProfile,
    DeleteCleaningProfile,
    GetCleaningProfile,
    ListCleaningProfiles,
    ListProfileVersions,
    ReviseCleaningProfile,
)
from csvclinic.application.workspace_use_cases import (
    AddMember,
    GetWorkspace,
    ListMembers,
    RemoveMember,
    UpdateRetention,
)
from csvclinic.domain.cleaning.csv_format import DEFAULT_MAX_DATA_ROWS
from csvclinic.domain.workspace.value_objects import RetentionPolicy
from csvclinic.infrastructure.csv_codec import PandasTableCodec
from csvclinic.infrastructure.rate_limiter import InMemoryRateLimiter
from tests.fakes import (
    FakeClock,
    FakeHasher,
    MemoryDatabase,
    MemorySeenRowsStore,
    MemoryStorage,
    MemoryUnitOfWork,
    SequentialIds,
    SequentialTokens,
)

PASSWORD = "mot-de-passe-long-1"


@dataclass
class Stack:
    """Un jeu complet de dépendances en mémoire, avec des politiques serrées pour les tests."""

    db: MemoryDatabase = field(default_factory=MemoryDatabase)
    clock: FakeClock = field(default_factory=FakeClock)
    ids: SequentialIds = field(default_factory=SequentialIds)
    tokens: SequentialTokens = field(default_factory=SequentialTokens)
    hasher: FakeHasher = field(default_factory=FakeHasher)
    storage: MemoryStorage = field(default_factory=MemoryStorage)
    codec: PandasTableCodec = field(default_factory=PandasTableCodec)
    seen_rows_store: MemorySeenRowsStore = field(default_factory=MemorySeenRowsStore)
    login_rate_limit: int = 3
    upload_rate_limit: int = 100
    max_upload_bytes: int = 10 * 1024 * 1024
    max_rows: int = DEFAULT_MAX_DATA_ROWS
    # Petit morceau : les tests exercent ainsi le traitement sur plusieurs morceaux.
    chunk_rows: int = 3
    lease: timedelta = timedelta(minutes=5)
    max_attempts: int = 3

    def __post_init__(self) -> None:
        self.rate_limiter = InMemoryRateLimiter(self.clock)

    def uow_factory(self) -> MemoryUnitOfWork:
        return MemoryUnitOfWork(self.db)

    @property
    def auth_policy(self) -> AuthPolicy:
        return AuthPolicy(session_ttl=timedelta(hours=12), login_rate_limit=self.login_rate_limit)

    @property
    def processing_policy(self) -> ProcessingPolicy:
        return ProcessingPolicy(
            lease=self.lease,
            max_attempts=self.max_attempts,
            max_rows=self.max_rows,
            chunk_rows=self.chunk_rows,
        )

    def register_user(self) -> RegisterUser:
        return RegisterUser(
            uow_factory=self.uow_factory,
            hasher=self.hasher,
            tokens=self.tokens,
            ids=self.ids,
            clock=self.clock,
            policy=self.auth_policy,
            default_retention=RetentionPolicy(24),
        )

    def authenticate_user(self) -> AuthenticateUser:
        return AuthenticateUser(
            uow_factory=self.uow_factory,
            hasher=self.hasher,
            tokens=self.tokens,
            clock=self.clock,
            rate_limiter=self.rate_limiter,
            policy=self.auth_policy,
        )

    def get_current_session(self) -> GetCurrentSession:
        return GetCurrentSession(uow_factory=self.uow_factory, tokens=self.tokens, clock=self.clock)

    def end_session(self) -> EndSession:
        return EndSession(uow_factory=self.uow_factory, tokens=self.tokens)

    def get_workspace(self) -> GetWorkspace:
        return GetWorkspace(uow_factory=self.uow_factory)

    def update_retention(self) -> UpdateRetention:
        return UpdateRetention(uow_factory=self.uow_factory)

    def list_members(self) -> ListMembers:
        return ListMembers(uow_factory=self.uow_factory)

    def add_member(self) -> AddMember:
        return AddMember(uow_factory=self.uow_factory, clock=self.clock)

    def remove_member(self) -> RemoveMember:
        return RemoveMember(uow_factory=self.uow_factory)

    def upload_csv(self) -> UploadCsv:
        return UploadCsv(
            uow_factory=self.uow_factory,
            storage=self.storage,
            codec=self.codec,
            ids=self.ids,
            clock=self.clock,
            rate_limiter=self.rate_limiter,
            policy=UploadPolicy(
                max_bytes=self.max_upload_bytes,
                upload_rate_limit=self.upload_rate_limit,
                max_rows=self.max_rows,
            ),
        )

    def list_csv_jobs(self) -> ListCsvJobs:
        return ListCsvJobs(uow_factory=self.uow_factory, clock=self.clock)

    def get_csv_job(self) -> GetCsvJob:
        return GetCsvJob(uow_factory=self.uow_factory, clock=self.clock)

    def preview_csv_job(self) -> PreviewCsvJob:
        return PreviewCsvJob(
            uow_factory=self.uow_factory,
            clock=self.clock,
            storage=self.storage,
            codec=self.codec,
        )

    def run_csv_job(self) -> RunCsvJob:
        return RunCsvJob(uow_factory=self.uow_factory, clock=self.clock)

    def download_csv_job(self) -> DownloadCsvJob:
        return DownloadCsvJob(uow_factory=self.uow_factory, clock=self.clock, storage=self.storage)

    def delete_csv_job(self) -> DeleteCsvJob:
        return DeleteCsvJob(
            uow_factory=self.uow_factory,
            clock=self.clock,
            storage=self.storage,
            policy=self.processing_policy,
        )

    def process_next_job(
        self,
        codec: TableCodec | None = None,
        storage: FileStorage | None = None,
    ) -> ProcessNextCsvJob:
        seen: SeenRowsStore = self.seen_rows_store
        return ProcessNextCsvJob(
            uow_factory=self.uow_factory,
            storage=storage or self.storage,
            codec=codec or self.codec,
            seen_rows=seen,
            clock=self.clock,
            policy=self.processing_policy,
        )

    def purge_expired_jobs(self, storage: FileStorage | None = None) -> PurgeExpiredJobs:
        return PurgeExpiredJobs(
            uow_factory=self.uow_factory,
            storage=storage or self.storage,
            clock=self.clock,
            policy=self.processing_policy,
        )

    def list_profiles(self) -> ListCleaningProfiles:
        return ListCleaningProfiles(uow_factory=self.uow_factory)

    def create_profile(self) -> CreateCleaningProfile:
        return CreateCleaningProfile(uow_factory=self.uow_factory, ids=self.ids, clock=self.clock)

    def get_profile(self) -> GetCleaningProfile:
        return GetCleaningProfile(uow_factory=self.uow_factory)

    def revise_profile(self) -> ReviseCleaningProfile:
        return ReviseCleaningProfile(uow_factory=self.uow_factory, clock=self.clock)

    def list_profile_versions(self) -> ListProfileVersions:
        return ListProfileVersions(uow_factory=self.uow_factory)

    def delete_profile(self) -> DeleteCleaningProfile:
        return DeleteCleaningProfile(uow_factory=self.uow_factory)

    def sign_up(self, email: str = "alice@example.com") -> SessionView:
        return self.register_user().execute(email=email, password=PASSWORD).view

    def principal_for(self, view: SessionView) -> Principal:
        """Contexte d'appel relu depuis l'état courant : l'appartenance a pu changer."""
        return Principal(user_id=view.user.id, membership=self.db.memberships.get(view.user.id))

    def detach_from_workspace(self, view: SessionView) -> None:
        """Simule un utilisateur « hors espace » : appartenance retirée, compte conservé."""
        self.db.memberships.pop(view.user.id, None)
