import type { JobStatus, Role } from "../api/types";

export const STATUS_LABELS: Record<JobStatus, string> = {
  UPLOADED: "Importé",
  QUEUED: "En file d'attente",
  PROCESSING: "En cours de traitement",
  COMPLETED: "Terminé",
  FAILED: "Échec",
};

export const ROLE_LABELS: Record<Role, string> = {
  ADMIN: "Administrateur du compte",
  ANALYST: "Analyste",
};

export const ACTIVE_STATUSES: ReadonlySet<JobStatus> = new Set(["QUEUED", "PROCESSING"]);

export function formatBytes(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} o`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} Ko`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} Mo`;
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat("fr-FR").format(value);
}

export function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "short",
    timeStyle: "short",
  }).format(new Date(iso));
}
