import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/form";
import { apiRequest } from "@/lib/api";

interface SuperAdminDash {
  metrics: Record<string, number>;
  organization_stats: {
    id: string;
    name: string;
    slug: string;
    organization_type: string;
    status: "ACTIVE" | "SUSPENDED" | "ARCHIVED";
    reports_count: number;
    users_count: number;
  }[];
  security_events: {
    id: string;
    action: string;
    entity_type: string;
    created_at: string;
  }[];
}

export function SuperAdminPage() {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [orgType, setOrgType] = useState("UNIVERSITY");
  const [contactEmail, setContactEmail] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["super-admin-dashboard"],
    queryFn: () => apiRequest<SuperAdminDash>("/dashboard/super-admin"),
  });

  const createOrg = useMutation({
    mutationFn: () =>
      apiRequest("/organizations", {
        method: "POST",
        body: JSON.stringify({
          name,
          slug,
          organization_type: orgType,
          contact_email: contactEmail,
          invite_code: inviteCode || undefined,
        }),
      }),
    onSuccess: () => {
      setName("");
      setSlug("");
      setContactEmail("");
      setInviteCode("");
      qc.invalidateQueries({ queryKey: ["super-admin-dashboard"] });
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : "Failed to create organization"),
  });

  const toggleStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiRequest(`/organizations/${id}`, { method: "PUT", body: JSON.stringify({ status }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["super-admin-dashboard"] }),
  });

  if (isLoading) return <div className="text-sm text-slate-500">Loading platform metrics...</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Super Administrator Console</h1>
        <p className="text-sm text-slate-500">
          Aggregate multi-organization telemetry, tenant provisioning, and security audit visibility.
        </p>
      </div>

      {data && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Object.entries(data.metrics).map(([k, v]) => (
            <Card key={k}>
              <CardContent className="p-5">
                <div className="text-xs font-medium uppercase text-slate-500">{k.replaceAll("_", " ")}</div>
                <div className="mt-2 text-2xl font-bold text-slate-900">{v}</div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Organizations</CardTitle>
            <CardDescription>Manage active tenants and monitor per-org scale</CardDescription>
          </CardHeader>
          <CardContent className="divide-y divide-slate-100">
            {(data?.organization_stats || []).map((org) => (
              <div key={org.id} className="flex flex-col justify-between gap-2 py-3 sm:flex-row sm:items-center">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-slate-900">{org.name}</span>
                    <Badge variant={statusBadgeVariant(org.status)}>{org.status}</Badge>
                  </div>
                  <div className="text-xs text-slate-500">
                    {org.slug} • {org.organization_type} • {org.users_count} users • {org.reports_count} reports
                  </div>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    toggleStatus.mutate({
                      id: org.id,
                      status: org.status === "ACTIVE" ? "SUSPENDED" : "ACTIVE",
                    })
                  }
                >
                  {org.status === "ACTIVE" ? "Suspend Org" : "Reactivate Org"}
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Create Organization</CardTitle>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e: FormEvent) => {
                e.preventDefault();
                setErrorMsg(null);
                createOrg.mutate();
              }}
              className="space-y-3"
            >
              {errorMsg && (
                <div className="rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-700">{errorMsg}</div>
              )}
              <div>
                <Label>Name</Label>
                <Input required value={name} onChange={(e) => setName(e.target.value)} />
              </div>
              <div>
                <Label>Slug</Label>
                <Input required placeholder="westside-mall" value={slug} onChange={(e) => setSlug(e.target.value)} />
              </div>
              <div>
                <Label>Type</Label>
                <Select value={orgType} onChange={(e) => setOrgType(e.target.value)}>
                  <option value="UNIVERSITY">UNIVERSITY</option>
                  <option value="COLLEGE">COLLEGE</option>
                  <option value="OFFICE">OFFICE</option>
                  <option value="AIRPORT">AIRPORT</option>
                  <option value="RAILWAY_STATION">RAILWAY_STATION</option>
                  <option value="SHOPPING_MALL">SHOPPING_MALL</option>
                  <option value="PUBLIC_VENUE">PUBLIC_VENUE</option>
                  <option value="EVENT">EVENT</option>
                </Select>
              </div>
              <div>
                <Label>Contact Email</Label>
                <Input type="email" required value={contactEmail} onChange={(e) => setContactEmail(e.target.value)} />
              </div>
              <div>
                <Label>Invite Code (Optional)</Label>
                <Input value={inviteCode} onChange={(e) => setInviteCode(e.target.value)} />
              </div>
              <Button type="submit" className="w-full" disabled={createOrg.isPending}>
                Provision Organization
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
