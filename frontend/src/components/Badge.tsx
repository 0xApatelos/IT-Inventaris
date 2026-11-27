import type { AssetCondition, AssetStatus, MaintenanceStatus, MaintenanceType } from "../api/types";

const STATUS_META: Record<AssetStatus, { label: string; className: string }> = {
  available: { label: "Available", className: "border-emerald-200 bg-emerald-50 text-emerald-800" },
  in_use: { label: "In use", className: "border-sky-200 bg-sky-50 text-sky-800" },
  under_maintenance: {
    label: "Under maintenance",
    className: "border-amber-300 bg-amber-50 text-amber-900",
  },
  retired: { label: "Retired", className: "border-zinc-300 bg-zinc-200 text-zinc-700" },
};

const MAINTENANCE_STATUS_META: Record<MaintenanceStatus, { label: string; className: string }> = {
  open: { label: "Open", className: "border-sky-200 bg-sky-50 text-sky-800" },
  in_progress: { label: "In progress", className: "border-amber-300 bg-amber-50 text-amber-900" },
  completed: { label: "Completed", className: "border-emerald-200 bg-emerald-50 text-emerald-800" },
  cancelled: { label: "Cancelled", className: "border-zinc-300 bg-zinc-200 text-zinc-700" },
};

const MAINTENANCE_TYPE_LABEL: Record<MaintenanceType, string> = {
  inspection: "Inspection",
  preventive: "Preventive",
  repair: "Repair",
};

const CONDITION_META: Record<AssetCondition, { label: string; className: string }> = {
  good: { label: "Good", className: "border-emerald-200 bg-emerald-50 text-emerald-800" },
  fair: { label: "Fair", className: "border-amber-300 bg-amber-50 text-amber-900" },
  poor: { label: "Poor", className: "border-red-200 bg-red-50 text-red-800" },
  unknown: { label: "Unknown", className: "border-zinc-300 bg-zinc-100 text-zinc-600" },
};

function Badge({ label, className }: { label: string; className: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${className}`}
    >
      <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-current opacity-60" />
      {label}
    </span>
  );
}

/** Status labels never rely on color alone: the text is always present. */
export function StatusBadge({ status }: { status: AssetStatus }) {
  const meta =
    STATUS_META[status] ?? { label: status, className: "border-zinc-300 bg-zinc-100 text-zinc-600" };
  return <Badge label={meta.label} className={meta.className} />;
}

export function ConditionBadge({ condition }: { condition: AssetCondition }) {
  const meta =
    CONDITION_META[condition] ?? {
      label: condition,
      className: "border-zinc-300 bg-zinc-100 text-zinc-600",
    };
  return <Badge label={meta.label} className={meta.className} />;
}

export function MaintenanceStatusBadge({ status }: { status: MaintenanceStatus }) {
  const meta = MAINTENANCE_STATUS_META[status] ?? {
    label: status,
    className: "border-zinc-300 bg-zinc-100 text-zinc-600",
  };
  return <Badge label={meta.label} className={meta.className} />;
}

export function MaintenanceTypeBadge({ type }: { type: MaintenanceType }) {
  const label = MAINTENANCE_TYPE_LABEL[type] ?? type;
  return (
    <span className="inline-flex whitespace-nowrap rounded-full border border-zinc-300 bg-zinc-100 px-2.5 py-0.5 text-xs font-medium text-zinc-700">
      {label}
    </span>
  );
}
