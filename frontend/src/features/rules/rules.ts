import type { CleaningOptions } from "../../api/types";

/** Choix de la première ligne : détection automatique, en-tête, ou données. */
export type HeaderChoice = "auto" | "yes" | "no";

export interface RulesFormValues {
  trimValues: boolean;
  normalizeEmptyValues: boolean;
  removeExactDuplicates: boolean;
  headerChoice: HeaderChoice;
}

export const DEFAULT_RULES: RulesFormValues = {
  trimValues: true,
  normalizeEmptyValues: true,
  removeExactDuplicates: true,
  headerChoice: "auto",
};

export function toOptions(values: RulesFormValues): CleaningOptions {
  const hasHeader =
    values.headerChoice === "auto" ? null : values.headerChoice === "yes";
  return {
    trimValues: values.trimValues,
    normalizeEmptyValues: values.normalizeEmptyValues,
    removeExactDuplicates: values.removeExactDuplicates,
    hasHeader,
  };
}

export function fromOptions(options: CleaningOptions): RulesFormValues {
  let headerChoice: HeaderChoice = "auto";
  if (options.hasHeader !== null) {
    headerChoice = options.hasHeader ? "yes" : "no";
  }
  return {
    trimValues: options.trimValues,
    normalizeEmptyValues: options.normalizeEmptyValues,
    removeExactDuplicates: options.removeExactDuplicates,
    headerChoice,
  };
}

export function sameOptions(left: CleaningOptions, right: CleaningOptions): boolean {
  return (
    left.trimValues === right.trimValues &&
    left.normalizeEmptyValues === right.normalizeEmptyValues &&
    left.removeExactDuplicates === right.removeExactDuplicates &&
    left.hasHeader === right.hasHeader
  );
}

const HEADER_LABELS: Record<string, string> = {
  auto: "en-tête détecté automatiquement",
  yes: "première ligne = en-tête",
  no: "première ligne = données",
};

/** Libellé lisible des règles, pour l'historique et le rapport. */
export function describeRules(options: CleaningOptions): string[] {
  const headerKey = options.hasHeader === null ? "auto" : options.hasHeader ? "yes" : "no";
  return [
    options.trimValues ? "espaces supprimés" : "espaces conservés",
    options.normalizeEmptyValues ? "valeurs vides harmonisées" : "valeurs vides conservées",
    options.removeExactDuplicates ? "doublons supprimés" : "doublons conservés",
    HEADER_LABELS[headerKey] ?? "",
  ];
}

/** Règles qui diffèrent entre deux versions, décrites en français. */
export function changedRules(before: CleaningOptions, after: CleaningOptions): string[] {
  const changes: string[] = [];
  if (before.trimValues !== after.trimValues) {
    changes.push(after.trimValues ? "espaces supprimés" : "espaces conservés");
  }
  if (before.normalizeEmptyValues !== after.normalizeEmptyValues) {
    changes.push(after.normalizeEmptyValues ? "valeurs vides harmonisées" : "valeurs vides conservées");
  }
  if (before.removeExactDuplicates !== after.removeExactDuplicates) {
    changes.push(after.removeExactDuplicates ? "doublons supprimés" : "doublons conservés");
  }
  if (before.hasHeader !== after.hasHeader) {
    const key = after.hasHeader === null ? "auto" : after.hasHeader ? "yes" : "no";
    changes.push(HEADER_LABELS[key] ?? "");
  }
  return changes;
}
