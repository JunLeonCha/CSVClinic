"""Composition root : câble les adaptateurs et les use cases. Seul module qui connaît tout."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from functools import partial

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
)
from csvclinic.application.policies import AuthPolicy, ProcessingPolicy, UploadPolicy
from csvclinic.application.ports import (
    Clock,
    FileStorage,
    IdGenerator,
    PasswordHasher,
    RateLimiter,
    SeenRowsStore,
    TableCodec,
    UnitOfWorkFactory,
)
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
from csvclinic.domain.workspace.value_objects import RetentionPolicy
from csvclinic.infrastructure.csv_codec import PandasTableCodec
from csvclinic.infrastructure.persistence.database import (
    create_database_engine,
    create_session_factory,
    database_is_ready,
)
from csvclinic.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from csvclinic.infrastructure.rate_limiter import InMemoryRateLimiter
from csvclinic.infrastructure.security import HmacSessionTokens, ScryptPasswordHasher
from csvclinic.infrastructure.seen_rows import SqliteSeenRowsStore
from csvclinic.infrastructure.settings import Settings
from csvclinic.infrastructure.storage import LocalFileStorage
from csvclinic.infrastructure.system import SystemClock, UuidGenerator


@dataclass(frozen=True)
class Adapters:
    """Remplacements optionnels des adaptateurs, utilisés par les tests."""

    clock: Clock | None = None
    ids: IdGenerator | None = None
    storage: FileStorage | None = None
    codec: TableCodec | None = None
    hasher: PasswordHasher | None = None
    rate_limiter: RateLimiter | None = None
    seen_rows: SeenRowsStore | None = None
    uow_factory: UnitOfWorkFactory | None = None
    readiness_check: Callable[[], bool] | None = None


@dataclass(frozen=True)
class Container:
    settings: Settings
    is_ready: Callable[[], bool]
    register_user: RegisterUser
    authenticate_user: AuthenticateUser
    end_session: EndSession
    get_current_session: GetCurrentSession
    get_workspace: GetWorkspace
    update_retention: UpdateRetention
    list_members: ListMembers
    add_member: AddMember
    remove_member: RemoveMember
    upload_csv: UploadCsv
    list_csv_jobs: ListCsvJobs
    get_csv_job: GetCsvJob
    preview_csv_job: PreviewCsvJob
    run_csv_job: RunCsvJob
    download_csv_job: DownloadCsvJob
    delete_csv_job: DeleteCsvJob
    process_next_job: ProcessNextCsvJob
    purge_expired_jobs: PurgeExpiredJobs
    list_profiles: ListCleaningProfiles
    create_profile: CreateCleaningProfile
    get_profile: GetCleaningProfile
    revise_profile: ReviseCleaningProfile
    list_profile_versions: ListProfileVersions
    delete_profile: DeleteCleaningProfile


def _always_ready() -> bool:
    return True


def build_container(settings: Settings, adapters: Adapters | None = None) -> Container:
    overrides = adapters or Adapters()
    clock = overrides.clock or SystemClock()
    ids = overrides.ids or UuidGenerator()
    hasher = overrides.hasher or ScryptPasswordHasher()
    tokens = HmacSessionTokens(settings.session_secret.get_secret_value().encode("utf-8"))
    storage = overrides.storage or LocalFileStorage(settings.storage_dir)
    codec = overrides.codec or PandasTableCodec()
    seen_rows = overrides.seen_rows or SqliteSeenRowsStore()
    rate_limiter = overrides.rate_limiter or InMemoryRateLimiter(clock)

    uow_factory: UnitOfWorkFactory
    is_ready: Callable[[], bool]
    if overrides.uow_factory is not None:
        uow_factory = overrides.uow_factory
        is_ready = overrides.readiness_check or _always_ready
    else:
        engine = create_database_engine(settings.database_url)
        uow_factory = partial(SqlAlchemyUnitOfWork, create_session_factory(engine))
        is_ready = partial(database_is_ready, engine)

    auth_policy = AuthPolicy(
        session_ttl=timedelta(hours=settings.session_ttl_hours),
        login_rate_limit=settings.login_rate_limit,
    )
    upload_policy = UploadPolicy(
        max_bytes=settings.max_upload_bytes,
        upload_rate_limit=settings.upload_rate_limit_per_hour,
        max_rows=settings.max_data_rows,
    )
    processing_policy = ProcessingPolicy(
        lease=timedelta(seconds=settings.job_lease_seconds),
        max_attempts=settings.max_attempts,
        max_rows=settings.max_data_rows,
        chunk_rows=settings.processing_chunk_rows,
    )

    return Container(
        settings=settings,
        is_ready=is_ready,
        register_user=RegisterUser(
            uow_factory=uow_factory,
            hasher=hasher,
            tokens=tokens,
            ids=ids,
            clock=clock,
            policy=auth_policy,
            default_retention=RetentionPolicy(settings.default_retention_hours),
        ),
        authenticate_user=AuthenticateUser(
            uow_factory=uow_factory,
            hasher=hasher,
            tokens=tokens,
            clock=clock,
            rate_limiter=rate_limiter,
            policy=auth_policy,
        ),
        end_session=EndSession(uow_factory=uow_factory, tokens=tokens),
        get_current_session=GetCurrentSession(uow_factory=uow_factory, tokens=tokens, clock=clock),
        get_workspace=GetWorkspace(uow_factory=uow_factory),
        update_retention=UpdateRetention(uow_factory=uow_factory),
        list_members=ListMembers(uow_factory=uow_factory),
        add_member=AddMember(uow_factory=uow_factory, clock=clock),
        remove_member=RemoveMember(uow_factory=uow_factory),
        upload_csv=UploadCsv(
            uow_factory=uow_factory,
            storage=storage,
            codec=codec,
            ids=ids,
            clock=clock,
            rate_limiter=rate_limiter,
            policy=upload_policy,
        ),
        list_csv_jobs=ListCsvJobs(uow_factory=uow_factory, clock=clock),
        get_csv_job=GetCsvJob(uow_factory=uow_factory, clock=clock),
        preview_csv_job=PreviewCsvJob(
            uow_factory=uow_factory, clock=clock, storage=storage, codec=codec
        ),
        run_csv_job=RunCsvJob(uow_factory=uow_factory, clock=clock),
        download_csv_job=DownloadCsvJob(uow_factory=uow_factory, clock=clock, storage=storage),
        delete_csv_job=DeleteCsvJob(
            uow_factory=uow_factory,
            clock=clock,
            storage=storage,
            policy=processing_policy,
        ),
        process_next_job=ProcessNextCsvJob(
            uow_factory=uow_factory,
            storage=storage,
            codec=codec,
            seen_rows=seen_rows,
            clock=clock,
            policy=processing_policy,
        ),
        purge_expired_jobs=PurgeExpiredJobs(
            uow_factory=uow_factory,
            storage=storage,
            clock=clock,
            policy=processing_policy,
        ),
        list_profiles=ListCleaningProfiles(uow_factory=uow_factory),
        create_profile=CreateCleaningProfile(uow_factory=uow_factory, ids=ids, clock=clock),
        get_profile=GetCleaningProfile(uow_factory=uow_factory),
        revise_profile=ReviseCleaningProfile(uow_factory=uow_factory, clock=clock),
        list_profile_versions=ListProfileVersions(uow_factory=uow_factory),
        delete_profile=DeleteCleaningProfile(uow_factory=uow_factory),
    )
