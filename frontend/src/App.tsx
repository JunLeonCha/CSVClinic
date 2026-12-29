import { BrowserRouter, Link, Route, Routes } from "react-router-dom";

import { AppLayout } from "./components/AppLayout";
import { LoginPage, RegisterPage } from "./features/auth/AuthPages";
import { ImportPage } from "./features/import/ImportPage";
import { ConfigurePage } from "./features/jobs/ConfigurePage";
import { JobHistoryPage } from "./features/jobs/JobHistoryPage";
import { JobReportPage } from "./features/jobs/JobReportPage";
import { ProfileDetailPage } from "./features/profiles/ProfileDetailPage";
import { ProfilesPage } from "./features/profiles/ProfilesPage";
import { WorkspacePage } from "./features/workspace/WorkspacePage";
import { RequireSession } from "./session/RequireSession";
import { SessionProvider } from "./session/SessionContext";
import type { SessionState } from "./session/SessionContext";

interface AppProps {
  initialSession?: SessionState;
}

export function App({ initialSession }: AppProps) {
  return (
    <BrowserRouter>
      <SessionProvider initialState={initialSession}>
        <AppRoutes />
      </SessionProvider>
    </BrowserRouter>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/connexion" element={<LoginPage />} />
      <Route path="/inscription" element={<RegisterPage />} />
      <Route
        element={
          <RequireSession>
            <AppLayout />
          </RequireSession>
        }
      >
        <Route index element={<ImportPage />} />
        <Route path="/import" element={<ImportPage />} />
        <Route path="/jobs" element={<JobHistoryPage />} />
        <Route path="/jobs/:jobId" element={<JobReportPage />} />
        <Route path="/jobs/:jobId/configurer" element={<ConfigurePage />} />
        <Route path="/profils" element={<ProfilesPage />} />
        <Route path="/profils/:profileId" element={<ProfileDetailPage />} />
        <Route path="/espace" element={<WorkspacePage />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}

function NotFound() {
  return (
    <main className="mx-auto max-w-md px-6 py-32 text-center">
      <p className="font-mono text-xs uppercase tracking-[0.2em] text-accent">Erreur 404</p>
      <h1 className="mt-4 font-display text-4xl text-ink">Page introuvable</h1>
      <p className="mt-4 text-sm text-muted">Cette adresse n'existe pas.</p>
      <Link
        className="mt-10 inline-block text-sm font-medium text-ink underline decoration-accent decoration-2 underline-offset-4"
        to="/import"
      >
        Retour à l'import
      </Link>
    </main>
  );
}
