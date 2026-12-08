import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { LocationDetectorInput } from "@/components/LocationDetectorInput";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/form";
import { useAuth } from "@/features/auth/AuthContext";
import { apiRequest } from "@/lib/api";
import type { Claim, Organization, Report } from "@/lib/types";

export function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const qc = useQueryClient();
  const [name, setName] = useState(user?.name || "");
  const [location, setLocation] = useState(user?.location || "");
  const [inApp, setInApp] = useState(user?.notification_preferences?.in_app ?? true);
  const [emailPref, setEmailPref] = useState(user?.notification_preferences?.email ?? true);
  const [profileMsg, setProfileMsg] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      setName(user.name);
      setLocation(user.location || "");
    }
  }, [user]);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [pwdMsg, setPwdMsg] = useState<string | null>(null);
  const [pwdErr, setPwdErr] = useState<string | null>(null);

  const { data: org } = useQuery({
    queryKey: ["my-org-profile", user?.organization_id],
    queryFn: () => apiRequest<Organization>(`/organizations/${user!.organization_id}`),
    enabled: Boolean(user?.organization_id),
  });
  const { data: myReports } = useQuery({
    queryKey: ["my-reports"],
    queryFn: () => apiRequest<{ items: Report[] }>("/reports/my"),
  });
  const { data: myClaims } = useQuery({
    queryKey: ["my-claims-profile"],
    queryFn: () => apiRequest<{ items: Claim[] }>("/claims/my"),
  });

  const updateProfile = useMutation({
    mutationFn: () =>
      apiRequest("/auth/me", {
        method: "PUT",
        body: JSON.stringify({
          name,
          location,
          notification_preferences: { in_app: inApp, email: emailPref },
        }),
      }),
    onSuccess: async () => {
      await refreshUser();
      qc.invalidateQueries({ queryKey: ["user-dashboard"] });
      qc.invalidateQueries({ queryKey: ["reports-explore"] });
      setProfileMsg("Profile preferences saved.");
    },
  });

  const handlePasswordChange = async (e: FormEvent) => {
    e.preventDefault();
    setPwdMsg(null);
    setPwdErr(null);
    try {
      await apiRequest("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      setPwdMsg("Password changed successfully.");
      setCurrentPassword("");
      setNewPassword("");
    } catch (err) {
      setPwdErr(err instanceof Error ? err.message : "Password change failed");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Profile &amp; Account Settings</h1>
        <p className="text-sm text-slate-500">Manage your identity, organization membership, and notification preferences.</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Profile Information</CardTitle>
            <CardDescription>
              Organization: <strong>{user?.organization_name || "Platform"}</strong> • Role:{" "}
              <strong>{user?.role}</strong>
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {profileMsg && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-2.5 text-sm text-emerald-700">
                {profileMsg}
              </div>
            )}
            <div>
              <Label>Full Name</Label>
              <Input value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div>
              <Label>Email Address</Label>
              <Input value={user?.email || ""} disabled />
            </div>
            <div>
              <Label htmlFor="profile-location">Your Primary Location</Label>
              <LocationDetectorInput
                id="profile-location"
                value={location}
                onChange={setLocation}
                presets={org?.predefined_locations || []}
              />
            </div>
            <div className="space-y-2 pt-1 text-sm">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={inApp} onChange={(e) => setInApp(e.target.checked)} />
                In-app match &amp; claim notifications
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={emailPref} onChange={(e) => setEmailPref(e.target.checked)} />
                Email alerts (when SMTP is configured)
              </label>
            </div>
            <Button onClick={() => updateProfile.mutate()} disabled={updateProfile.isPending}>
              Save Profile Settings
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Change Password</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handlePasswordChange} className="space-y-4">
              {pwdMsg && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-2.5 text-sm text-emerald-700">
                  {pwdMsg}
                </div>
              )}
              {pwdErr && (
                <div className="rounded-lg border border-red-200 bg-red-50 p-2.5 text-sm text-red-700">
                  {pwdErr}
                </div>
              )}
              <div>
                <Label>Current Password</Label>
                <Input type="password" required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
              </div>
              <div>
                <Label>New Password (min 8 chars)</Label>
                <Input type="password" required minLength={8} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
              </div>
              <Button type="submit" variant="outline">
                Update Password
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Your Submitted Reports ({myReports?.items.length ?? 0})</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {(myReports?.items || []).slice(0, 6).map((r) => (
              <Link key={r.id} to={`/reports/${r.id}`} className="flex items-center justify-between rounded-lg p-2 hover:bg-slate-50">
                <span className="text-sm font-medium text-slate-800">{r.report_number} — {r.item_name}</span>
                <Badge variant={statusBadgeVariant(r.status)}>{r.status}</Badge>
              </Link>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Your Claims ({myClaims?.items.length ?? 0})</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {(myClaims?.items || []).slice(0, 6).map((c) => (
              <Link key={c.id} to="/claims" className="flex items-center justify-between rounded-lg p-2 hover:bg-slate-50">
                <span className="text-sm text-slate-700 truncate max-w-xs">{c.explanation}</span>
                <Badge variant={statusBadgeVariant(c.status)}>{c.status}</Badge>
              </Link>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
