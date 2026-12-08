import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCircle2, ClipboardList, FilePlus2, MapPin, PackageSearch, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/form";
import { useAuth } from "@/features/auth/AuthContext";
import { apiRequest } from "@/lib/api";
import type { Organization } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

interface UserDashboardResponse {
  user_location: string | null;
  nearest_lost_items: {
    id: string;
    report_number: string;
    item_name: string;
    category: string;
    location: string;
    status: string;
    proximity_score: number;
    event_datetime: string;
  }[];
  metrics: {
    total_lost_reports: number;
    total_found_reports: number;
    potential_matches: number;
    pending_claims: number;
    recovered_items: number;
  };
  recent_activity: {
    id: string;
    report_number: string;
    item_name: string;
    report_type: string;
    status: string;
    updated_at: string;
  }[];
  recent_notifications: {
    id: string;
    title: string;
    message: string;
    notification_type: string;
    read_at: string | null;
    created_at: string;
  }[];
}

export function DashboardPage() {
  const { user, refreshUser } = useAuth();
  const qc = useQueryClient();

  const { data, isLoading, error } = useQuery({
    queryKey: ["user-dashboard"],
    queryFn: () => apiRequest<UserDashboardResponse>("/dashboard/user"),
  });

  const { data: org } = useQuery({
    queryKey: ["my-org", user?.organization_id],
    queryFn: () => apiRequest<Organization>(`/organizations/${user!.organization_id}`),
    enabled: Boolean(user?.organization_id),
  });

  const updateLocationMutation = useMutation({
    mutationFn: (location: string) =>
      apiRequest("/auth/me", {
        method: "PUT",
        body: JSON.stringify({ location }),
      }),
    onSuccess: async () => {
      await refreshUser();
      qc.invalidateQueries({ queryKey: ["user-dashboard"] });
      qc.invalidateQueries({ queryKey: ["reports-explore"] });
    },
  });

  if (isLoading) return <div className="text-sm text-slate-500">Loading dashboard metrics...</div>;
  if (error || !data) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        Failed to load dashboard data.
      </div>
    );
  }

  const statCards = [
    {
      label: "Lost Reports",
      value: data.metrics.total_lost_reports,
      icon: PackageSearch,
      tone: "text-slate-900",
      iconBg: "bg-slate-100 text-slate-600",
    },
    {
      label: "Found Reports",
      value: data.metrics.total_found_reports,
      icon: ClipboardList,
      tone: "text-slate-900",
      iconBg: "bg-slate-100 text-slate-600",
    },
    {
      label: "Potential AI Matches",
      value: data.metrics.potential_matches,
      icon: Sparkles,
      tone: "text-indigo-700",
      iconBg: "bg-indigo-50 text-indigo-600",
    },
    {
      label: "Pending Claims",
      value: data.metrics.pending_claims,
      icon: Bell,
      tone: "text-amber-700",
      iconBg: "bg-amber-50 text-amber-600",
    },
    {
      label: "Recovered Items",
      value: data.metrics.recovered_items,
      icon: CheckCircle2,
      tone: "text-emerald-700",
      iconBg: "bg-emerald-50 text-emerald-600",
    },
  ];

  const activeLocation = data.user_location || user?.location || "";

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Your Recovery Workspace</h1>
          <p className="text-sm text-slate-500">
            Showing lost items near your area, your AI-generated match candidates, and claim progress.
          </p>
        </div>
        <div className="flex gap-3">
          <Link to="/submit/lost">
            <Button>
              <FilePlus2 className="h-4 w-4" /> Report Lost Item
            </Button>
          </Link>
          <Link to="/submit/found">
            <Button variant="outline">Report Found Item</Button>
          </Link>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {statCards.map((s) => {
          const Icon = s.icon;
          return (
            <Card key={s.label} className="border-slate-200/90">
              <CardContent className="p-5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium uppercase tracking-wider text-slate-500">{s.label}</span>
                  <div className={`flex h-8 w-8 items-center justify-center rounded-lg ${s.iconBg}`}>
                    <Icon className="h-4 w-4" />
                  </div>
                </div>
                <div className={`mt-3 text-3xl font-bold tracking-tight ${s.tone}`}>{s.value}</div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <MapPin className="h-4 w-4 text-indigo-600" />
              <CardTitle>Lost Items Nearest Your Location</CardTitle>
            </div>
            <CardDescription>
              {activeLocation
                ? `Filtered to items near ${activeLocation} (not showing distant zones).`
                : "Select your current location to view lost items reported near you."}
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            {org && org.predefined_locations.length > 0 && (
              <Select
                className="h-9 w-64 text-xs"
                value={activeLocation}
                onChange={(e) => {
                  if (e.target.value) updateLocationMutation.mutate(e.target.value);
                }}
              >
                <option value="">-- Choose your area --</option>
                {activeLocation && !org.predefined_locations.some((loc) => loc.name === activeLocation) && (
                  <option value={activeLocation}>{activeLocation}</option>
                )}
                {org.predefined_locations.map((loc) => (
                  <option key={loc.name} value={loc.name}>
                    {loc.name} {loc.zone ? `(${loc.zone})` : ""}
                  </option>
                ))}
              </Select>
            )}
            <Link to="/explore">
              <Button size="sm" variant="outline">Explore Nearby</Button>
            </Link>
          </div>
        </CardHeader>
        <CardContent>
          {!activeLocation ? (
            <p className="text-sm text-slate-500">
              Choose your primary location above or in Profile Settings so we can show lost items nearest to you.
            </p>
          ) : data.nearest_lost_items.length === 0 ? (
            <p className="text-sm text-slate-500">
              No active lost items reported near <strong>{activeLocation}</strong> right now.
            </p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {data.nearest_lost_items.map((item) => (
                <Link
                  key={item.id}
                  to={`/reports/${item.id}`}
                  className="rounded-lg border border-slate-200 p-3.5 hover:border-indigo-300 hover:bg-slate-50"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[11px] text-slate-400">{item.report_number}</span>
                    <Badge variant={statusBadgeVariant(item.status)}>{item.status}</Badge>
                  </div>
                  <div className="mt-1.5 font-semibold text-slate-900">{item.item_name}</div>
                  <div className="mt-1 text-xs text-slate-600">{item.category}</div>
                  <div className="mt-2 flex items-center gap-1 text-xs text-indigo-700">
                    <MapPin className="h-3.5 w-3.5" /> {item.location}
                  </div>
                </Link>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Your Recent Submissions</CardTitle>
            <CardDescription>Latest status updates across your reports</CardDescription>
          </CardHeader>
          <CardContent>
            {data.recent_activity.length === 0 ? (
              <p className="text-sm text-slate-500">No reports submitted yet.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {data.recent_activity.map((item) => (
                  <Link
                    key={item.id}
                    to={`/reports/${item.id}`}
                    className="flex items-center justify-between rounded-lg px-2 py-3 hover:bg-slate-50"
                  >
                    <div>
                      <div className="text-sm font-medium text-slate-900">{item.item_name}</div>
                      <div className="text-xs text-slate-500">
                        {item.report_number} • {item.report_type} • {formatDateTime(item.updated_at)}
                      </div>
                    </div>
                    <Badge variant={statusBadgeVariant(item.status)}>{item.status}</Badge>
                  </Link>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent Notifications</CardTitle>
            <CardDescription>Real-time alerts on matches, claims, and handovers</CardDescription>
          </CardHeader>
          <CardContent>
            {data.recent_notifications.length === 0 ? (
              <p className="text-sm text-slate-500">No notifications yet.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {data.recent_notifications.map((n) => (
                  <div key={n.id} className="py-3">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-medium text-slate-900">{n.title}</span>
                      {!n.read_at && <Badge variant="indigo">New</Badge>}
                    </div>
                    <p className="mt-1 text-xs text-slate-600">{n.message}</p>
                    <div className="mt-1 text-[11px] text-slate-400">{formatDateTime(n.created_at)}</div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
