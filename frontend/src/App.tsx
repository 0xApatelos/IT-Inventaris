import { Link, Navigate, NavLink, Route, Routes } from "react-router-dom";
import AssetDetailPage from "./pages/AssetDetailPage";
import AssetFormPage from "./pages/AssetFormPage";
import AssetListPage from "./pages/AssetListPage";
import ImportPage from "./pages/ImportPage";
import LocationsCustodiansPage from "./pages/LocationsCustodiansPage";
import MaintenanceDetailPage from "./pages/MaintenanceDetailPage";
import MaintenanceQueuePage from "./pages/MaintenanceQueuePage";
import NewMaintenancePage from "./pages/NewMaintenancePage";
import OverviewPage from "./pages/OverviewPage";

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-md px-3 py-1.5 text-sm font-medium ${
    isActive ? "bg-indigo-600 text-white" : "text-zinc-600 hover:bg-zinc-200 hover:text-zinc-900"
  }`;

function NotFoundPage() {
  return (
    <div className="rounded-lg border border-zinc-200 bg-white p-8 text-center shadow-sm">
      <p className="text-lg font-semibold text-zinc-900">Page not found</p>
      <Link to="/assets" className="mt-2 inline-block text-sm font-medium text-indigo-700 hover:underline">
        Back to assets
      </Link>
    </div>
  );
}

export default function App() {
  return (
    <div className="flex min-h-screen flex-col bg-zinc-100">
      <header className="border-b border-zinc-200 bg-white">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-3 px-4 py-3">
          <Link to="/assets" className="text-base font-semibold tracking-tight text-zinc-900">
            IT Asset Tracker
          </Link>
          <span className="rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
            Local demo · synthetic data
          </span>
          <nav aria-label="Main navigation" className="ml-auto flex items-center gap-1">
            <NavLink to="/overview" className={navLinkClass}>
              Overview
            </NavLink>
            <NavLink to="/assets" end className={navLinkClass}>
              Assets
            </NavLink>
            <NavLink to="/maintenance" className={navLinkClass}>
              Maintenance
            </NavLink>
            <NavLink to="/import" className={navLinkClass}>
              Import
            </NavLink>
            <NavLink to="/locations-custodians" className={navLinkClass}>
              Locations &amp; Custodians
            </NavLink>
          </nav>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        <Routes>
          <Route path="/" element={<Navigate to="/overview" replace />} />
          <Route path="/overview" element={<OverviewPage />} />
          <Route path="/assets" element={<AssetListPage />} />
          <Route path="/assets/new" element={<AssetFormPage />} />
          <Route path="/assets/:id" element={<AssetDetailPage />} />
          <Route path="/assets/:id/edit" element={<AssetFormPage />} />
          <Route path="/assets/:id/maintenance/new" element={<NewMaintenancePage />} />
          <Route path="/maintenance" element={<MaintenanceQueuePage />} />
          <Route path="/maintenance/:id" element={<MaintenanceDetailPage />} />
          <Route path="/import" element={<ImportPage />} />
          <Route path="/locations-custodians" element={<LocationsCustodiansPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </main>
      <footer className="mx-auto w-full max-w-6xl px-4 pb-6 text-xs text-zinc-500">
        Single-operator MVP without authentication — the backend binds to loopback only. Do not
        expose this application to the public internet.
      </footer>
    </div>
  );
}
