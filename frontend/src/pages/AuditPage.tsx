import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import type { AuditEventEntry, AuditEntityType, Page } from "../api/types";
import { PageIntro } from "../components/PageIntro";
import { Pagination } from "../components/Pagination";
import { SelectField } from "../components/form";
import { EmptyState, ErrorState, LoadingBlock } from "../components/states";
import { useApiData } from "../hooks/useApiData";

const ENTITY_OPTIONS: { value: AuditEntityType; label: string }[] = [
  { value: "asset", label: "Asset" },
  { value: "location", label: "Location" },
  { value: "custodian", label: "Custodian" },
  { value: "maintenance", label: "Maintenance record" },
];

const ACTION_OPTIONS = [
  { value: "asset.created", label: "Asset created" },
  { value: "asset.updated", label: "Asset updated" },
  { value: "asset.imported", label: "Asset imported (CSV)" },
  { value: "asset.assign", label: "Asset assigned" },
  { value: "asset.transfer", label: "Asset transferred" },
  { value: "asset.return", label: "Asset returned" },
  { value: "asset.retire", label: "Asset retired" },
  { value: "asset.status_changed", label: "Asset status changed" },
  { value: "maintenance.created", label: "Maintenance opened" },
  { value: "maintenance.started", label: "Maintenance started" },
  { value: "maintenance.completed", label: "Maintenance completed" },
  { value: "maintenance.cancelled", label: "Maintenance cancelled" },
  { value: "location.created", label: "Location created" },
  { value: "location.updated", label: "Location updated" },
  { value: "custodian.created", label: "Custodian created" },
  { value: "custodian.updated", label: "Custodian updated" },
];

/** Human-readable detail derived from the audit payload (ADR 0012): the
payload holds only relevant fields, so the detail shows what it can — status
transitions, summaries/outcomes/reasons, asset tags — and falls back to the
list of changed fields for update events. */
function detailOf(event: AuditEventEntry): string | null {
  const before = (event.before ?? {}) as Record<string, unknown>;
  const after = (event.after ?? {}) as Record<string, unknown>;
  const parts: string[] = [];

  if (
    typeof before.status === "string" &&
    typeof after.status === "string" &&
    before.status !== after.status
  ) {
    parts.push(`${before.status} → ${after.status}`);
  }
  if (event.action === "asset.updated" && Object.keys(after).length > 0) {
    parts.push(`changed: ${Object.keys(after).sort().join(", ")}`);
  }
  if (typeof after.summary === "string") parts.push(after.summary);
  if (typeof after.outcome === "string") parts.push(after.outcome);
  if (typeof after.reason === "string") parts.push(after.reason);
  if (typeof after.asset_tag === "string") {
    parts.push(
      typeof after.name === "string" ? `${after.asset_tag} — ${after.name}` : after.asset_tag,
    );
  } else if (typeof after.name === "string") {
    parts.push(after.name);
  } else if (typeof after.display_name === "string") {
    parts.push(after.display_name);
  }
  return parts.length > 0 ? parts.join(" · ") : null;
}

function entityOf(event: AuditEventEntry): { label: string; href: string } {
  const payload = (event.after ?? event.before ?? {}) as Record<string, unknown>;
  const tag = typeof payload.asset_tag === "string" ? payload.asset_tag : null;
  const name = typeof payload.name === "string" ? payload.name : null;
  const displayName =
    typeof payload.display_name === "string" ? payload.display_name : null;
  const summary = typeof payload.summary === "string" ? payload.summary : null;

  switch (event.entity_type) {
    case "asset":
      return { label: tag ?? `asset #${event.entity_id}`, href: `/assets/${event.entity_id}` };
    case "maintenance":
      return {
        label: summary ?? `maintenance #${event.entity_id}`,
        href: `/maintenance/${event.entity_id}`,
      };
    case "location":
      return { label: name ?? `location #${event.entity_id}`, href: "/locations-custodians" };
    default:
      return {
        label: displayName ?? `custodian #${event.entity_id}`,
        href: "/locations-custodians",
      };
  }
}

export default function AuditPage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const entityType = (searchParams.get("entity_type") ?? "") as AuditEntityType | "";
  const action = searchParams.get("action") ?? "";
  const page = Math.max(1, Number(searchParams.get("page") ?? "1") || 1);

  function updateParams(changes: Record<string, string | null>) {
    const next = new URLSearchParams(searchParams);
    for (const [key, value] of Object.entries(changes)) {
      if (value === null || value === "") next.delete(key);
      else next.set(key, value);
    }
    if ("entity_type" in changes || "action" in changes) next.delete("page");
    setSearchParams(next);
  }

  const queryString = useMemo(() => {
    const params = new URLSearchParams();
    if (entityType) params.set("entity_type", entityType);
    if (action) params.set("action", action);
    params.set("page", String(page));
    return params.toString();
  }, [entityType, action, page]);

  const eventsQuery = useApiData<Page<AuditEventEntry>>(`/api/audit?${queryString}`);
  const data = eventsQuery.data;
  const items = data?.items ?? [];
  const filtersActive = Boolean(entityType || action);

  return (
    <div className="space-y-5">
      <PageIntro
        title="Audit trail"
        description="Every recorded change across the whole application, newest first. Application-level trace only — not an anti-tamper log, and the actor is a display label (no authentication yet)."
      />

      <section
        aria-label="Audit filters"
        className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm"
      >
        <div className="grid gap-3 md:grid-cols-2">
          <SelectField
            id="audit-entity-type"
            label="Entity type"
            value={entityType}
            onChange={(v) => updateParams({ entity_type: v })}
            options={ENTITY_OPTIONS}
            blankOption="All entity types"
          />
          <SelectField
            id="audit-action"
            label="Action"
            value={action}
            onChange={(v) => updateParams({ action: v })}
            options={ACTION_OPTIONS}
            blankOption="All actions"
          />
        </div>
        {filtersActive ? (
          <div className="mt-3 flex justify-end">
            <button
              type="button"
              onClick={() => setSearchParams({})}
              className="text-sm font-medium text-indigo-700 hover:underline"
            >
              Reset filters
            </button>
          </div>
        ) : null}
      </section>

      {eventsQuery.loading ? (
        <LoadingBlock label="Loading audit events…" />
      ) : eventsQuery.error ? (
        <ErrorState error={eventsQuery.error} onRetry={eventsQuery.retry} />
      ) : !data || items.length === 0 ? (
        <EmptyState
          title={
            filtersActive
              ? "No audit events match the current filters."
              : "No audit events yet."
          }
          hint={
            filtersActive
              ? "Try different filters or clear them."
              : "Events appear as soon as assets, locations, custodians, or maintenance records change."
          }
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-zinc-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-sm">
              <thead className="bg-zinc-50 text-xs uppercase tracking-wide text-zinc-500">
                <tr>
                  <th scope="col" className="px-3 py-2">
                    When
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Action
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Entity
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Detail
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Actor
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Request
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((event) => {
                  const detail = detailOf(event);
                  const entity = entityOf(event);
                  return (
                    <tr key={event.id} className="border-t border-zinc-200 hover:bg-zinc-50">
                      <td className="px-3 py-2 font-mono text-xs text-zinc-500">
                        {event.occurred_at}
                      </td>
                      <td className="px-3 py-2 font-mono text-xs font-medium text-zinc-900">
                        {event.action}
                      </td>
                      <td className="max-w-[220px] truncate px-3 py-2">
                        <Link to={entity.href} className="text-indigo-700 hover:underline">
                          {entity.label}
                        </Link>
                      </td>
                      <td className="max-w-[320px] truncate px-3 py-2 text-zinc-600">
                        {detail ?? "—"}
                      </td>
                      <td className="px-3 py-2 text-zinc-600">{event.actor_label}</td>
                      <td className="px-3 py-2 font-mono text-xs text-zinc-400">
                        {event.request_id ? event.request_id.slice(0, 8) : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="border-t border-zinc-200 px-3 py-3">
            <Pagination
              page={data.page}
              totalPages={data.total_pages}
              total={data.total}
              noun="events"
              onPage={(p) => updateParams({ page: String(p) })}
            />
          </div>
        </div>
      )}
    </div>
  );
}
