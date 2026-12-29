import { useEffect, useState } from "react";

import { errorMessage } from "../../api/client";
import { getJob } from "../../api/endpoints";
import type { CsvJob } from "../../api/types";
import { ACTIVE_STATUSES } from "../../lib/format";

export const POLL_INTERVAL_MS = 1500;

interface JobState {
  job: CsvJob | null;
  error: string | null;
}

/**
 * Charge un job et le relit tant qu'il est en file ou en cours de traitement.
 * Le suivi s'arrête dès un état terminal, et au démontage de la page.
 */
export function useJob(jobId: string): JobState {
  const [state, setState] = useState<JobState>({ job: null, error: null });

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const load = () => {
      getJob(jobId)
        .then((job) => {
          if (!active) {
            return;
          }
          setState({ job, error: null });
          if (ACTIVE_STATUSES.has(job.status)) {
            timer = setTimeout(load, POLL_INTERVAL_MS);
          }
        })
        .catch((error: unknown) => {
          if (active) {
            setState((previous) => ({ job: previous.job, error: errorMessage(error) }));
          }
        });
    };

    load();
    return () => {
      active = false;
      if (timer !== undefined) {
        clearTimeout(timer);
      }
    };
  }, [jobId]);

  return state;
}
