import { Link } from "react-router-dom";
import type { AssetCondition, AssetStatus, OverviewData, OverviewItem } from "../api/types";
import { PageIntro } from "../components/PageIntro";
import { EmptyState, ErrorState, LoadingBlock } from "../components/states";
import { formatCost } from "../lib/format";
import { useApiData } from "../hooks/useApiData";

const STATUS_LABELS: Record<AssetStatus, string> = {
  available: "Available",
  in_use: "In use",
  under_maintenance: "Under maintenance",
  retired: "Retired",
};

const CONDITION_LABELS: Record<AssetCondition, string> = {
  good: "Good",
  fair: "Fair",
  poor: "Poor",
  unknown: "Unknown",
};

function MetricCard({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
      <p className="text-sm text-zinc-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-zinc-900">{value}</p>
    </div>
  );
}

function FollowUpList({
  title,
  emptyText,
  data,
  dateKey,
}: {
  title: string;
  emptyText: string;
  data: { count: number; items: OverviewItem[] };
  dateKey: "next_maintenance_due_on" | "warranty_expires_on";
}) {
  return (
    <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
      <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">{title}</h2>
      <p className="mt-1 text-2xl font-semibold text-zinc-900">{data.count}</p>
      {data.items.length === 0 ? (
        <p className="mt-2 text-sm text-zinc-500">{emptyText}</p>
      ) : (
        <ul className="mt-2 divide-y divide-zinc-100">
          {data.items.map((item) => (
            <li key={item.asset_id} className="flex items-baseline justify-between gap-3 py-1.5">
              <Link
                to={`/assets/${item.asset_id}`}
                className="font-mono text-sm text-indigo-700 hover:underline"
              >
                {item.asset_tag}
              </Link>
              <span className="min-w-0 flex-1 truncate text-sm text-zinc-600">{item.name}</span>
              <span className="font-mono text-xs text-zinc-500">{item[dateKey]}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function OverviewPage() {
  const query = useApiData<OverviewData>("/api/overview");

  if (query.loading) return <LoadingBlock label="Loading overview…" />;
  if (query.error) return <ErrorState error={query.error} onRetry={query.retry} />;
  const data = query.data;
  if (!data) return null;

  const statusEntries = Object.entries(data.by_status) as [AssetStatus, number][];
  const conditionEntries = Object.entries(data.by_condition) as [AssetCondition, number][];

  return (
    <div className="space-y-5">
      <PageIntro
        title="Overview"
        description="Operational metrics computed from the database. Definitions are listed at the bottom of this page."
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Total assets" value={data.total_assets} />
        <MetricCard label="Maintenance open" value={data.active_maintenance.open} />
        <MetricCard label="Maintenance in progress" value={data.active_maintenance.in_progress} />
        <MetricCard label="Overdue maintenance" value={data.maintenance_follow_ups.overdue.count} />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
            Assets by status
          </h2>
          <ul className="mt-2">
            {statusEntries.map(([status, count]) => (
              <li
                key={status}
                className="flex items-center justify-between border-b border-zinc-100 py-1.5 last:border-0"
              >
                <span className="text-sm text-zinc-700">{STATUS_LABELS[status]}</span>
                <Link
                  to={`/assets?status=${status}`}
                  className="text-sm font-semibold text-indigo-700 hover:underline"
                >
                  {count}
                </Link>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
            Assets by condition
          </h2>
          <ul className="mt-2">
            {conditionEntries.map(([condition, count]) => (
              <li
                key={condition}
                className="flex items-center justify-between border-b border-zinc-100 py-1.5 last:border-0"
              >
                <span className="text-sm text-zinc-700">{CONDITION_LABELS[condition]}</span>
                <Link
                  to={`/assets?condition=${condition}`}
                  className="text-sm font-semibold text-indigo-700 hover:underline"
                >
                  {count}
                </Link>
              </li>
            ))}
          </ul>
        </section>

        <FollowUpList
          title="Overdue maintenance (excluding retired)"
          emptyText="Nothing overdue."
          data={data.maintenance_follow_ups.overdue}
          dateKey="next_maintenance_due_on"
        />
        <FollowUpList
          title="Maintenance due soon (next 14 days)"
          emptyText="Nothing due in the next 14 days."
          data={data.maintenance_follow_ups.due_soon}
          dateKey="next_maintenance_due_on"
        />
        <FollowUpList
          title="Warranty expiring soon (next 30 days)"
          emptyText="No warranty expires within 30 days."
          data={data.warranty.expiring_soon}
          dateKey="warranty_expires_on"
        />

        <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
            Maintenance cost (completed records)
          </h2>
          {data.maintenance_costs.length === 0 ? (
            <p className="mt-2 text-sm text-zinc-500">
              No completed maintenance with a recorded cost yet.
            </p>
          ) : (
            <table className="mt-2 w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-zinc-500">
                  <th scope="col" className="py-1">Currency</th>
                  <th scope="col" className="py-1">Total</th>
                  <th scope="col" className="py-1">Records</th>
                </tr>
              </thead>
              <tbody>
                {data.maintenance_costs.map((row) => (
                  <tr key={row.currency} className="border-t border-zinc-100">
                    <td className="py-1.5 font-medium text-zinc-900">{row.currency}</td>
                    <td className="py-1.5 text-zinc-700">
                      {formatCost(row.total_minor_units, row.currency)}
                    </td>
                    <td className="py-1.5 text-zinc-700">{row.records}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="mt-2 text-xs text-zinc-500">
            Costs are grouped per currency and never summed across currencies.
          </p>
        </section>
      </div>

      {data.warranty.expired > 0 ? (
        <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-4 text-sm text-zinc-600">
          {data.warranty.expired} asset(s) have an expired warranty (excluding retired).
        </div>
      ) : null}

      <section className="rounded-lg border border-zinc-200 bg-white p-4 text-sm text-zinc-600 shadow-sm">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
          Metric definitions
        </h2>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>
            <strong>Overdue maintenance:</strong> assets (excluding retired) whose next
            maintenance due date is before today (UTC).
          </li>
          <li>
            <strong>Due soon:</strong> due date within the next 14 days, including today (UTC).
          </li>
          <li>
            <strong>Warranty expiring soon:</strong> expiry date within the next 30 days,
            including today (UTC). <strong>Expired:</strong> expiry date before today.
          </li>
          <li>
            <strong>Maintenance cost:</strong> sum of the cost of completed maintenance records
            with a recorded cost, grouped per currency (integer minor units).
          </li>
          <li>
            The MVP ships no notifications — follow-ups appear only as lists in this
            application.
          </li>
        </ul>
      </section>

      {data.total_assets === 0 ? (
        <EmptyState title="No assets yet." hint="Register assets or run the demo seed to see metrics." />
      ) : null}
    </div>
  );
}
