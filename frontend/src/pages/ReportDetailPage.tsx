import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar, MapPin, RefreshCw, Sparkles, Tag } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthContext";
import { apiRequest } from "@/lib/api";
import type { Match, Report } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

export function ReportDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const qc = useQueryClient();

  const { data: report, isLoading, error } = useQuery({
    queryKey: ["report", id],
    queryFn: () => apiRequest<Report>(`/reports/${id}`),
    enabled: Boolean(id),
  });

  const canSeeMatches =
    Boolean(report) &&
    (user?.id === report?.user_id ||
      user?.role === "ORGANIZATION_ADMIN" ||
      user?.role === "STAFF" ||
      user?.role === "SUPER_ADMIN");

  const { data: matches } = useQuery({
    queryKey: ["report-matches", id],
    queryFn: () => apiRequest<Match[]>(`/reports/${id}/matches`),
    enabled: canSeeMatches,
  });

  const { data: procStatus } = useQuery({
    queryKey: ["report-proc", id],
    queryFn: () =>
      apiRequest<{
        report_status: string;
        workflow_id: string | null;
        workflow_status: string | null;
        processing_error: string | null;
        events: { node_name: string; execution_status: string; duration_ms: number }[];
      }>(`/reports/${id}/processing-status`),
    enabled: Boolean(id),
  });

  const refreshMutation = useMutation({
    mutationFn: () => apiRequest(`/reports/${id}/matches/refresh`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["report", id] });
      qc.invalidateQueries({ queryKey: ["report-proc", id] });
      qc.invalidateQueries({ queryKey: ["report-matches", id] });
    },
  });

  if (isLoading) return <div className="text-sm text-slate-500">Loading report details...</div>;
  if (error || !report) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        Report not found or access denied.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2">
            <Badge variant={report.report_type === "LOST" ? "danger" : "indigo"}>{report.report_type}</Badge>
            <Badge variant={statusBadgeVariant(report.status)}>{report.status}</Badge>
            <span className="font-mono text-xs text-slate-500">{report.report_number}</span>
          </div>
          <h1 className="mt-2 text-2xl font-bold text-slate-900">{report.item_name}</h1>
        </div>
        {canSeeMatches && (
          <Button variant="outline" onClick={() => refreshMutation.mutate()} disabled={refreshMutation.isPending}>
            <RefreshCw className="h-4 w-4" />
            {refreshMutation.isPending ? "Reprocessing..." : "Refresh AI Matching"}
          </Button>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Item Details</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-sm leading-relaxed text-slate-700">{report.description}</p>
            <div className="grid gap-3 rounded-lg border border-slate-100 bg-slate-50 p-4 text-sm sm:grid-cols-2">
              <div className="flex items-center gap-2 text-slate-700">
                <Tag className="h-4 w-4 text-slate-400" /> Category: <strong>{report.category}</strong>
              </div>
              <div className="flex items-center gap-2 text-slate-700">
                <MapPin className="h-4 w-4 text-slate-400" /> Location: <strong>{report.location}</strong>
              </div>
              <div className="flex items-center gap-2 text-slate-700">
                <Calendar className="h-4 w-4 text-slate-400" /> Event Date: <strong>{formatDateTime(report.event_datetime)}</strong>
              </div>
              <div>
                Brand / Color: <strong>{[report.brand, report.color].filter(Boolean).join(" / ") || "Not specified"}</strong>
              </div>
            </div>

            {report.private_verification_description && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm">
                <div className="font-semibold text-amber-900">Private Verification Attributes (Authorized View Only)</div>
                <p className="mt-1 text-amber-800">{report.private_verification_description}</p>
              </div>
            )}

            {report.images.length > 0 && (
              <div>
                <h4 className="mb-2 text-sm font-semibold text-slate-900">Uploaded Photographs</h4>
                <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3">
                  {report.images.map((img) => (
                    <div key={img.id} className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                      <img src={img.url} alt={report.item_name} className="h-40 w-full object-cover" />
                      <div className="space-y-1 p-2.5 text-xs">
                        <Badge variant={statusBadgeVariant(img.processing_status)}>{img.processing_status}</Badge>
                        {img.detected_objects.length > 0 && (
                          <div className="text-slate-600">YOLO: {img.detected_objects.join(", ")}</div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>AI Workflow Status</CardTitle>
            <CardDescription>{procStatus?.workflow_id || "Pending queue"}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex items-center justify-between text-sm">
              <span className="text-slate-500">Status</span>
              <Badge variant={statusBadgeVariant(procStatus?.workflow_status || report.status)}>
                {procStatus?.workflow_status || report.status}
              </Badge>
            </div>
            {procStatus?.processing_error && (
              <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                {procStatus.processing_error}
              </div>
            )}
            <div className="space-y-2 pt-2">
              {(procStatus?.events || []).map((ev, i) => (
                <div key={i} className="flex items-center justify-between rounded-md bg-slate-50 px-3 py-2 text-xs">
                  <span className="font-medium text-slate-800">{ev.node_name}</span>
                  <span className="text-slate-500">
                    {ev.execution_status} ({ev.duration_ms}ms)
                  </span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      {canSeeMatches && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-indigo-600" />
              <CardTitle>Related AI Candidate Matches ({matches?.length ?? 0})</CardTitle>
            </div>
            <CardDescription>
              Similarity scores are ranking signals only and do not establish legal ownership.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {!matches || matches.length === 0 ? (
              <p className="text-sm text-slate-500">No candidate matches scored above threshold yet.</p>
            ) : (
              <div className="space-y-3">
                {matches.map((m) => (
                  <div key={m.id} className="flex flex-col justify-between gap-3 rounded-lg border border-slate-200 p-4 sm:flex-row sm:items-center">
                    <div>
                      <div className="flex items-center gap-2">
                        <Badge variant={statusBadgeVariant(m.confidence_tier)}>{m.confidence_tier} CANDIDATE</Badge>
                        <span className="text-sm font-semibold text-slate-900">{m.final_score.toFixed(1)}% Overall</span>
                      </div>
                      <p className="mt-1 text-xs text-slate-600">
                        {(m.explanation?.reasons || []).join(" • ")}
                      </p>
                    </div>
                    <Link to="/matches">
                      <Button size="sm" variant="outline">Review &amp; Claim</Button>
                    </Link>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
