import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import type { MaintenanceRecord, MaintenanceStatus, MaintenanceType } from "../api/types";
import { MaintenanceStatusBadge, MaintenanceTypeBadge } from "../components/Badge";
import { PageIntro } from "../components/PageIntro";
import { Pagination } from "../components/Pagination";
import { SelectField, TextField } from "../components/form";
import { EmptyState, ErrorState, LoadingBlock } from "../components/states";
import { formatCost } from "../lib/format";
import { useApiData } from "../hooks/useApiData";
import type { Page } from "../api/types";
import type { MaintenanceCounts } from "../api/types";

const STATUS_OPTIONS: { value: MaintenanceStatus; label: string }[] = [
  { value: "open", label: "Open" },
  { value: "in_progress", label: "In progress" },
  { value: "completed", label: "Completed" },
  { value: "cancelled", label: "Cancelled" },
];

const TYPE_OPTIONS: { value: MaintenanceType; label: string }[] = [
  { value: "inspection", label: "Inspection" },
  { value: "preventive", label: "Preventive" },
  { value: "repair", label: "Repair" },
];

export default function MaintenanceQueuePage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const status = searchParams.get("status") ?? "";
  const type = searchParams.get("type") ?? "";
  const q = searchParams.get("q") ?? "";
  const page = Math.max(1, Number(searchParams.get("page") ?? "1") || 1);

  function updateParams(changes: Record<string, string | null>) {
    const next = new URLSearchParams(searchParams);
    for (const [key, value] of Object.entries(changes)) {
      if (value === null || value === "") next.delete(key);
      else next.set(key, value);
    }
    if ("status" in changes || "type" in changes || "q" in changes) next.delete("page");
    setSearchParams(next);
  }

  const [qInput, setQInput] = useState(q);
  useEffect(() => setQInput(q), [q]);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (qInput !== q) updateParams({ q: qInput });
    }, 300);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [qInput, q]);

  const queryString = useMemo(() => {
    const params = new URLSearchParams();
    if (status) params.set("status", status);
    if (type) params.set("type", type);
    if (q) params.set("q", q);
    params.set("page", String(page));
    return params.toString();
  }, [status, type, q, page]);

  const recordsQuery = useApiData<Page<MaintenanceRecord>>(
    `/api/maintenance?${queryString}`,
  );
  const countsQuery = useApiData<MaintenanceCounts>("/api/maintenance/counts");

  const data = recordsQuery.data;
  const items = data?.items ?? [];
  const filtersActive = Boolean(status || type || q);
  const counts = countsQuery.data;

  return (
    <div className="space-y-5">
      <PageIntro
        title="Maintenance queue"
        description="Inspections, preventive maintenance, and repairs. A new record is logged from an asset's detail page."
        actions={
          counts ? (
            <p className="text-sm text-zinc-600">
              Open: <span className="font-semibold">{counts.open}</span> · In progress:{" "}
              <span className="font-semibold">{counts.in_progress}</span>
            </p>
          ) : null
        }
      />

      <section aria-label="Filters" className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
        <div className="grid gap-3 md:grid-cols-3">
          <TextField
            id="maintenance-q"
            label="Search"
            type="search"
            value={qInput}
            onChange={setQInput}
            placeholder="Asset tag, asset name, or summary"
          />
          <SelectField
            id="maintenance-status"
            label="Status"
            value={status}
            onChange={(v) => updateParams({ status: v })}
            options={STATUS_OPTIONS}
            blankOption="All statuses"
          />
          <SelectField
            id="maintenance-type"
            label="Type"
            value={type}
            onChange={(v) => updateParams({ type: v })}
            options={TYPE_OPTIONS}
            blankOption="All types"
          />
        </div>
        {filtersActive ? (
          <div className="mt-3 flex justify-end">
            <button
              type="button"
              onClick={() => {
                setQInput("");
                setSearchParams({});
              }}
              className="text-sm font-medium text-indigo-700 hover:underline"
            >
              Reset filters
            </button>
          </div>
        ) : null}
      </section>

      {recordsQuery.loading ? (
        <LoadingBlock label="Loading maintenance records…" />
      ) : recordsQuery.error ? (
        <ErrorState error={recordsQuery.error} onRetry={recordsQuery.retry} />
      ) : !data || items.length === 0 ? (
        <EmptyState
          title={filtersActive ? "No maintenance records match the current filters." : "No maintenance records yet."}
          hint={
            filtersActive
              ? "Try different keywords or clear the filters."
              : "Open an asset's detail page and use “Log a maintenance record”."
          }
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-zinc-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className="bg-zinc-50 text-xs uppercase tracking-wide text-zinc-500">
                <tr>
                  <th scope="col" className="px-3 py-2">Opened</th>
                  <th scope="col" className="px-3 py-2">Asset</th>
                  <th scope="col" className="px-3 py-2">Type</th>
                  <th scope="col" className="px-3 py-2">Summary</th>
                  <th scope="col" className="px-3 py-2">Status</th>
                  <th scope="col" className="px-3 py-2">Follow-up due</th>
                  <th scope="col" className="px-3 py-2">Cost</th>
                </tr>
              </thead>
              <tbody>
                {items.map((record) => (
                  <tr key={record.id} className="border-t border-zinc-200 hover:bg-zinc-50">
                    <td className="px-3 py-2 font-mono text-xs text-zinc-500">{record.opened_at}</td>
                    <td className="px-3 py-2">
                      <Link
                        to={`/assets/${record.asset.id}`}
                        className="font-mono text-indigo-700 hover:underline"
                      >
                        {record.asset.asset_tag}
                      </Link>
                      <span className="block text-xs text-zinc-500">{record.asset.name}</span>
                    </td>
                    <td className="px-3 py-2">
                      <MaintenanceTypeBadge type={record.type} />
                    </td>
                    <td className="px-3 py-2 font-medium text-zinc-900">
                      <Link to={`/maintenance/${record.id}`} className="hover:underline">
                        {record.summary}
                      </Link>
                    </td>
                    <td className="px-3 py-2">
                      <MaintenanceStatusBadge status={record.status} />
                    </td>
                    <td className="px-3 py-2 text-zinc-600">{record.follow_up_due_on ?? "—"}</td>
                    <td className="px-3 py-2 text-zinc-600">
                      {formatCost(record.cost_minor_units, record.currency)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-zinc-200 px-3 py-3">
            <Pagination
              page={data.page}
              totalPages={data.total_pages}
              total={data.total}
              noun="records"
              onPage={(p) => updateParams({ page: String(p) })}
            />
          </div>
        </div>
      )}
    </div>
  );
}
