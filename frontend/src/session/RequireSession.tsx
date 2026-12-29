import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { Spinner } from "../components/ui";
import { useSession } from "./SessionContext";

/** Route protégée : sans session, l'utilisateur est renvoyé vers la connexion puis ramené ici. */
export function RequireSession({ children }: { children: ReactNode }) {
  const { state } = useSession();
  const location = useLocation();

  if (state.status === "loading") {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner label="Vérification de votre session" />
      </div>
    );
  }
  if (state.status === "anonymous") {
    return <Navigate to="/connexion" replace state={{ from: location.pathname }} />;
  }
  return children;
}
