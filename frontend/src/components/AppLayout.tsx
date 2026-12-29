import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { errorMessage } from "../api/client";
import { useSession } from "../session/SessionContext";
import { Alert, Wordmark } from "./ui";

const NAV_ITEMS = [
  { to: "/import", label: "Importer" },
  { to: "/jobs", label: "Historique" },
  { to: "/profils", label: "Profils" },
  { to: "/espace", label: "Espace" },
];

export function AppLayout() {
  const { state, signOut } = useSession();
  const navigate = useNavigate();
  const location = useLocation();
  const mainRef = useRef<HTMLElement>(null);
  const [signOutError, setSignOutError] = useState<string | null>(null);
  const [signingOut, setSigningOut] = useState(false);

  // Au changement de page, le focus part au titre de la nouvelle vue (navigation clavier).
  useEffect(() => {
    if (location.key !== "default") {
      mainRef.current?.querySelector("h1")?.focus();
    }
  }, [location.pathname, location.key]);

  const email = state.status === "authenticated" ? state.session.user.email : "";

  async function handleSignOut() {
    setSigningOut(true);
    setSignOutError(null);
    try {
      await signOut();
      void navigate("/connexion", { replace: true });
    } catch (error) {
      setSignOutError(errorMessage(error));
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <div className="min-h-screen">
      <a
        href="#contenu"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-xs focus:bg-sheet focus:px-4 focus:py-2 focus:shadow-sm"
      >
        Aller au contenu
      </a>
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-10 gap-y-5 px-6 py-6">
          <Link to="/import">
            <Wordmark />
          </Link>
          <nav aria-label="Navigation principale">
            <ul className="flex flex-wrap items-center gap-x-8 gap-y-2">
              {NAV_ITEMS.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    className={({ isActive }) =>
                      `text-sm transition-colors ${
                        isActive
                          ? "font-medium text-ink underline decoration-accent decoration-2 underline-offset-[10px]"
                          : "text-muted hover:text-ink"
                      }`
                    }
                  >
                    {item.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
          <div className="flex items-center gap-6 text-sm">
            <span className="hidden font-mono text-xs text-muted md:inline">{email}</span>
            <button
              type="button"
              onClick={handleSignOut}
              disabled={signingOut}
              className="text-ink underline decoration-line underline-offset-4 transition-colors hover:decoration-ink disabled:opacity-40"
            >
              Se déconnecter
            </button>
          </div>
        </div>
        {signOutError ? (
          <div className="mx-auto max-w-5xl px-6 pb-6">
            <Alert tone="error">{signOutError}</Alert>
          </div>
        ) : null}
      </header>
      <main id="contenu" ref={mainRef} tabIndex={-1} className="mx-auto max-w-5xl px-6 py-16 focus:outline-none">
        <Outlet />
      </main>
    </div>
  );
}
