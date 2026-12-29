// Types du contrat HTTP (JSON camelCase), en miroir des schémas du backend.

export type Role = "ADMIN" | "ANALYST";

export type JobStatus = "UPLOADED" | "QUEUED" | "PROCESSING" | "COMPLETED" | "FAILED";

export interface User {
  id: string;
  email: string;
}

export interface Workspace {
  id: string;
  name: string;
  retentionHours: number;
}

export interface Session {
  user: User;
  workspace: Workspace | null;
  role: Role | null;
  csrfToken: string;
}

export interface Member {
  userId: string;
  email: string;
  role: Role;
  joinedAt: string;
}

export interface Profile {
  delimiter: string;
  hasHeader: boolean;
  columnCount: number;
  rowCount: number | null;
}

export interface CleaningOptions {
  trimValues: boolean;
  normalizeEmptyValues: boolean;
  removeExactDuplicates: boolean;
  hasHeader: boolean | null;
}

/** Règles envoyées au lancement d'un job. */
export type RunOptions = CleaningOptions;

/** Profil de nettoyage : règles réutilisables, versionnées. */
export interface CleaningProfile {
  id: string;
  name: string;
  version: number;
  options: CleaningOptions;
  createdAt: string;
  updatedAt: string;
  changedAt: string;
}

export interface ProfileVersion {
  version: number;
  options: CleaningOptions;
  changedByEmail: string;
  changedAt: string;
}

/** Trace des règles d'un job : profil et version utilisés au lancement. */
export interface RulesSource {
  profileId: string | null;
  profileName: string;
  profileVersion: number;
}

export interface Report {
  rowsIn: number;
  rowsOut: number;
  duplicatesRemoved: number;
  cellsModified: number;
  formulaEscapedCells: number;
  errorCount: number;
}

export interface Failure {
  code: string;
  message: string;
}

export interface CsvJob {
  id: string;
  status: JobStatus;
  originalFilename: string;
  sizeBytes: number;
  profile: Profile;
  options: CleaningOptions | null;
  rulesSource: RulesSource | null;
  report: Report | null;
  failure: Failure | null;
  attempts: number;
  processedRows: number;
  downloadable: boolean;
  createdAt: string;
  updatedAt: string;
  expiresAt: string;
}

export interface Preview {
  columns: string[];
  rows: string[][];
  delimiter: string;
  hasHeader: boolean;
  previewLimit: number;
  totalRows: number | null;
}

/** Limites d'import publiées par le serveur : le navigateur valide avec les mêmes seuils. */
export interface Limits {
  maxUploadBytes: number;
  maxDataRows: number;
}

export interface Page<T> {
  items: T[];
  page: number;
  pageSize: number;
  total: number;
}

export interface FieldError {
  field: string;
  message: string;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    requestId?: string;
    fields?: FieldError[];
  };
}
