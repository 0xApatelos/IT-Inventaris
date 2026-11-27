import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import type { Asset, AssetHistory, AssetStatus, Custodian } from "../api/types";
import { ConditionBadge, MaintenanceStatusBadge, MaintenanceTypeBadge, StatusBadge } from "../components/Badge";
import { Modal } from "../components/Modal";
import { PageIntro } from "../components/PageIntro";
import { SelectField, TextAreaField } from "../components/form";
import { EmptyState, ErrorState, LoadingBlock } from "../components/states";
import { newIdempotencyKey } from "../lib/format";
import { useApiData } from "../hooks/useApiData";
import { ApiError, api } from "../api/client";

type WorkflowKind = "assign" | "transfer" | "return" | "retire";

const WORKFLOW_TITLES: Record<WorkflowKind, string> = {
  assign: "Assign asset",
  transfer: "Transfer asset",
  return: "Return asset",
  retire: "Retire asset",
};

function DetailRow({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: ReactNode;
  mono?: boolean;
}) {
  return (
    <div className="flex gap-3 border-b border-zinc-100 py-2 last:border-0">
      <dt className="w-48 shrink-0 text-sm text-zinc-500">{label}</dt>
      <dd className={`min-w-0 break-words text-sm font-medium text-zinc-900 ${mono ? "font-mono" : ""}`}>
        {value === null || value === undefined || value === "" ? "—" : value}
      </dd>
    </div>
  );
}

function WorkflowModal({
  kind,
  asset,
  onClose,
  onSuccess,
}: {
  kind: WorkflowKind;
  asset: Asset;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const needsCustodian = kind === "assign" || kind === "transfer";
  const custodiansQuery = useApiData<Custodian[]>(needsCustodian ? "/api/custodians" : null);
  const [custodianId, setCustodianId] = useState("");
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [idempotencyKey] = useState(() => newIdempotencyKey());

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (submitting) return;
    setBanner(null);
    const clientErrors: Record<string, string> = {};
    if (needsCustodian && !custodianId) clientErrors.custodian_id = "Custodian is required.";
    if (!reason.trim()) clientErrors.reason = "Reason is required.";
    setErrors(clientErrors);
    if (Object.keys(clientErrors).length > 0) return;

    setSubmitting(true);
    try {
      const body =
        needsCustodian
          ? { custodian_id: Number(custodianId), reason: reason.trim() }
          : { reason: reason.trim() };
      await api.post(`/api/assets/${asset.id}/${kind}`, body, {
        headers: { "Idempotency-Key": idempotencyKey },
      });
      onSuccess();
    } catch (error) {
      if (error instanceof ApiError) {
        const fieldError = error.fieldErrors.find((item) =>
          ["reason", "custodian_id"].includes(item.field),
        );
        if (fieldError) setErrors({ [fieldError.field]: fieldError.message });
        else setBanner(`${error.message} (code: ${error.code})`);
      } else {
        setBanner("Unexpected error. Your input is preserved — you can retry.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  const activeCustodians = (custodiansQuery.data ?? [])
    .filter((custodian) => custodian.active && custodian.id !== asset.custodian_id)
    .map((custodian) => ({
      value: String(custodian.id),
      label: `${custodian.display_name} (${custodian.department ?? "no department"})`,
    }));

  return (
    <Modal title={WORKFLOW_TITLES[kind]} onClose={onClose}>
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        {kind === "retire" ? (
          <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
            <p className="font-semibold">This action is final in the normal workflow.</p>
            <p className="mt-1">
              Retired assets become read-only, keep their full history, and their asset tag is
              never reused. The asset must have no custodian and no active maintenance.
            </p>
          </div>
        ) : null}

        {banner ? (
          <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {banner}
          </div>
        ) : null}

        {needsCustodian ? (
          <SelectField
            id="workflow-custodian"
            label={kind === "assign" ? "New custodian" : "Transfer to"}
            required
            value={custodianId}
            onChange={setCustodianId}
            options={activeCustodians}
            error={errors.custodian_id}
            disabled={custodiansQuery.loading}
            blankOption={custodiansQuery.loading ? "Loading custodians…" : "Select a custodian"}
          />
        ) : null}

        <TextAreaField
          id="workflow-reason"
          label="Reason"
          required
          rows={3}
          value={reason}
          onChange={setReason}
          error={errors.reason}
          hint="Recorded in the assignment/status history and the audit trail."
        />

        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-700 shadow-sm hover:bg-zinc-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting || (needsCustodian && custodiansQuery.loading)}
            className={`rounded-md px-3 py-2 text-sm font-semibold text-white shadow-sm disabled:cursor-not-allowed disabled:opacity-60 ${
              kind === "retire" ? "bg-red-700 hover:bg-red-600" : "bg-indigo-600 hover:bg-indigo-500"
            }`}
          >
            {submitting
              ? "Working…"
              : kind === "retire"
                ? "Retire asset"
                : WORKFLOW_TITLES[kind]}
          </button>
        </div>
      </form>
    </Modal>
  );
}

type HistoryTab = "assignments" | "status" | "maintenance" | "audit";

function HistorySection({ history, assetId }: { history: AssetHistory; assetId: number }) {
  const [tab, setTab] = useState<HistoryTab>("assignments");

  const tabButton = (key: HistoryTab, label: string, count: number) => (
    <button
      key={key}
      type="button"
      onClick={() => setTab(key)}
      aria-pressed={tab === key}
      className={`rounded-md px-3 py-1.5 text-sm font-medium ${
        tab === key ? "bg-indigo-600 text-white" : "text-zinc-600 hover:bg-zinc-200"
      }`}
    >
      {label} ({count})
    </button>
  );

  return (
    <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap gap-2" role="group" aria-label="History sections">
        {tabButton("assignments", "Assignments", history.assignments.length)}
        {tabButton("status", "Status", history.status_history.length)}
        {tabButton("maintenance", "Maintenance", history.maintenance.length)}
        {tabButton("audit", "Audit", history.audit.length)}
      </div>

      <div className="mt-3">
        {tab === "assignments" ? (
          history.assignments.length === 0 ? (
            <EmptyState title="No assignment history yet." />
          ) : (
            <ul className="divide-y divide-zinc-100">
              {history.assignments.map((row) => (
                <li key={row.id} className="py-2 text-sm">
                  <span className="font-medium capitalize text-zinc-900">{row.operation}</span>
                  <span className="text-zinc-600">
                    {" "}
                    · {row.previous_custodian?.display_name ?? "unassigned"} →{" "}
                    {row.new_custodian?.display_name ?? "unassigned"}
                  </span>
                  <p className="text-zinc-500">{row.reason}</p>
                  <p className="font-mono text-xs text-zinc-400">{row.changed_at}</p>
                </li>
              ))}
            </ul>
          )
        ) : null}

        {tab === "status" ? (
          history.status_history.length === 0 ? (
            <EmptyState title="No status transitions yet." />
          ) : (
            <ul className="divide-y divide-zinc-100">
              {history.status_history.map((row) => (
                <li key={row.id} className="py-2 text-sm">
                  <StatusBadge status={row.previous_status as AssetStatus} />{" "}
                  <span aria-hidden="true" className="text-zinc-400">
                    →{" "}
                  </span>
                  <StatusBadge status={row.new_status as AssetStatus} />
                  <p className="mt-1 text-zinc-500">{row.reason}</p>
                  <p className="font-mono text-xs text-zinc-400">{row.changed_at}</p>
                </li>
              ))}
            </ul>
          )
        ) : null}

        {tab === "maintenance" ? (
          history.maintenance.length === 0 ? (
            <EmptyState title="No maintenance records yet." />
          ) : (
            <ul className="divide-y divide-zinc-100">
              {history.maintenance.map((row) => (
                <li key={row.id} className="py-2 text-sm">
                  <Link to={`/maintenance/${row.id}`} className="font-medium text-indigo-700 hover:underline">
                    {row.summary}
                  </Link>
                  <span className="ml-2 align-middle">
                    <MaintenanceTypeBadge type={row.type} />{" "}
                    <MaintenanceStatusBadge status={row.status} />
                  </span>
                  <p className="font-mono text-xs text-zinc-400">
                    opened {row.opened_at}
                    {row.completed_at ? ` · completed ${row.completed_at}` : ""}
                  </p>
                </li>
              ))}
            </ul>
          )
        ) : null}

        {tab === "audit" ? (
          history.audit.length === 0 ? (
            <EmptyState title="No audit events yet." />
          ) : (
            <ul className="divide-y divide-zinc-100">
              {history.audit.map((row) => (
                <li key={row.id} className="py-2 text-sm">
                  <span className="font-mono font-medium text-zinc-900">{row.action}</span>
                  <p className="text-xs text-zinc-500">
                    by {row.actor_label}
                    {row.request_id ? ` · request ${row.request_id.slice(0, 8)}…` : ""}
                  </p>
                  <p className="mt-1 break-all font-mono text-xs text-zinc-500">
                    {row.before ? `before ${JSON.stringify(row.before)} → ` : "new → "}
                    {row.after ? JSON.stringify(row.after) : ""}
                  </p>
                  <p className="font-mono text-xs text-zinc-400">{row.occurred_at}</p>
                </li>
              ))}
            </ul>
          )
        ) : null}
      </div>
      <p className="mt-3 text-xs text-zinc-500">
        The audit trail helps trace workflows. It is not an anti-tamper log, and without
        authentication the actor label is a display label, not a verified identity.
      </p>
      <Link to={`/assets/${assetId}/maintenance/new`} className="mt-2 inline-block text-sm font-medium text-indigo-700 hover:underline">
        + Log a maintenance record
      </Link>
    </section>
  );
}

export default function AssetDetailPage() {
  const { id } = useParams();
  const assetId = Number(id);
  const valid = id !== undefined && Number.isInteger(assetId) && assetId > 0;
  const query = useApiData<Asset>(valid ? `/api/assets/${assetId}` : null);
  const historyQuery = useApiData<AssetHistory>(valid ? `/api/assets/${assetId}/history` : null);
  const [modal, setModal] = useState<WorkflowKind | null>(null);

  if (!valid) {
    return (
      <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-700">
        Invalid asset link.{" "}
        <Link to="/assets" className="underline">
          Back to assets
        </Link>
      </div>
    );
  }
  if (query.loading) return <LoadingBlock label="Loading asset…" />;
  if (query.error) {
    return (
      <div className="space-y-3">
        <ErrorState error={query.error} onRetry={query.retry} />
        <Link to="/assets" className="inline-block text-sm font-medium text-indigo-700 hover:underline">
          ← Back to assets
        </Link>
      </div>
    );
  }

  const asset = query.data;
  if (!asset) return null;

  const custodianLabel = asset.custodian
    ? [
        asset.custodian.display_name,
        asset.custodian.department,
        asset.custodian.active ? null : "inactive",
      ]
        .filter(Boolean)
        .join(" · ")
    : "Unassigned";

  const isRetired = asset.status === "retired";
  const frozen = asset.status === "under_maintenance";
  const hasCustodian = asset.custodian !== null;

  const actionButton =
    "rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-sm font-medium text-zinc-700 shadow-sm hover:bg-zinc-50 disabled:cursor-not-allowed disabled:opacity-40";

  function refreshAfterWorkflow() {
    setModal(null);
    query.retry();
    historyQuery.retry();
  }

  return (
    <div className="space-y-5">
      <Link to="/assets" className="inline-block text-sm font-medium text-indigo-700 hover:underline">
        ← Back to assets
      </Link>
      <PageIntro
        title={asset.name}
        description={`${asset.asset_tag} · ${asset.category}`}
        actions={
          <>
            <StatusBadge status={asset.status} />
            <ConditionBadge condition={asset.condition} />
            <Link
              to={`/assets/${asset.id}/edit`}
              className="rounded-md border border-indigo-600 px-3 py-1.5 text-sm font-semibold text-indigo-700 hover:bg-indigo-50"
            >
              Edit
            </Link>
          </>
        }
      />

      <section
        aria-label="Workflow actions"
        className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm"
      >
        <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">Actions</h2>
        {isRetired ? (
          <p className="mt-2 text-sm text-zinc-500">
            This asset is retired and read-only in the normal workflow. Its history is preserved.
          </p>
        ) : (
          <div className="mt-2 flex flex-wrap gap-2">
            <button
              type="button"
              className={actionButton}
              disabled={hasCustodian || frozen}
              title={hasCustodian ? "Already has a custodian — use Transfer" : undefined}
              onClick={() => setModal("assign")}
            >
              Assign
            </button>
            <button
              type="button"
              className={actionButton}
              disabled={!hasCustodian || frozen}
              onClick={() => setModal("transfer")}
            >
              Transfer
            </button>
            <button
              type="button"
              className={actionButton}
              disabled={!hasCustodian || frozen}
              onClick={() => setModal("return")}
            >
              Return
            </button>
            <button
              type="button"
              className="rounded-md border border-red-300 bg-white px-3 py-1.5 text-sm font-medium text-red-700 shadow-sm hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-40"
              disabled={frozen}
              onClick={() => setModal("retire")}
            >
              Retire…
            </button>
          </div>
        )}
        {frozen ? (
          <p className="mt-2 text-sm text-amber-800">
            Assignment actions are frozen while the asset is under maintenance.
          </p>
        ) : null}
      </section>

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
            Identification
          </h2>
          <dl className="mt-2">
            <DetailRow label="Asset tag" value={asset.asset_tag} mono />
            <DetailRow label="Name" value={asset.name} />
            <DetailRow label="Category" value={asset.category} />
            <DetailRow label="Manufacturer" value={asset.manufacturer} />
            <DetailRow label="Model" value={asset.model} />
            <DetailRow label="Serial number" value={asset.serial_number} mono />
            <DetailRow label="Specifications" value={asset.specifications} />
          </dl>
        </section>

        <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
            Responsibility &amp; schedule
          </h2>
          <dl className="mt-2">
            <DetailRow label="Location" value={asset.location.name} />
            <DetailRow label="Custodian" value={custodianLabel} />
            <DetailRow label="Status" value={<StatusBadge status={asset.status} />} />
            <DetailRow label="Condition" value={<ConditionBadge condition={asset.condition} />} />
            <DetailRow label="Purchase date" value={asset.purchase_date} />
            <DetailRow label="Warranty expires on" value={asset.warranty_expires_on} />
            <DetailRow label="Next maintenance due on" value={asset.next_maintenance_due_on} />
            <DetailRow label="Notes" value={asset.notes} />
          </dl>
        </section>

        {historyQuery.loading ? (
          <LoadingBlock label="Loading history…" />
        ) : historyQuery.error ? (
          <ErrorState error={historyQuery.error} onRetry={historyQuery.retry} />
        ) : historyQuery.data ? (
          <HistorySection history={historyQuery.data} assetId={asset.id} />
        ) : null}

        <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">Record</h2>
          <dl className="mt-2">
            <DetailRow label="Internal ID" value={asset.id} />
            <DetailRow label="Version" value={asset.version} />
            <DetailRow label="Created at" value={asset.created_at} mono />
            <DetailRow label="Updated at" value={asset.updated_at} mono />
          </dl>
        </section>
      </div>

      {modal ? (
        <WorkflowModal
          kind={modal}
          asset={asset}
          onClose={() => setModal(null)}
          onSuccess={refreshAfterWorkflow}
        />
      ) : null}
    </div>
  );
}
