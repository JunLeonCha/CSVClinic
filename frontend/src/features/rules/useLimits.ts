import { useEffect, useState } from "react";

import { getLimits } from "../../api/endpoints";
import type { Limits } from "../../api/types";

/** Seuils MVP (CV-01), utilisés tant que le serveur n'a pas répondu. */
export const FALLBACK_LIMITS: Limits = {
  maxUploadBytes: 10 * 1024 * 1024,
  maxDataRows: 100_000,
};

/** Limites d'import publiées par le serveur, avec repli sur les seuils MVP. */
export function useLimits(): Limits {
  const [limits, setLimits] = useState<Limits>(FALLBACK_LIMITS);

  useEffect(() => {
    let active = true;
    getLimits()
      .then((loaded) => {
        if (active) {
          setLimits(loaded);
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  return limits;
}
