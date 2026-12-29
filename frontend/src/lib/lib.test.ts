import { describe, expect, it } from "vitest";

import { DEFAULT_MAX_UPLOAD_BYTES, validateCsvFile } from "./csvFile";
import { formatBytes, formatNumber } from "./format";

function fileOf(name: string, size: number): File {
  const file = new File(["nom\nAlice\n"], name, { type: "text/csv" });
  Object.defineProperty(file, "size", { value: size });
  return file;
}

describe("validateCsvFile", () => {
  it("accepte un CSV de taille raisonnable", () => {
    expect(validateCsvFile(fileOf("clients.CSV", 1024))).toBeNull();
  });

  it("refuse les autres extensions", () => {
    expect(validateCsvFile(fileOf("clients.xlsx", 1024))).toBe(
      "Seuls les fichiers .csv sont acceptés.",
    );
  });

  it("refuse un fichier vide", () => {
    expect(validateCsvFile(fileOf("vide.csv", 0))).toBe("Le fichier est vide.");
  });

  it("refuse un fichier au-delà de la limite publiée, sans attendre le serveur", () => {
    expect(DEFAULT_MAX_UPLOAD_BYTES).toBe(10 * 1024 * 1024);
    expect(validateCsvFile(fileOf("gros.csv", DEFAULT_MAX_UPLOAD_BYTES + 1))).toBe(
      "Le fichier dépasse la limite de 10 Mo.",
    );
    expect(validateCsvFile(fileOf("limite.csv", DEFAULT_MAX_UPLOAD_BYTES))).toBeNull();
  });

  it("applique la limite publiée par le serveur quand elle diffère", () => {
    const limit = 200 * 1024 * 1024;

    expect(validateCsvFile(fileOf("grand.csv", 150 * 1024 * 1024), limit)).toBeNull();
    expect(validateCsvFile(fileOf("trop.csv", limit + 1), limit)).toBe(
      "Le fichier dépasse la limite de 200 Mo.",
    );
  });
});

describe("formatage", () => {
  it("exprime les tailles dans l'unité la plus lisible", () => {
    expect(formatBytes(512)).toBe("512 o");
    expect(formatBytes(2048)).toBe("2.0 Ko");
    expect(formatBytes(10 * 1024 * 1024)).toBe("10.0 Mo");
  });

  it("groupe les milliers à la française", () => {
    expect(formatNumber(1200).replace(/\D/g, "")).toBe("1200");
  });
});
