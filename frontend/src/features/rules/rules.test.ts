import { describe, expect, it } from "vitest";

import type { CleaningOptions } from "../../api/types";
import {
  DEFAULT_RULES,
  changedRules,
  describeRules,
  fromOptions,
  sameOptions,
  toOptions,
} from "./rules";

const AUTO: CleaningOptions = {
  trimValues: true,
  normalizeEmptyValues: true,
  removeExactDuplicates: true,
  hasHeader: null,
};

describe("règles de nettoyage", () => {
  it("convertit le choix de première ligne sans perte, dans les deux sens", () => {
    expect(toOptions(fromOptions(AUTO))).toEqual(AUTO);
    expect(fromOptions({ ...AUTO, hasHeader: true }).headerChoice).toBe("yes");
    expect(fromOptions({ ...AUTO, hasHeader: false }).headerChoice).toBe("no");
    expect(toOptions({ ...DEFAULT_RULES, headerChoice: "no" }).hasHeader).toBe(false);
  });

  it("considère deux jeux de règles identiques seulement si toutes les règles coïncident", () => {
    expect(sameOptions(AUTO, { ...AUTO })).toBe(true);
    expect(sameOptions(AUTO, { ...AUTO, hasHeader: false })).toBe(false);
    expect(sameOptions(AUTO, { ...AUTO, trimValues: false })).toBe(false);
  });

  it("décrit les règles en français, dans l'ordre du formulaire", () => {
    expect(describeRules(AUTO)).toEqual([
      "espaces supprimés",
      "valeurs vides harmonisées",
      "doublons supprimés",
      "en-tête détecté automatiquement",
    ]);
    expect(describeRules({ ...AUTO, trimValues: false, hasHeader: false })).toEqual([
      "espaces conservés",
      "valeurs vides harmonisées",
      "doublons supprimés",
      "première ligne = données",
    ]);
  });

  it("ne retient que les règles qui ont changé entre deux versions", () => {
    expect(changedRules(AUTO, { ...AUTO })).toEqual([]);
    expect(changedRules(AUTO, { ...AUTO, removeExactDuplicates: false, hasHeader: true })).toEqual([
      "doublons conservés",
      "première ligne = en-tête",
    ]);
  });
});
