import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { downloadUrl, errorMessage } from "../../api/client";
import { deleteJob } from "../../api/endpoints";
import type { CsvJob } from "../../api/types";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import {
  Alert,
  Button,
  LinkButton,
  PageHeader,
  Spinner,
  StatusBadge,
  buttonClassName,
} from "../../components/ui";
import { ACTIVE_STATUSES, STATUS_LABELS, formatDateTime, formatNumber } from "../../lib/format";
import { describeRules } from "../rules/rules";
import { useJob } from "./useJob";

export function JobReportPage() {
  const params = useParams();
  const jobId = params.jobId ?? "";
  const navigate = useNavigate();
  const { job, error } = useJob(jobId);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  if (!job) {
    return error ? <Alert tone="error">{error}</Alert> : <Spinner label="Chargement du rapport" />;
  }

  async function confirmDelete() {
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteJob(jobId);
      void navigate("/jobs", { state: { notice: "Le fichier et son rapport ont été supprimés." } });
    } catch (caught) {
      setDeleteError(errorMessage(caught));
      setDeleting(false);
    }
  }

  return (
    <div>
      <PageHeader
        kicker="Étape 3 sur 3"
        title={job.originalFilename}
        description={`Importé le ${formatDateTime(job.createdAt)}`}
      />
      <div className="flex flex-wrap items-center gap-x-8 gap-y-3">
        <StatusBadge status={job.status} />
        <span className="text-sm text-muted">Disponible jusqu'au {formatDateTime(job.expiresAt)}</span>
      </div>

      {error ? <Alert tone="error">{error}</Alert> : null}
      <div className="mt-12">
        <StatusPanel job={job} />
      </div>

      {job.options ? (
        <section aria-labelledby="rules-applied-title" className="mt-16 space-y-4 border-t border-line pt-12">
          <h2 id="rules-applied-title" className="font-display text-3xl text-ink">
            Règles appliquées
          </h2>
          <p className="font-mono text-sm leading-loose text-ink">{describeRules(job.options).join(" · ")}</p>
          {job.rulesSource ? (
            <p className="text-sm text-muted">
              Profil : {job.rulesSource.profileName} (version {job.rulesSource.profileVersion})
              {job.rulesSource.profileId ? (
                <>
                  {" "}
                  ·{" "}
                  <Link
                    className="font-medium text-ink underline decoration-accent decoration-2 underline-offset-4"
                    to={`/profils/${job.rulesSource.profileId}`}
                  >
                    Historique des règles
                  </Link>
                </>
              ) : null}
            </p>
          ) : null}
        </section>
      ) : null}

      {job.report ? (
        <section aria-labelledby="report-title" className="mt-16 space-y-8 border-t border-line pt-12">
          <h2 id="report-title" className="font-display text-3xl text-ink">
            Rapport de nettoyage
          </h2>
          <dl className="grid grid-cols-2 border-l border-t border-line md:grid-cols-3">
            <Metric label="Lignes entrantes" value={job.report.rowsIn} />
            <Metric label="Lignes sortantes" value={job.report.rowsOut} />
            <Metric label="Doublons supprimés" value={job.report.duplicatesRemoved} />
            <Metric label="Cellules modifiées" value={job.report.cellsModified} />
            <Metric label="Formules neutralisées" value={job.report.formulaEscapedCells} />
            <Metric label="Erreurs" value={job.report.errorCount} />
          </dl>
        </section>
      ) : null}

      <div className="mt-16 flex flex-wrap items-center gap-x-8 gap-y-6 border-t border-line pt-12">
        {job.downloadable ? (
          <LinkButton href={downloadUrl(job.id)}>Télécharger le fichier nettoyé</LinkButton>
        ) : null}
        {job.status === "UPLOADED" ? (
          <Link to={`/jobs/${job.id}/configurer`} className={buttonClassName("primary")}>
            Configurer le nettoyage
          </Link>
        ) : null}
        <Button
          variant="ghost"
          className="text-danger"
          onClick={() => setConfirmOpen(true)}
          disabled={deleting}
        >
          Supprimer le fichier
        </Button>
      </div>
      {deleteError ? (
        <div className="mt-6">
          <Alert tone="error">{deleteError}</Alert>
        </div>
      ) : null}

      <ConfirmDialog
        open={confirmOpen}
        title="Supprimer ce fichier ?"
        description="Le fichier importé, le fichier nettoyé et le rapport seront supprimés définitivement."
        confirmLabel="Supprimer définitivement"
        busy={deleting}
        onConfirm={confirmDelete}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}

function StatusPanel({ job }: { job: CsvJob }) {
  if (ACTIVE_STATUSES.has(job.status)) {
    const total = job.profile.rowCount;
    const progress =
      total === null
        ? `Lignes traitées : ${formatNumber(job.processedRows)}`
        : `Lignes traitées : ${formatNumber(job.processedRows)} sur ${formatNumber(total)}`;
    return (
      <div className="space-y-5 border-t border-line pt-10" aria-live="polite">
        <Spinner label={`${STATUS_LABELS[job.status]} : le rapport apparaîtra ici automatiquement.`} />
        <p className="font-mono text-sm text-ink">{progress}</p>
        {total ? (
          <progress
            className="h-1.5 w-full accent-accent"
            value={Math.min(job.processedRows, total)}
            max={total}
            aria-label="Avancement du traitement"
          />
        ) : null}
      </div>
    );
  }
  if (job.status === "FAILED") {
    return (
      <Alert tone="error">
        <p className="font-display text-xl">Le traitement a échoué.</p>
        <p className="mt-2">{job.failure?.message ?? "Erreur inconnue."}</p>
        <p className="mt-3 text-muted">Corrigez le fichier, puis importez-le à nouveau.</p>
      </Alert>
    );
  }
  if (job.status === "COMPLETED") {
    return <Alert tone="success">Le nettoyage est terminé. Le fichier est prêt au téléchargement.</Alert>;
  }
  return null;
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="border-b border-r border-line p-6 md:p-8">
      <dt className="font-mono text-xs uppercase tracking-wider text-muted">{label}</dt>
      <dd className="mt-5 font-display text-5xl tabular-nums text-ink">{formatNumber(value)}</dd>
    </div>
  );
}
