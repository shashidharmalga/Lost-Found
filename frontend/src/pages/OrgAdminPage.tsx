import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select, Textarea } from "@/components/ui/form";
import { useAuth } from "@/features/auth/AuthContext";
import { apiRequest } from "@/lib/api";
import type { Claim, Match, Recovery, Report, User, UserRole, UserStatus } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

type AdminTab = "overview" | "reports" | "matches" | "claims" | "recoveries" | "users";

export function OrgAdminPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [tab, setTab] = useState<AdminTab>("overview");
  const [orgFilter, setOrgFilter] = useState(user?.organization_id || "");

  // Claim review dialog state
  const [reviewingClaim, setReviewingClaim] = useState<Claim | null>(null);
  const [claimDecision, setClaimDecision] = useState<"APPROVE" | "REJECT" | "REQUEST_MORE_INFO">("APPROVE");
  const [reviewerNotes, setReviewerNotes] = useState("");
  const [rejectionReason, setRejectionReason] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);

  // Recovery dialog state
  const [handoverClaimId, setHandoverClaimId] = useState("");
  const [handoverLocation, setHandoverLocation] = useState("");
  const [handoverNotes, setHandoverNotes] = useState("");

  // Add member state
  const [newMemberName, setNewMemberName] = useState("");
  const [newMemberEmail, setNewMemberEmail] = useState("");
  const [newMemberPassword, setNewMemberPassword] = useState("");
  const [newMemberRole, setNewMemberRole] = useState<UserRole>("STAFF");

  const orgParam = orgFilter ? `organization_id=${orgFilter}` : "";

  const { data: dashboard } = useQuery({
    queryKey: ["org-dashboard", orgFilter],
    queryFn: () =>
      apiRequest<{
        organization_id: string;
        metrics: Record<string, number>;
        recent_activity: { id: string; action: string; entity_type: string; created_at: string }[];
      }>(`/dashboard/organization${orgParam ? `?${orgParam}` : ""}`),
  });

  const effectiveOrgId = orgFilter || dashboard?.organization_id || "";

  const { data: reports } = useQuery({
    queryKey: ["admin-reports", effectiveOrgId],
    queryFn: () => apiRequest<{ items: Report[] }>(`/reports?page_size=50${effectiveOrgId ? `&organization_id=${effectiveOrgId}` : ""}`),
    enabled: tab === "reports" && Boolean(effectiveOrgId || user?.role !== "SUPER_ADMIN"),
  });

  const { data: matches } = useQuery({
    queryKey: ["admin-matches", effectiveOrgId],
    queryFn: () => apiRequest<{ items: Match[] }>(`/matches?page_size=50${effectiveOrgId ? `&organization_id=${effectiveOrgId}` : ""}`),
    enabled: tab === "matches" && Boolean(effectiveOrgId || user?.role !== "SUPER_ADMIN"),
  });

  const { data: claims } = useQuery({
    queryKey: ["admin-claims", effectiveOrgId],
    queryFn: () => apiRequest<{ items: Claim[] }>(`/admin/claims?page_size=50${effectiveOrgId ? `&organization_id=${effectiveOrgId}` : ""}`),
    enabled: (tab === "claims" || tab === "recoveries") && Boolean(effectiveOrgId || user?.role !== "SUPER_ADMIN"),
  });

  const { data: recoveries } = useQuery({
    queryKey: ["admin-recoveries", effectiveOrgId],
    queryFn: () => apiRequest<Recovery[]>(`/recoveries${effectiveOrgId ? `?organization_id=${effectiveOrgId}` : ""}`),
    enabled: tab === "recoveries" && Boolean(effectiveOrgId || user?.role !== "SUPER_ADMIN"),
  });

  const { data: members } = useQuery({
    queryKey: ["org-members", effectiveOrgId],
    queryFn: () => apiRequest<User[]>(`/organizations/${effectiveOrgId}/members`),
    enabled: tab === "users" && Boolean(effectiveOrgId),
  });

  const updateReportStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiRequest(`/reports/${id}`, { method: "PUT", body: JSON.stringify({ status }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-reports"] }),
  });

  const retryReportAi = useMutation({
    mutationFn: (id: string) => apiRequest(`/reports/${id}/matches/refresh`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-reports"] });
      qc.invalidateQueries({ queryKey: ["ai-workflows"] });
    },
  });

  const reviewMatchMutation = useMutation({
    mutationFn: ({ id, match_status }: { id: string; match_status: string }) =>
      apiRequest(`/matches/${id}/review`, {
        method: "PUT",
        body: JSON.stringify({ match_status, reviewer_notes: `Reviewed by ${user?.name}` }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-matches"] }),
  });

  const reviewClaimMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/admin/claims/${reviewingClaim!.id}/review`, {
        method: "PUT",
        body: JSON.stringify({
          decision: claimDecision,
          reviewer_notes: reviewerNotes || undefined,
          rejection_reason: claimDecision === "REJECT" ? rejectionReason : undefined,
        }),
      }),
    onSuccess: () => {
      setReviewingClaim(null);
      setReviewerNotes("");
      setRejectionReason("");
      qc.invalidateQueries({ queryKey: ["admin-claims"] });
      qc.invalidateQueries({ queryKey: ["org-dashboard"] });
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Review failed"),
  });

  const createRecoveryMutation = useMutation({
    mutationFn: () =>
      apiRequest("/recoveries", {
        method: "POST",
        body: JSON.stringify({
          claim_id: handoverClaimId,
          handover_location: handoverLocation,
          handover_status: "HANDED_OVER",
          staff_notes: handoverNotes || undefined,
        }),
      }),
    onSuccess: () => {
      setHandoverClaimId("");
      setHandoverLocation("");
      setHandoverNotes("");
      qc.invalidateQueries({ queryKey: ["admin-recoveries"] });
      qc.invalidateQueries({ queryKey: ["org-dashboard"] });
    },
  });

  const updateMemberMutation = useMutation({
    mutationFn: ({ userId, role, status }: { userId: string; role?: UserRole; status?: UserStatus }) =>
      apiRequest(`/organizations/${effectiveOrgId}/members/${userId}`, {
        method: "PUT",
        body: JSON.stringify({ role, status }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["org-members"] }),
  });

  const createMemberMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/organizations/${effectiveOrgId}/members`, {
        method: "POST",
        body: JSON.stringify({
          name: newMemberName,
          email: newMemberEmail,
          password: newMemberPassword,
          role: newMemberRole,
        }),
      }),
    onSuccess: () => {
      setNewMemberName("");
      setNewMemberEmail("");
      setNewMemberPassword("");
      qc.invalidateQueries({ queryKey: ["org-members"] });
    },
  });

  const tabs: { id: AdminTab; label: string }[] = [
    { id: "overview", label: "Dashboard" },
    { id: "reports", label: "Reports" },
    { id: "matches", label: "Matches" },
    { id: "claims", label: "Claims" },
    { id: "recoveries", label: "Recoveries" },
    { id: "users", label: "Members" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Organization Administration</h1>
          <p className="text-sm text-slate-500">
            Manage reports, verify private ownership evidence, confirm handovers, and administer members.
          </p>
        </div>
        {user?.role === "SUPER_ADMIN" && (
          <Input
            className="max-w-xs"
            placeholder="Scope Organization UUID"
            value={orgFilter}
            onChange={(e) => setOrgFilter(e.target.value)}
          />
        )}
      </div>

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {tabs.map((t) => (
          <Button
            key={t.id}
            size="sm"
            variant={tab === t.id ? "default" : "outline"}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </Button>
        ))}
        <Link to="/admin/ai-monitoring" className="ml-auto">
          <Button size="sm" variant="secondary">
            Open Agent Monitoring
          </Button>
        </Link>
      </div>

      {tab === "overview" && dashboard && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(dashboard.metrics).map(([k, v]) => (
              <Card key={k}>
                <CardContent className="p-5">
                  <div className="text-xs font-medium uppercase text-slate-500">{k.replaceAll("_", " ")}</div>
                  <div className="mt-2 text-2xl font-bold text-slate-900">{v}</div>
                </CardContent>
              </Card>
            ))}
          </div>
          <Card>
            <CardHeader>
              <CardTitle>Recent Organization Audit Trail</CardTitle>
            </CardHeader>
            <CardContent className="divide-y divide-slate-100 text-sm">
              {dashboard.recent_activity.map((a) => (
                <div key={a.id} className="flex items-center justify-between py-2.5">
                  <span className="font-medium text-slate-800">
                    {a.action} ({a.entity_type})
                  </span>
                  <span className="text-xs text-slate-400">{formatDateTime(a.created_at)}</span>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "reports" && (
        <div className="space-y-3">
          {(reports?.items || []).map((r) => (
            <Card key={r.id}>
              <CardContent className="flex flex-col justify-between gap-3 p-4 sm:flex-row sm:items-center">
                <div>
                  <div className="flex items-center gap-2">
                    <Badge variant={r.report_type === "LOST" ? "danger" : "indigo"}>{r.report_type}</Badge>
                    <Badge variant={statusBadgeVariant(r.status)}>{r.status}</Badge>
                    <span className="font-mono text-xs text-slate-500">{r.report_number}</span>
                  </div>
                  <Link to={`/reports/${r.id}`} className="mt-1 block font-semibold text-slate-900 hover:text-indigo-600">
                    {r.item_name}
                  </Link>
                  {r.processing_error && <div className="text-xs text-red-600">{r.processing_error}</div>}
                </div>
                <div className="flex flex-wrap gap-2">
                  {r.status === "FAILED_AI" && (
                    <Button size="sm" onClick={() => retryReportAi.mutate(r.id)} disabled={retryReportAi.isPending}>
                      Retry AI
                    </Button>
                  )}
                  <Button size="sm" variant="outline" onClick={() => updateReportStatus.mutate({ id: r.id, status: "DUPLICATE" })}>
                    Mark Duplicate
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => updateReportStatus.mutate({ id: r.id, status: "INVALID" })}>
                    Mark Invalid
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => updateReportStatus.mutate({ id: r.id, status: "ARCHIVED" })}>
                    Archive
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {tab === "matches" && (
        <div className="space-y-3">
          {(matches?.items || []).map((m) => (
            <Card key={m.id}>
              <CardContent className="flex flex-col justify-between gap-3 p-4 sm:flex-row sm:items-center">
                <div>
                  <div className="flex items-center gap-2">
                    <Badge variant={statusBadgeVariant(m.confidence_tier)}>{m.confidence_tier}</Badge>
                    <Badge variant={statusBadgeVariant(m.match_status)}>{m.match_status}</Badge>
                    <span className="font-semibold text-slate-900">{m.final_score.toFixed(1)}%</span>
                  </div>
                  <div className="mt-1 text-sm text-slate-700">
                    {m.lost_report?.item_name} ↔ {m.found_report?.item_name}
                  </div>
                  <div className="text-xs text-slate-500">{(m.explanation?.reasons || []).join(" • ")}</div>
                </div>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => reviewMatchMutation.mutate({ id: m.id, match_status: "NEEDS_HUMAN_REVIEW" })}
                  >
                    Flag Human Review
                  </Button>
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={() => reviewMatchMutation.mutate({ id: m.id, match_status: "FALSE_POSITIVE" })}
                  >
                    False Positive
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {tab === "claims" && (
        <div className="space-y-3">
          {(claims?.items || []).map((c) => (
            <Card key={c.id}>
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle>Claim by {c.claimant_name || c.claimant_id.slice(0, 8)}</CardTitle>
                  <CardDescription>{formatDateTime(c.created_at)}</CardDescription>
                </div>
                <Badge variant={statusBadgeVariant(c.status)}>{c.status}</Badge>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <p className="text-slate-700">{c.explanation}</p>
                {c.additional_info_response && (
                  <p className="rounded-md bg-slate-50 p-2.5 text-slate-700">
                    <strong>Follow-up info:</strong> {c.additional_info_response}
                  </p>
                )}
                {c.evidence_items.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {c.evidence_items.map((ev) => (
                      <a
                        key={ev.evidence_id}
                        href={ev.url || "#"}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded-md border border-slate-200 px-2.5 py-1 text-xs text-indigo-700"
                      >
                        Evidence: {ev.original_filename}
                      </a>
                    ))}
                  </div>
                )}
                <Button
                  size="sm"
                  onClick={() => {
                    setActionError(null);
                    setReviewingClaim(c);
                  }}
                >
                  Review Claim
                </Button>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {tab === "recoveries" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Confirm Item Handover</CardTitle>
              <CardDescription>Only APPROVED claims can be handed over and marked RECOVERED.</CardDescription>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={(e: FormEvent) => {
                  e.preventDefault();
                  createRecoveryMutation.mutate();
                }}
                className="space-y-3"
              >
                <div>
                  <Label>Approved Claim</Label>
                  <Select value={handoverClaimId} onChange={(e) => setHandoverClaimId(e.target.value)} required>
                    <option value="">-- Select approved claim --</option>
                    {(claims?.items || [])
                      .filter((c) => c.status === "APPROVED")
                      .map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.claimant_name || c.claimant_id.slice(0, 8)} — {c.explanation.slice(0, 40)}
                        </option>
                      ))}
                  </Select>
                </div>
                <div>
                  <Label>Handover Location</Label>
                  <Input
                    required
                    placeholder="e.g., Central Security Desk"
                    value={handoverLocation}
                    onChange={(e) => setHandoverLocation(e.target.value)}
                  />
                </div>
                <div>
                  <Label>Staff Notes</Label>
                  <Textarea value={handoverNotes} onChange={(e) => setHandoverNotes(e.target.value)} />
                </div>
                <Button type="submit" disabled={createRecoveryMutation.isPending}>
                  Confirm Handover &amp; Close Reports
                </Button>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Recovery History</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {(recoveries || []).map((rec) => (
                <div key={rec.id} className="rounded-lg border border-slate-200 p-3 text-sm">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-900">{rec.handover_location}</span>
                    <Badge variant={statusBadgeVariant(rec.handover_status)}>{rec.handover_status}</Badge>
                  </div>
                  <div className="mt-1 text-xs text-slate-500">{formatDateTime(rec.handover_datetime || rec.created_at)}</div>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "users" && (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Organization Members</CardTitle>
            </CardHeader>
            <CardContent className="divide-y divide-slate-100">
              {(members || []).map((m) => (
                <div key={m.id} className="flex flex-col justify-between gap-2 py-3 sm:flex-row sm:items-center">
                  <div>
                    <div className="font-medium text-slate-900">{m.name}</div>
                    <div className="text-xs text-slate-500">{m.email}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={statusBadgeVariant(m.status)}>{m.status}</Badge>
                    <Select
                      className="h-8 w-44 text-xs"
                      value={m.role}
                      disabled={m.role === "SUPER_ADMIN"}
                      onChange={(e) =>
                        updateMemberMutation.mutate({ userId: m.id, role: e.target.value as UserRole })
                      }
                    >
                      <option value="USER">USER</option>
                      <option value="STAFF">STAFF</option>
                      <option value="ORGANIZATION_ADMIN">ORGANIZATION_ADMIN</option>
                    </Select>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        updateMemberMutation.mutate({
                          userId: m.id,
                          status: m.status === "ACTIVE" ? "SUSPENDED" : "ACTIVE",
                        })
                      }
                    >
                      {m.status === "ACTIVE" ? "Suspend" : "Activate"}
                    </Button>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Add Staff / Member</CardTitle>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={(e: FormEvent) => {
                  e.preventDefault();
                  createMemberMutation.mutate();
                }}
                className="space-y-3"
              >
                <Input placeholder="Full name" required value={newMemberName} onChange={(e) => setNewMemberName(e.target.value)} />
                <Input type="email" placeholder="Email" required value={newMemberEmail} onChange={(e) => setNewMemberEmail(e.target.value)} />
                <Input type="password" placeholder="Temporary password" required minLength={8} value={newMemberPassword} onChange={(e) => setNewMemberPassword(e.target.value)} />
                <Select value={newMemberRole} onChange={(e) => setNewMemberRole(e.target.value as UserRole)}>
                  <option value="STAFF">STAFF</option>
                  <option value="USER">USER</option>
                  <option value="ORGANIZATION_ADMIN">ORGANIZATION_ADMIN</option>
                </Select>
                <Button type="submit" className="w-full" disabled={createMemberMutation.isPending}>
                  Create Member
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      )}

      <Dialog open={Boolean(reviewingClaim)} onClose={() => setReviewingClaim(null)} title="Claim Verification Decision">
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            setActionError(null);
            reviewClaimMutation.mutate();
          }}
          className="space-y-4"
        >
          {actionError && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{actionError}</div>
          )}
          <div>
            <Label>Decision</Label>
            <Select
              value={claimDecision}
              onChange={(e) => setClaimDecision(e.target.value as "APPROVE" | "REJECT" | "REQUEST_MORE_INFO")}
            >
              <option value="APPROVE">Approve Claim</option>
              <option value="REQUEST_MORE_INFO">Request More Information</option>
              <option value="REJECT">Reject Claim</option>
            </Select>
          </div>
          <div>
            <Label>Reviewer Notes</Label>
            <Textarea value={reviewerNotes} onChange={(e) => setReviewerNotes(e.target.value)} />
          </div>
          {claimDecision === "REJECT" && (
            <div>
              <Label>Rejection Reason (Required)</Label>
              <Textarea required value={rejectionReason} onChange={(e) => setRejectionReason(e.target.value)} />
            </div>
          )}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setReviewingClaim(null)}>
              Cancel
            </Button>
            <Button type="submit" disabled={reviewClaimMutation.isPending}>
              Record Decision
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
