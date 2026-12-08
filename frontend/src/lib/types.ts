export type UserRole = "SUPER_ADMIN" | "ORGANIZATION_ADMIN" | "STAFF" | "USER";
export type UserStatus = "ACTIVE" | "SUSPENDED" | "INACTIVE";
export type ReportType = "LOST" | "FOUND";
export type ReportStatus =
  | "SUBMITTED"
  | "PROCESSING"
  | "ACTIVE"
  | "MATCHED"
  | "CLAIM_PENDING"
  | "RECOVERED"
  | "DUPLICATE"
  | "INVALID"
  | "ARCHIVED"
  | "FAILED_AI";
export type ConfidenceTier = "STRONG" | "POSSIBLE" | "WEAK";
export type MatchStatus =
  | "PENDING_REVIEW"
  | "NOTIFIED"
  | "NEEDS_HUMAN_REVIEW"
  | "CLAIMED"
  | "FALSE_POSITIVE"
  | "DISMISSED"
  | "RESOLVED";
export type ClaimStatus =
  | "SUBMITTED"
  | "UNDER_REVIEW"
  | "MORE_INFO_REQUESTED"
  | "APPROVED"
  | "REJECTED"
  | "WITHDRAWN";
export type HandoverStatus = "SCHEDULED" | "HANDED_OVER" | "CANCELLED";
export type WorkflowStatus = "QUEUED" | "RUNNING" | "COMPLETED" | "PARTIAL_FAILURE" | "FAILED";

export interface User {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  organization_id: string | null;
  organization_name: string | null;
  location?: string | null;
  status: UserStatus;
  notification_preferences: Record<string, boolean>;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: User;
}

export interface PredefinedLocation {
  name: string;
  zone?: string | null;
}

export interface OrganizationPublic {
  id: string;
  name: string;
  slug: string;
  organization_type: string;
  predefined_locations: PredefinedLocation[];
}

export interface Organization extends OrganizationPublic {
  contact_email: string;
  invite_code?: string | null;
  status: "ACTIVE" | "SUSPENDED" | "ARCHIVED";
  created_at: string;
}

export interface ReportImage {
  id: string;
  mime_type: string;
  size_bytes: number;
  processing_status: "PENDING" | "COMPLETED" | "FAILED";
  detected_objects: string[];
  caption?: string | null;
  url: string;
  created_at: string;
}

export interface Report {
  id: string;
  report_number: string;
  organization_id: string;
  user_id: string;
  report_type: ReportType;
  item_name: string;
  category: string;
  description: string;
  private_verification_description?: string | null;
  handover_notes?: string | null;
  brand?: string | null;
  color?: string | null;
  location: string;
  event_datetime: string;
  status: ReportStatus;
  processing_error?: string | null;
  images: ReportImage[];
  created_at: string;
  updated_at: string;
}

export interface Match {
  id: string;
  organization_id: string;
  lost_report_id: string;
  found_report_id: string;
  image_score: number;
  text_score: number;
  location_score: number;
  category_score: number;
  date_score: number;
  final_score: number;
  confidence_tier: ConfidenceTier;
  match_status: MatchStatus;
  explanation: {
    reasons?: string[];
    has_image_comparison?: boolean;
  };
  reviewer_notes?: string | null;
  disclaimer: string;
  lost_report?: Report | null;
  found_report?: Report | null;
  created_at: string;
  updated_at: string;
}

export interface ClaimEvidenceItem {
  evidence_id: string;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  url?: string | null;
}

export interface Claim {
  id: string;
  organization_id: string;
  match_id: string;
  claimant_id: string;
  claimant_name?: string | null;
  explanation: string;
  additional_info_response?: string | null;
  status: ClaimStatus;
  reviewed_by?: string | null;
  reviewer_notes?: string | null;
  rejection_reason?: string | null;
  reviewed_at?: string | null;
  evidence_items: ClaimEvidenceItem[];
  created_at: string;
  updated_at: string;
}

export interface Recovery {
  id: string;
  organization_id: string;
  report_id: string;
  claim_id: string;
  handover_status: HandoverStatus;
  handover_location: string;
  handover_datetime?: string | null;
  confirmed_by?: string | null;
  staff_notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface NotificationItem {
  id: string;
  user_id: string;
  organization_id: string;
  title: string;
  message: string;
  notification_type: string;
  related_entity_type?: string | null;
  related_entity_id?: string | null;
  read_at?: string | null;
  created_at: string;
}

export interface AgentEvent {
  id: string;
  node_name: string;
  event_type: string;
  execution_status: string;
  duration_ms: number;
  safe_metadata: Record<string, unknown>;
  created_at: string;
}

export interface AgentRun {
  id: string;
  workflow_id: string;
  organization_id: string;
  report_id?: string | null;
  report_number?: string | null;
  workflow_type: string;
  workflow_status: WorkflowStatus;
  model_versions: Record<string, unknown>;
  retry_count: number;
  started_at?: string | null;
  completed_at?: string | null;
  error_message?: string | null;
  created_at: string;
  events: AgentEvent[];
}
