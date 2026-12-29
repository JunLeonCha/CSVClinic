import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { ApiError, setCsrfToken } from "../api/client";
import { fetchSession, logout as requestLogout } from "../api/endpoints";
import type { Session } from "../api/types";

export type SessionState =
  | { status: "loading" }
  | { status: "anonymous" }
  | { status: "authenticated"; session: Session };

interface SessionContextValue {
  state: SessionState;
  signIn: (session: Session) => void;
  signOut: () => Promise<void>;
}

const SessionContext = createContext<SessionContextValue | null>(null);

interface SessionProviderProps {
  children: ReactNode;
  /** Permet de fixer l'état initial (tests) : aucune requête de session n'est alors envoyée. */
  initialState?: SessionState;
}

export function SessionProvider({ children, initialState }: SessionProviderProps) {
  const [state, setState] = useState<SessionState>(initialState ?? { status: "loading" });

  // Le client HTTP signe ses requêtes non sûres avec le jeton de la session courante, quelle
  // que soit la façon dont la session a été obtenue (lecture, connexion, inscription, fixture).
  useEffect(() => {
    setCsrfToken(state.status === "authenticated" ? state.session.csrfToken : null);
  }, [state]);

  useEffect(() => {
    if (initialState) {
      return;
    }
    let active = true;
    fetchSession()
      .then((session) => {
        if (active) {
          setState({ status: "authenticated", session });
        }
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }
        // Une session absente ou expirée est un état normal ; une panne réseau aussi (on reconnecte).
        if (!(error instanceof ApiError) || error.status !== 401) {
          console.warn("Session indisponible", error);
        }
        setState({ status: "anonymous" });
      });
    return () => {
      active = false;
    };
    // Une seule lecture de session au montage.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const signIn = useCallback((session: Session) => {
    setState({ status: "authenticated", session });
  }, []);

  const signOut = useCallback(async () => {
    try {
      await requestLogout();
    } finally {
      setState({ status: "anonymous" });
    }
  }, []);

  const value = useMemo(() => ({ state, signIn, signOut }), [state, signIn, signOut]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) {
    throw new Error("useSession doit être utilisé dans un SessionProvider");
  }
  return value;
}
