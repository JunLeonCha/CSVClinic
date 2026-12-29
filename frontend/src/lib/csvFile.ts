/** Limite CV-01 par défaut (10 Mo). Le serveur publie la valeur réelle et fait foi. */
export const DEFAULT_MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

/** Retourne le message d'erreur à afficher sous le champ, ou null si le fichier est acceptable. */
export function validateCsvFile(
  file: File,
  maxUploadBytes: number = DEFAULT_MAX_UPLOAD_BYTES,
): string | null {
  if (!file.name.toLowerCase().endsWith(".csv")) {
    return "Seuls les fichiers .csv sont acceptés.";
  }
  if (file.size === 0) {
    return "Le fichier est vide.";
  }
  if (file.size > maxUploadBytes) {
    return `Le fichier dépasse la limite de ${Math.round(maxUploadBytes / (1024 * 1024))} Mo.`;
  }
  return null;
}
