import { apiRequest, apiUpload, setCsrfToken } from "./client";
import type {
  CleaningOptions,
  CleaningProfile,
  CsvJob,
  Limits,
  Member,
  Page,
  Preview,
  ProfileVersion,
  Role,
  RunOptions,
  Session,
  Workspace,
} from "./types";

// Chaque fonction correspond à une route du contrat HTTP (docs/openapi.json).

export async function fetchSession(): Promise<Session> {
  const session = await apiRequest<Session>("/auth/me");
  setCsrfToken(session.csrfToken);
  return session;
}

export async function register(email: string, password: string): Promise<Session> {
  const session = await apiRequest<Session>("/auth/register", {
    method: "POST",
    body: { email, password },
  });
  setCsrfToken(session.csrfToken);
  return session;
}

export async function login(email: string, password: string): Promise<Session> {
  const session = await apiRequest<Session>("/auth/login", {
    method: "POST",
    body: { email, password },
  });
  setCsrfToken(session.csrfToken);
  return session;
}

export async function logout(): Promise<undefined> {
  await apiRequest<undefined>("/auth/logout", { method: "POST" });
  setCsrfToken(null);
  return undefined;
}

export function getLimits(): Promise<Limits> {
  return apiRequest<Limits>("/limits");
}

export function uploadCsv(file: File): Promise<CsvJob> {
  const form = new FormData();
  form.append("file", file, file.name);
  return apiUpload<CsvJob>("/csv/jobs", form);
}

export function listJobs(page: number, pageSize: number): Promise<Page<CsvJob>> {
  return apiRequest<Page<CsvJob>>(`/csv/jobs?page=${page}&pageSize=${pageSize}`);
}

export function getJob(jobId: string): Promise<CsvJob> {
  return apiRequest<CsvJob>(`/csv/jobs/${jobId}`);
}

export function getPreview(jobId: string): Promise<Preview> {
  return apiRequest<Preview>(`/csv/jobs/${jobId}/preview`);
}

/** Lance le job. Le profil n'est joint que si les règles sont exactement celles de sa version. */
export function runJob(
  jobId: string,
  options: RunOptions,
  profile: { profileId: string; profileVersion: number } | null,
): Promise<CsvJob> {
  return apiRequest<CsvJob>(`/csv/jobs/${jobId}/run`, {
    method: "POST",
    body: {
      ...options,
      profileId: profile?.profileId ?? null,
      profileVersion: profile?.profileVersion ?? null,
    },
  });
}

export function deleteJob(jobId: string): Promise<undefined> {
  return apiRequest<undefined>(`/csv/jobs/${jobId}`, { method: "DELETE" });
}

export function listProfiles(page: number, pageSize: number): Promise<Page<CleaningProfile>> {
  return apiRequest<Page<CleaningProfile>>(
    `/cleaning-profiles?page=${page}&pageSize=${pageSize}`,
  );
}

export function createProfile(name: string, options: CleaningOptions): Promise<CleaningProfile> {
  return apiRequest<CleaningProfile>("/cleaning-profiles", {
    method: "POST",
    body: { name, options },
  });
}

export function getProfile(profileId: string): Promise<CleaningProfile> {
  return apiRequest<CleaningProfile>(`/cleaning-profiles/${profileId}`);
}

/** Enregistre un nouveau nom et/ou de nouvelles règles (nouvelle version si les règles changent). */
export function updateProfile(
  profileId: string,
  name: string,
  options: CleaningOptions,
): Promise<CleaningProfile> {
  return apiRequest<CleaningProfile>(`/cleaning-profiles/${profileId}`, {
    method: "PATCH",
    body: { name, options },
  });
}

export function listProfileVersions(
  profileId: string,
  page: number,
  pageSize: number,
): Promise<Page<ProfileVersion>> {
  return apiRequest<Page<ProfileVersion>>(
    `/cleaning-profiles/${profileId}/versions?page=${page}&pageSize=${pageSize}`,
  );
}

export function deleteProfile(profileId: string): Promise<undefined> {
  return apiRequest<undefined>(`/cleaning-profiles/${profileId}`, { method: "DELETE" });
}

export function getWorkspace(): Promise<Workspace> {
  return apiRequest<Workspace>("/workspace");
}

export function updateRetention(retentionHours: number): Promise<Workspace> {
  return apiRequest<Workspace>("/workspace", {
    method: "PATCH",
    body: { retentionHours },
  });
}

export function listMembers(page: number, pageSize: number): Promise<Page<Member>> {
  return apiRequest<Page<Member>>(`/workspace/members?page=${page}&pageSize=${pageSize}`);
}

export function addMember(email: string, role: Role): Promise<Member> {
  return apiRequest<Member>("/workspace/members", { method: "POST", body: { email, role } });
}

export function removeMember(userId: string): Promise<undefined> {
  return apiRequest<undefined>(`/workspace/members/${userId}`, { method: "DELETE" });
}
