export type AssetStatus = "available" | "in_use" | "under_maintenance" | "retired";
export type AssetCondition = "good" | "fair" | "poor" | "unknown";

export interface Location {
  id: number;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface Custodian {
  id: number;
  display_name: string;
  department: string | null;
  active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AssetLocationRef {
  id: number;
  name: string;
}

export interface AssetCustodianRef {
  id: number;
  display_name: string;
  department: string | null;
  active: boolean;
}

export interface Asset {
  id: number;
  asset_tag: string;
  name: string;
  category: string;
  manufacturer: string | null;
  model: string | null;
  serial_number: string | null;
  specifications: string | null;
  location: AssetLocationRef;
  custodian: AssetCustodianRef | null;
  custodian_id: number | null;
  status: AssetStatus;
  condition: AssetCondition;
  purchase_date: string | null;
  warranty_expires_on: string | null;
  next_maintenance_due_on: string | null;
  notes: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface AssetFacets {
  categories: string[];
}

export type MaintenanceType = "inspection" | "preventive" | "repair";
export type MaintenanceStatus = "open" | "in_progress" | "completed" | "cancelled";

export interface MaintenanceRecord {
  id: number;
  asset: {
    id: number;
    asset_tag: string;
    name: string;
    status: AssetStatus;
    custodian_display_name: string | null;
  };
  type: MaintenanceType;
  status: MaintenanceStatus;
  summary: string;
  reported_issue: string | null;
  diagnosis: string | null;
  action_taken: string | null;
  outcome: string | null;
  opened_at: string;
  completed_at: string | null;
  follow_up_due_on: string | null;
  cost_minor_units: number | null;
  currency: string | null;
  notes: string | null;
  downtime_applied: boolean;
  status_before_downtime: AssetStatus | null;
}

export interface MaintenanceCounts {
  open: number;
  in_progress: number;
  completed: number;
  cancelled: number;
}

export interface AssignmentHistoryEntry {
  id: number;
  asset_id: number;
  operation: "assign" | "transfer" | "return";
  previous_custodian: { id: number; display_name: string } | null;
  new_custodian: { id: number; display_name: string } | null;
  reason: string;
  changed_at: string;
}

export interface StatusHistoryEntry {
  id: number;
  asset_id: number;
  previous_status: AssetStatus;
  new_status: AssetStatus;
  reason: string;
  changed_at: string;
}

export interface AuditEventEntry {
  id: number;
  entity_type: string;
  entity_id: number;
  action: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  actor_label: string;
  occurred_at: string;
  request_id: string | null;
}

export interface AssetHistory {
  assignments: AssignmentHistoryEntry[];
  status_history: StatusHistoryEntry[];
  maintenance: MaintenanceRecord[];
  audit: AuditEventEntry[];
}

export interface OverviewItem {
  asset_id: number;
  asset_tag: string;
  name: string;
  next_maintenance_due_on?: string;
  warranty_expires_on?: string;
}

export interface OverviewData {
  total_assets: number;
  by_status: Record<AssetStatus, number>;
  by_condition: Record<AssetCondition, number>;
  active_maintenance: { open: number; in_progress: number; total_active: number };
  maintenance_follow_ups: {
    overdue: { count: number; items: OverviewItem[] };
    due_soon: { count: number; items: OverviewItem[] };
  };
  warranty: {
    expiring_soon: { count: number; items: OverviewItem[] };
    expired: number;
  };
  maintenance_costs: { currency: string; total_minor_units: number; records: number }[];
}

export interface ImportRowPreview {
  row_number: number;
  result: "valid" | "invalid";
  errors: string[];
  warnings: string[];
  asset_tag: string;
  name: string;
  category: string;
  location: string;
  location_action: "existing" | "new" | "none";
  custodian: string;
  custodian_action: "existing" | "new" | "none";
}

export interface ImportPreviewResponse {
  summary: {
    total_rows: number;
    valid: number;
    invalid: number;
    warning_count: number;
    new_locations: string[];
    new_custodians: string[];
  };
  rows: ImportRowPreview[];
  rows_truncated: boolean;
  preview_token: string | null;
  file_sha256: string;
}

export interface ImportCommitResponse {
  created_assets: number;
  created_locations: number;
  created_custodians: number;
  asset_ids: number[];
  file_sha256: string;
}

export interface ImportUpdateChange {
  field: string;
  from: string | null;
  to: string;
}

export interface ImportUpdateRowPreview {
  row_number: number;
  result: "valid" | "invalid";
  errors: string[];
  warnings: string[];
  asset_tag: string;
  action: "update" | "none";
  changes: ImportUpdateChange[];
}

export interface ImportUpdatePreviewResponse {
  summary: {
    total_rows: number;
    valid: number;
    invalid: number;
    warning_count: number;
    update_count: number;
    no_change_count: number;
  };
  rows: ImportUpdateRowPreview[];
  rows_truncated: boolean;
  preview_token: string | null;
  file_sha256: string;
}

export interface ImportUpdateCommitResponse {
  updated_assets: number;
  unchanged_rows: number;
  asset_ids: number[];
  file_sha256: string;
}

export type AuditEntityType = "asset" | "location" | "custodian" | "maintenance" | "operator";

export interface AuthStatus {
  mode: "bootstrap" | "enforced";
  authenticated: boolean;
  username: string | null;
  display_name: string | null;
}

export interface BulkTransferItem {
  asset_id: number;
  asset_tag: string;
  previous_custodian_id: number;
  new_custodian_id: number;
}

export interface BulkTransferSkipped {
  asset_id: number;
  asset_tag: string;
  reason: string;
}

export interface BulkTransferResult {
  requested_count: number;
  transferred_count: number;
  skipped_count: number;
  transferred: BulkTransferItem[];
  skipped: BulkTransferSkipped[];
  target_custodian_id: number;
  reason: string;
}

export type AuditAction =
  | "asset.created"
  | "asset.updated"
  | "asset.imported"
  | "asset.assign"
  | "asset.transfer"
  | "asset.return"
  | "asset.retire"
  | "asset.status_changed"
  | "maintenance.created"
  | "maintenance.started"
  | "maintenance.completed"
  | "maintenance.cancelled"
  | "location.created"
  | "location.updated"
  | "custodian.created"
  | "custodian.updated";
