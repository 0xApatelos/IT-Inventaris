import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import type { MaintenanceRecord } from "../api/types";
import { MaintenanceStatusBadge, MaintenanceTypeBadge, StatusBadge } from "../components/Badge";
import { Modal } from "../components/Modal";
import { PageIntro } from "../components/PageIntro";
import { SelectField, TextAreaField, TextField } from "../components/form";
import { ErrorState, LoadingBlock } from "../components/states";
import { formatCost, newIdempotencyKey } from "../lib/format";
import { useApiData } from "../hooks/useApiData";
import { ApiError, api } from "../api/client";

function DetailRow({ label, value, mono = false }: { label: string; value: ReactNode; mono?: boolean }) {
  return (
    <div className="flex gap-3 border-b border-zinc-100 py-2 last:border-0">
      <dt className="w-48 shrink-0 text-sm text-zinc-500">{label}</dt>
      <dd className={`min-w-0 break-words text-sm font-medium text-zinc-900 ${mono ? "font-mono" : ""}`}>
        {value === null || value === undefined || value === "" ? "—" : value}
      </dd>
    </div>
  );
}

function CompleteModal({
  record,
  onClose,
  onSuccess,
}: {
  record: MaintenanceRecord;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [actionTaken, setActionTaken] = useState("");
  const [outcome, setOutcome] = useState("");
  const [finalStatus, setFinalStatus] = useState("");
  const [followUp, setFollowUp] = useState("");
  const [cost, setCost] = useState("");
  const [currency, setCurrency] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [idempotencyKey] = useState(() => newIdempotencyKey());

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (submitting) return;
    setBanner(null);
    const clientErrors: Record<string, string> = {};
    if (!actionTaken.trim()) clientErrors.action_taken = "Action taken is required.";
    if (!outcome.trim()) clientErrors.outcome = "Outcome is required.";
    if (record.downtime_applied && !finalStatus)
      clientErrors.final_asset_status = "Choose the final asset status.";
    if ((cost !== "") !== (currency !== "")) {
      clientErrors.currency = "Provide cost and currency together, or leave both empty.";
    }
    setErrors(clientErrors);
    if (Object.keys(clientErrors).length > 0) return;

    setSubmitting(true);
    try {
      const body: Record<string, unknown> = {
        action_taken: actionTaken.trim(),
        outcome: outcome.trim(),
      };
      if (record.downtime_applied) body.final_asset_status = finalStatus;
      if (followUp) body.follow_up_due_on = followUp;
      if (cost !== "" && currency !== "") {
        body.cost_minor_units = Number(cost);
        body.currency = currency.trim().toUpperCase();
      }
      await api.post(`/api/maintenance/${record.id}/complete`, body, {
        headers: { "Idempotency-Key": idempotencyKey },
      });
      onSuccess();
    } catch (error) {
      if (error instanceof ApiError) {
        const fieldError = error.fieldErrors.find((item) =>
          ["action_taken", "outcome", "final_asset_status", "currency", "cost_minor_units"].includes(item.field),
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

  return (
    <Modal title="Complete maintenance" onClose={onClose}>
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        {banner ? (
          <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {banner}
          </div>
        ) : null}
        <TextAreaField
          id="complete-action"
          label="Action taken"
          required
          rows={2}
          value={actionTaken}
          onChange={setActionTaken}
          error={errors.action_taken}
        />
        <TextAreaField
          id="complete-outcome"
          label="Outcome"
          required
          rows={2}
          value={outcome}
          onChange={setOutcome}
          error={errors.outcome}
        />
        {record.downtime_applied ? (
          <SelectField
            id="complete-final-status"
            label="Final asset status"
            required
            value={finalStatus}
            onChange={setFinalStatus}
            options={[
              { value: "available", label: "Available" },
              { value: "in_use", label: "In use" },
            ]}
            error={errors.final_asset_status}
            blankOption="Choose the final status"
            hint="Required because this repair took the asset out of service. Returning to in_use needs a valid custodian."
          />
        ) : null}
        <TextField
          id="complete-follow-up"
          label="Follow-up due on"
          type="date"
          value={followUp}
          onChange={setFollowUp}
        />
        <div className="grid grid-cols-2 gap-3">
          <TextField
            id="complete-cost"
            label="Cost (minor units)"
            type="text"
            value={cost}
            onChange={setCost}
            hint="Integer, e.g. 150000 = 1,500.00"
          />
          <TextField
            id="complete-currency"
            label="Currency"
            type="text"
            value={currency}
            onChange={setCurrency}
            hint="3 letters, e.g. IDR or USD"
          />
        </div>
        {errors.currency ? <p className="text-sm text-red-700">{errors.currency}</p> : null}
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
            disabled={submitting}
            className="rounded-md bg-indigo-600 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Completing…" : "Complete maintenance"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function CancelModal({
  record,
  onClose,
  onSuccess,
}: {
  record: MaintenanceRecord;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [idempotencyKey] = useState(() => newIdempotencyKey());

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (submitting) return;
    if (!reason.trim()) {
      setErrors({ reason: "Reason is required." });
      return;
    }
    setErrors({});
    setSubmitting(true);
    try {
      await api.post(
        `/api/maintenance/${record.id}/cancel`,
        { reason: reason.trim() },
        { headers: { "Idempotency-Key": idempotencyKey } },
      );
      onSuccess();
    } catch (error) {
      if (error instanceof ApiError) {
        const fieldError = error.fieldErrors.find((item) => item.field === "reason");
        if (fieldError) setErrors({ reason: fieldError.message });
        else setBanner(`${error.message} (code: ${error.code})`);
      } else {
        setBanner("Unexpected error. Your input is preserved — you can retry.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal title="Cancel maintenance" onClose={onClose}>
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        {banner ? (
          <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {banner}
          </div>
        ) : null}
        {record.downtime_applied ? (
          <p className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
            This repair took the asset out of service. Cancelling restores the recorded
            pre-downtime status ({record.status_before_downtime}).
          </p>
        ) : null}
        <TextAreaField
          id="cancel-reason"
          label="Reason"
          required
          rows={3}
          value={reason}
          onChange={setReason}
          error={errors.reason}
        />
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-700 shadow-sm hover:bg-zinc-50"
          >
            Keep record
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="rounded-md bg-red-700 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-red-600 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Cancelling…" : "Cancel maintenance"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export default function MaintenanceDetailPage() {
  const { id } = useParams();
  const recordId = Number(id);
  const valid = id !== undefined && Number.isInteger(recordId) && recordId > 0;
  const query = useApiData<MaintenanceRecord>(valid ? `/api/maintenance/${recordId}` : null);
  const [modal, setModal] = useState<null | "complete" | "cancel">(null);
  const [actionBanner, setActionBanner] = useState<string | null>(null);
  const [startKey] = useState(() => newIdempotencyKey());
  const [starting, setStarting] = useState(false);

  async function startRecord() {
    if (starting) return;
    setActionBanner(null);
    setStarting(true);
    try {
      await api.post(`/api/maintenance/${recordId}/start`, undefined, {
        headers: { "Idempotency-Key": startKey },
      });
      query.retry();
    } catch (error) {
      if (error instanceof ApiError) setActionBanner(`${error.message} (code: ${error.code})`);
      else setActionBanner("Unexpected error. You can retry.");
    } finally {
      setStarting(false);
    }
  }

  if (!valid) {
    return (
      <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-700">
        Invalid maintenance link.{" "}
        <Link to="/maintenance" className="underline">
          Back to the queue
        </Link>
      </div>
    );
  }
  if (query.loading) return <LoadingBlock label="Loading maintenance record…" />;
  if (query.error) {
    return (
      <div className="space-y-3">
        <ErrorState error={query.error} onRetry={query.retry} />
        <Link to="/maintenance" className="inline-block text-sm font-medium text-indigo-700 hover:underline">
          ← Back to the queue
        </Link>
      </div>
    );
  }

  const record = query.data;
  if (!record) return null;

  return (
    <div className="space-y-5">
      <Link to="/maintenance" className="inline-block text-sm font-medium text-indigo-700 hover:underline">
        ← Back to the queue
      </Link>
      <PageIntro
        title={record.summary}
        description={`Maintenance #${record.id}`}
        actions={
          <>
            <MaintenanceTypeBadge type={record.type} />
            <MaintenanceStatusBadge status={record.status} />
          </>
        }
      />

      {actionBanner ? (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {actionBanner}
        </div>
      ) : null}

      <section aria-label="Workflow actions" className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">Actions</h2>
        <div className="mt-2 flex flex-wrap gap-2">
          {record.status === "open" ? (
            <button
              type="button"
              onClick={startRecord}
              disabled={starting}
              className="rounded-md bg-indigo-600 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {starting ? "Starting…" : "Start work"}
            </button>
          ) : null}
          {record.status === "in_progress" ? (
            <button
              type="button"
              onClick={() => setModal("complete")}
              className="rounded-md bg-emerald-700 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-emerald-600"
            >
              Complete…
            </button>
          ) : null}
          {record.status === "open" || record.status === "in_progress" ? (
            <button
              type="button"
              onClick={() => setModal("cancel")}
              className="rounded-md border border-red-300 bg-white px-3 py-2 text-sm font-medium text-red-700 shadow-sm hover:bg-red-50"
            >
              Cancel record…
            </button>
          ) : null}
          {record.status === "completed" || record.status === "cancelled" ? (
            <p className="text-sm text-zinc-500">
              This record is closed; no further workflow actions apply.
            </p>
          ) : null}
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">Asset</h2>
          <dl className="mt-2">
            <DetailRow
              label="Asset"
              value={
                <Link to={`/assets/${record.asset.id}`} className="font-mono text-indigo-700 hover:underline">
                  {record.asset.asset_tag}
                </Link>
              }
              mono
            />
            <DetailRow label="Name" value={record.asset.name} />
            <DetailRow label="Asset status" value={<StatusBadge status={record.asset.status} />} />
            <DetailRow label="Custodian" value={record.asset.custodian_display_name ?? "Unassigned"} />
          </dl>
        </section>

        <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">Record</h2>
          <dl className="mt-2">
            <DetailRow label="Type" value={<MaintenanceTypeBadge type={record.type} />} />
            <DetailRow label="Status" value={<MaintenanceStatusBadge status={record.status} />} />
            <DetailRow label="Opened at" value={record.opened_at} mono />
            <DetailRow label="Completed at" value={record.completed_at} mono />
            <DetailRow label="Follow-up due on" value={record.follow_up_due_on} />
            <DetailRow
              label="Cost"
              value={formatCost(record.cost_minor_units, record.currency)}
            />
            <DetailRow label="Downtime applied" value={record.downtime_applied ? "Yes" : "No"} />
            {record.downtime_applied ? (
              <DetailRow label="Status before downtime" value={record.status_before_downtime} />
            ) : null}
          </dl>
        </section>

        <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
            Problem &amp; resolution
          </h2>
          <dl className="mt-2">
            <DetailRow label="Reported issue" value={record.reported_issue} />
            <DetailRow label="Diagnosis" value={record.diagnosis} />
            <DetailRow label="Action taken" value={record.action_taken} />
            <DetailRow label="Outcome" value={record.outcome} />
            <DetailRow label="Notes" value={record.notes} />
          </dl>
        </section>
      </div>

      {modal === "complete" ? (
        <CompleteModal
          record={record}
          onClose={() => setModal(null)}
          onSuccess={() => {
            setModal(null);
            query.retry();
          }}
        />
      ) : null}
      {modal === "cancel" ? (
        <CancelModal
          record={record}
          onClose={() => setModal(null)}
          onSuccess={() => {
            setModal(null);
            query.retry();
          }}
        />
      ) : null}
    </div>
  );
}
