import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { errorMessage } from "../../api/client";
import { listJobs } from "../../api/endpoints";
import type { Page, CsvJob } from "../../api/types";
import {
  Alert,
  EmptyState,
  Pagination,
  PageHeader,
  Spinner,
  StatusBadge,
} from "../../components/ui";
import { formatDateTime, formatNumber } from "../../lib/format";

export const HISTORY_PAGE_SIZE = 20;

export function JobHistoryPage() {
  const location = useLocation();
  const notice = (location.state as { notice?: string } | null)?.notice ?? null;
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<Page<CsvJob> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    listJobs(page, HISTORY_PAGE_SIZE)
      .then((loaded) => {
        if (active) {
          setResult(loaded);
          setError(null);
        }
      })
      .catch((caught: unknown) => {
        if (active) {
          setError(errorMessage(caught));
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [page]);

  return (
    <div>
      <PageHeader
        kicker="Fichiers"
        title="Historique des fichiers"
        description="Vos imports, leur état et leur rapport. Les fichiers sont purgés automatiquement à expiration."
      />
      <div className="space-y-6">
        {notice ? <Alert tone="success">{notice}</Alert> : null}
        {error ? <Alert tone="error">{error}</Alert> : null}
        {loading && !result ? <Spinner label="Chargement de l'historique" /> : null}
      </div>

      {result && result.total === 0 ? (
        <EmptyState title="Aucun fichier pour le moment">
          <p>Importez un CSV pour commencer le nettoyage.</p>
          <div className="mt-6">
            <Link
              to="/import"
              className="font-medium text-ink underline decoration-accent decoration-2 underline-offset-4"
            >
              Importer un fichier
            </Link>
          </div>
        </EmptyState>
      ) : null}

      {result && result.total > 0 ? (
        <div className="space-y-6">
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <caption className="sr-only">Liste paginée de vos fichiers importés</caption>
              <thead>
                <tr className="border-b border-ink">
                  <th scope="col" className="py-3 pr-6 text-left font-mono text-xs font-normal uppercase tracking-wider text-muted">
                    Fichier
                  </th>
                  <th scope="col" className="py-3 pr-6 text-left font-mono text-xs font-normal uppercase tracking-wider text-muted">
                    Statut
                  </th>
                  <th scope="col" className="py-3 pr-6 text-left font-mono text-xs font-normal uppercase tracking-wider text-muted">
                    Importé le
                  </th>
                  <th scope="col" className="py-3 pr-6 text-right font-mono text-xs font-normal uppercase tracking-wider text-muted">
                    Lignes
                  </th>
                  <th scope="col" className="py-3">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {result.items.map((job) => (
                  <tr key={job.id} className="border-b border-line">
                    <td className="py-4 pr-6 font-mono text-ink">{job.originalFilename}</td>
                    <td className="py-4 pr-6">
                      <StatusBadge status={job.status} />
                    </td>
                    <td className="whitespace-nowrap py-4 pr-6 text-muted">
                      {formatDateTime(job.createdAt)}
                    </td>
                    <td className="whitespace-nowrap py-4 pr-6 text-right font-mono tabular-nums text-ink">
                      {job.report
                        ? `${formatNumber(job.report.rowsIn)} → ${formatNumber(job.report.rowsOut)}`
                        : "—"}
                    </td>
                    <td className="py-4 text-right">
                      <Link
                        to={job.status === "UPLOADED" ? `/jobs/${job.id}/configurer` : `/jobs/${job.id}`}
                        className="font-medium text-ink underline decoration-accent decoration-2 underline-offset-4"
                      >
                        Ouvrir<span className="sr-only"> {job.originalFilename}</span>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            page={result.page}
            pageSize={result.pageSize}
            total={result.total}
            disabled={loading}
            onPageChange={setPage}
          />
        </div>
      ) : null}
    </div>
  );
}
