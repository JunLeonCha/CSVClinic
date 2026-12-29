import { useEffect, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";

import { ApiError, errorMessage } from "../../api/client";
import { createProfile, getJob, getPreview, listProfiles, runJob } from "../../api/endpoints";
import type { CleaningProfile, CsvJob, FieldError, Preview } from "../../api/types";
import { Alert, Button, FieldErrorList, PageHeader, Spinner, TextInput } from "../../components/ui";
import type { FormSubmitEvent } from "../../lib/events";
import { formatBytes, formatNumber } from "../../lib/format";
import { RulesFields } from "../rules/RulesFields";
import { DEFAULT_RULES, fromOptions, sameOptions, toOptions } from "../rules/rules";
import type { RulesFormValues } from "../rules/rules";

interface LoadedData {
  job: CsvJob;
  /** L'aperçu peut être refusé (fichier mal formé) : le lancement reste possible, le traitement dira pourquoi. */
  preview: Preview | null;
  previewError: string | null;
}

interface Notice {
  tone: "success" | "error";
  text: string;
}

export function ConfigurePage() {
  const params = useParams();
  const jobId = params.jobId ?? "";
  const navigate = useNavigate();
  const [data, setData] = useState<LoadedData | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [profiles, setProfiles] = useState<CleaningProfile[]>([]);
  const [applied, setApplied] = useState<CleaningProfile | null>(null);
  const [values, setValues] = useState<RulesFormValues>(DEFAULT_RULES);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitFields, setSubmitFields] = useState<FieldError[]>([]);
  const [profileName, setProfileName] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileNotice, setProfileNotice] = useState<Notice | null>(null);

  useEffect(() => {
    let active = true;
    const previewOutcome = getPreview(jobId).then(
      (preview) => ({ preview, previewError: null }),
      (error: unknown) => ({ preview: null, previewError: errorMessage(error) }),
    );
    Promise.all([getJob(jobId), previewOutcome])
      .then(([job, outcome]) => {
        if (active) {
          setData({ job, ...outcome });
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setLoadError(errorMessage(error));
        }
      });
    return () => {
      active = false;
    };
  }, [jobId]);

  useEffect(() => {
    let active = true;
    listProfiles(1, 100)
      .then((page) => {
        if (active) {
          setProfiles(page.items);
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  if (loadError) {
    return <Alert tone="error">{loadError}</Alert>;
  }
  if (!data) {
    return <Spinner label="Chargement de l'aperçu" />;
  }
  if (data.job.status !== "UPLOADED") {
    // Les règles sont figées dès le lancement (CV-06) : on montre directement le suivi.
    return <Navigate to={`/jobs/${jobId}`} replace />;
  }

  const { job, preview, previewError } = data;
  const options = toOptions(values);
  // Le fichier n'est rattaché au profil que si les règles sont exactement celles de sa version.
  const matched = applied !== null && sameOptions(applied.options, options) ? applied : null;

  function chooseProfile(profileId: string) {
    const profile = profiles.find((candidate) => candidate.id === profileId) ?? null;
    setApplied(profile);
    if (profile) {
      setValues(fromOptions(profile.options));
    }
  }

  async function onSubmit(event: FormSubmitEvent) {
    event.preventDefault();
    if (submitting) {
      return;
    }
    setSubmitting(true);
    setSubmitError(null);
    setSubmitFields([]);
    try {
      await runJob(
        jobId,
        options,
        matched ? { profileId: matched.id, profileVersion: matched.version } : null,
      );
      void navigate(`/jobs/${jobId}`);
    } catch (error) {
      setSubmitError(errorMessage(error));
      setSubmitFields(error instanceof ApiError ? error.fields : []);
      setSubmitting(false);
    }
  }

  async function saveAsProfile() {
    const name = profileName.trim();
    if (name === "") {
      setProfileNotice({ tone: "error", text: "Donnez un nom au profil avant de l'enregistrer." });
      return;
    }
    setSavingProfile(true);
    setProfileNotice(null);
    try {
      const created = await createProfile(name, options);
      setProfiles((current) => [...current, created].sort((a, b) => a.name.localeCompare(b.name)));
      setApplied(created);
      setProfileName("");
      setProfileNotice({
        tone: "success",
        text: `Profil « ${created.name} » enregistré (version ${created.version}).`,
      });
    } catch (error) {
      setProfileNotice({ tone: "error", text: errorMessage(error) });
    } finally {
      setSavingProfile(false);
    }
  }

  const rowsLabel =
    job.profile.rowCount === null
      ? "nombre de lignes inconnu"
      : `${formatNumber(job.profile.rowCount)} lignes de données`;
  const details = [
    job.originalFilename,
    formatBytes(job.sizeBytes),
    preview ? `délimiteur « ${preview.delimiter} »` : null,
    rowsLabel,
  ];

  return (
    <div>
      <PageHeader
        kicker="Étape 2 sur 3"
        title="Configurer le nettoyage"
        description={details.filter((item) => item !== null).join(" · ")}
      />

      <section aria-labelledby="preview-title" className="space-y-6">
        <h2 id="preview-title" className="font-display text-3xl text-ink">
          Aperçu des premières lignes
        </h2>
        {preview ? (
          <div className="overflow-x-auto border-y border-line">
            <table className="min-w-full text-sm">
              <caption className="sr-only">
                {preview.rows.length} premières lignes de données, sur {preview.previewLimit} au maximum
              </caption>
              <thead>
                <tr className="border-b border-ink">
                  {preview.columns.map((column, index) => (
                    <th
                      key={`${column}-${index}`}
                      scope="col"
                      className="px-4 py-3 text-left font-mono text-xs font-normal uppercase tracking-wider text-muted"
                    >
                      {column}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.rows.map((row, rowIndex) => (
                  <tr key={rowIndex} className="border-b border-line last:border-b-0">
                    {row.map((cell, cellIndex) => (
                      <td key={cellIndex} className="whitespace-nowrap px-4 py-3 font-mono text-ink">
                        {cell === "" ? <span className="font-sans italic text-muted">vide</span> : cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Alert tone="error">
            <p>L'aperçu n'est pas disponible. {previewError}</p>
            <p className="mt-2">
              Vous pouvez tout de même lancer le nettoyage : le traitement signalera le problème.
            </p>
          </Alert>
        )}
      </section>

      <section aria-labelledby="profile-title" className="mt-20 space-y-6 border-t border-line pt-14">
        <div className="space-y-3">
          <h2 id="profile-title" className="font-display text-3xl text-ink">
            Profil de règles
          </h2>
          <p className="text-sm leading-relaxed text-muted">
            Réutilisez des règles enregistrées dans votre espace, ou enregistrez celles-ci pour plus tard.
          </p>
        </div>
        <div className="max-w-md space-y-2">
          <label htmlFor="profile-choice" className="block text-sm font-medium text-ink">
            Profil appliqué
          </label>
          <select
            id="profile-choice"
            value={applied?.id ?? ""}
            onChange={(event) => chooseProfile(event.target.value)}
            className="block w-full rounded-xs border border-line bg-sheet px-3.5 py-2.5 text-ink focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent sm:text-sm"
          >
            <option value="">Aucun profil</option>
            {profiles.map((profile) => (
              <option key={profile.id} value={profile.id}>
                {profile.name} (version {profile.version})
              </option>
            ))}
          </select>
        </div>
        {applied && !matched ? (
          <Alert tone="info">
            Les règles ont été modifiées : le fichier ne sera pas rattaché au profil « {applied.name} ».
          </Alert>
        ) : null}
      </section>

      <form onSubmit={onSubmit} noValidate className="mt-20 space-y-12 border-t border-line pt-14">
        {submitError ? <Alert tone="error">{submitError}</Alert> : null}
        <FieldErrorList fields={submitFields} />
        <RulesFields
          values={values}
          onChange={setValues}
          detectedHeader={preview?.hasHeader}
          disabled={submitting}
        />
        <div className="flex flex-wrap items-center gap-8">
          <Button type="submit" disabled={submitting} aria-busy={submitting || undefined}>
            {submitting ? "Lancement en cours…" : "Lancer le nettoyage"}
          </Button>
          <p className="text-sm text-muted">Les règles sont figées au lancement.</p>
        </div>
      </form>

      <section aria-labelledby="save-profile-title" className="mt-20 space-y-6 border-t border-line pt-14">
        <h2 id="save-profile-title" className="font-display text-3xl text-ink">
          Enregistrer ces règles comme profil
        </h2>
        {profileNotice ? (
          <Alert tone={profileNotice.tone === "error" ? "error" : "success"}>{profileNotice.text}</Alert>
        ) : null}
        <div className="flex flex-wrap items-end gap-6">
          <div className="w-72">
            <TextInput
              label="Nom du profil"
              name="profileName"
              value={profileName}
              maxLength={200}
              onChange={(event) => setProfileName(event.target.value)}
            />
          </div>
          <Button
            variant="secondary"
            onClick={() => void saveAsProfile()}
            disabled={savingProfile}
            aria-busy={savingProfile || undefined}
          >
            {savingProfile ? "Enregistrement…" : "Enregistrer le profil"}
          </Button>
        </div>
      </section>
    </div>
  );
}
