import { useQuery } from "@tanstack/react-query";
import { Activity, Cpu } from "lucide-react";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiRequest } from "@/lib/api";
import type { AgentRun } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

export function AgentMonitoringPage() {
  const { data: modelStatus } = useQuery({
    queryKey: ["ai-models-status"],
    queryFn: () =>
      apiRequest<{
        initialized: boolean;
        device: string;
        device_info: Record<string, unknown>;
        models: Record<string, { model_name: string; loaded: boolean; error?: string | null; version?: string }>;
      }>("/admin/ai/models/status"),
    refetchInterval: 15000,
  });

  const { data: workflows, isLoading } = useQuery({
    queryKey: ["ai-workflows"],
    queryFn: () => apiRequest<AgentRun[]>("/admin/ai/workflows?limit=40"),
    refetchInterval: 10000,
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">AI &amp; LangGraph Workflow Monitoring</h1>
        <p className="text-sm text-slate-500">
          Real execution traces from Celery workers and LangGraph nodes stored in PostgreSQL.
        </p>
      </div>

      {modelStatus && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-indigo-600" />
              <CardTitle>Worker Runtime &amp; Pretrained Model Status</CardTitle>
            </div>
            <CardDescription>
              Active Device: <strong>{String(modelStatus.device_info?.device_name || modelStatus.device)}</strong>
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(modelStatus.models).map(([key, info]) => (
              <div key={key} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex items-center justify-between font-semibold uppercase text-slate-700">
                  <span>{key}</span>
                  <Badge variant={info.loaded ? "success" : "neutral"}>
                    {info.loaded ? "Loaded" : "Standby / Worker"}
                  </Badge>
                </div>
                <div className="mt-1 truncate text-slate-600">{info.model_name}</div>
                {info.error && <div className="mt-1 text-red-600">{info.error}</div>}
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {isLoading ? (
        <div className="text-sm text-slate-500">Loading workflow executions...</div>
      ) : !workflows || workflows.length === 0 ? (
        <Card>
          <CardContent className="p-8 text-center text-sm text-slate-500">
            No workflow runs recorded yet.
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {workflows.map((run) => (
            <Card key={run.id}>
              <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <Activity className="h-4 w-4 text-indigo-600" />
                    <CardTitle className="font-mono text-sm">{run.workflow_id}</CardTitle>
                    <Badge variant={statusBadgeVariant(run.workflow_status)}>{run.workflow_status}</Badge>
                  </div>
                  <CardDescription>
                    Report: {run.report_number || run.report_id || "—"} • Started: {formatDateTime(run.started_at)} •
                    Completed: {formatDateTime(run.completed_at)} • Retries: {run.retry_count}
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                {run.error_message && (
                  <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                    {run.error_message}
                  </div>
                )}
                {Object.keys(run.model_versions || {}).length > 0 && (
                  <div className="text-xs text-slate-500">
                    Models: <span className="font-mono">{JSON.stringify(run.model_versions)}</span>
                  </div>
                )}
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                  {run.events.map((ev) => (
                    <div key={ev.id} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs">
                      <div className="flex items-center justify-between font-semibold text-slate-800">
                        <span>{ev.node_name}</span>
                        <Badge variant={statusBadgeVariant(ev.execution_status)}>{ev.execution_status}</Badge>
                      </div>
                      <div className="mt-1 text-slate-500">Duration: {ev.duration_ms} ms</div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
