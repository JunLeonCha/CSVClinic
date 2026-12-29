import { useState } from "react";
import type { DragEvent } from "react";
import { useNavigate } from "react-router-dom";

import { ApiError, errorMessage } from "../../api/client";
import { uploadCsv } from "../../api/endpoints";
import type { FieldError } from "../../api/types";
import { Alert, Button, EmptyState, PageHeader, fieldMessage } from "../../components/ui";
import { validateCsvFile } from "../../lib/csvFile";
import { formatBytes, formatNumber } from "../../lib/format";
import type { FormSubmitEvent } from "../../lib/events";
import { useSession } from "../../session/SessionContext";
import { useLimits } from "../rules/useLimits";

export function ImportPage() {
  const { state } = useSession();
  const limits = useLimits();
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);

  const hasWorkspace = state.status === "authenticated" && state.session.workspace !== null;

  function choose(candidate: File | undefined) {
    if (!candidate) {
      return;
    }
    const problem = validateCsvFile(candidate, limits.maxUploadBytes);
    setFile(problem ? null : candidate);
    setFileError(problem);
    setApiError(null);
  }

  function onDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragging(false);
    choose(event.dataTransfer.files[0]);
  }

  async function onSubmit(event: FormSubmitEvent) {
    event.preventDefault();
    if (uploading) {
      return;
    }
    if (!file) {
      setFileError("Choisissez un fichier .csv à importer.");
      return;
    }
    setUploading(true);
    setApiError(null);
    try {
      const job = await uploadCsv(file);
      void navigate(`/jobs/${job.id}/configurer`);
    } catch (error) {
      const fields: FieldError[] = error instanceof ApiError ? error.fields : [];
      setApiError(errorMessage(error));
      setFileError(fieldMessage(fields, "file") ?? null);
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader
        kicker="Étape 1 sur 3"
        title="Importer un fichier"
        description="Chargez un CSV à nettoyer. Vous choisirez ensuite les règles à appliquer."
      />
      {!hasWorkspace ? (
        <EmptyState title="Aucun espace de travail">
          Votre compte n'est rattaché à aucun espace. Demandez à l'administrateur de votre compte de
          vous ajouter.
        </EmptyState>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-8" aria-describedby="import-rules">
          <p id="import-rules" className="text-sm leading-relaxed text-muted">
            CSV encodé en UTF-8 (avec ou sans BOM), délimiteur virgule ou point-virgule,{" "}
            {formatBytes(limits.maxUploadBytes)} et {formatNumber(limits.maxDataRows)} lignes
            maximum.
          </p>
          {apiError ? <Alert tone="error">{apiError}</Alert> : null}
          <div className="space-y-4">
            <label
              htmlFor="csv-file"
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              className={`flex min-h-72 cursor-pointer flex-col items-center justify-center gap-6 border border-dashed px-8 py-14 text-center transition-colors ${
                dragging ? "border-accent bg-accent-soft" : "border-line bg-sheet hover:border-ink"
              }`}
            >
              <input
                id="csv-file"
                name="file"
                type="file"
                accept=".csv,text/csv"
                className="sr-only"
                aria-describedby="csv-file-hint"
                aria-invalid={fileError ? true : undefined}
                onChange={(event) => choose(event.target.files?.[0])}
              />
              <span className="font-display text-3xl leading-snug text-ink">
                Glissez votre fichier ici ou{" "}
                <span className="underline decoration-accent decoration-2 underline-offset-8">
                  choisissez-le
                </span>
              </span>
              <span id="csv-file-hint" className="font-mono text-xs uppercase tracking-wider text-muted">
                Fichier .csv de {formatBytes(limits.maxUploadBytes)} maximum
              </span>
            </label>
            {file && !fileError ? (
              <p className="font-mono text-sm text-ink">
                Fichier sélectionné : <strong className="font-semibold">{file.name}</strong> (
                {formatBytes(file.size)})
              </p>
            ) : null}
            {fileError ? (
              <p role="alert" className="text-sm font-medium text-danger">
                {fileError}
              </p>
            ) : null}
          </div>
          <Button type="submit" disabled={!file || uploading} aria-busy={uploading || undefined}>
            {uploading ? "Import en cours…" : "Importer le fichier"}
          </Button>
        </form>
      )}
    </div>
  );
}
