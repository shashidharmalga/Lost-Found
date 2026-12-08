import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Bell,
  Building2,
  ClipboardCheck,
  FilePlus2,
  FolderSearch,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Search,
  ShieldCheck,
  Sparkles,
  UserCircle2,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/AuthContext";
import { apiRequest } from "@/lib/api";
import type { NotificationItem } from "@/lib/types";
import { cn } from "@/lib/utils";

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  badge?: number;
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const { data: unreadNotifications } = useQuery({
    queryKey: ["notifications-unread"],
    queryFn: () => apiRequest<NotificationItem[]>("/notifications?unread_only=true"),
    enabled: Boolean(user),
    refetchInterval: 30000,
  });

  const unreadCount = unreadNotifications?.length ?? 0;

  const isOrgAdmin =
    user?.role === "ORGANIZATION_ADMIN" || user?.role === "STAFF" || user?.role === "SUPER_ADMIN";
  const isSuperAdmin = user?.role === "SUPER_ADMIN";

  const sections: { title: string; items: NavItem[] }[] = [
    {
      title: "Overview",
      items: [
        { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
        { to: "/explore", label: "Nearby Lost Items", icon: FolderSearch },
        { to: "/search", label: "Public Directory", icon: Search },
      ],
    },
    {
      title: "Reports & Matching",
      items: [
        { to: "/submit/lost", label: "Report Lost Item", icon: FilePlus2 },
        { to: "/submit/found", label: "Report Found Item", icon: FilePlus2 },
        { to: "/matches", label: "AI Matches", icon: Sparkles },
        { to: "/claims", label: "My Claims", icon: ClipboardCheck },
      ],
    },
    {
      title: "Account",
      items: [
        { to: "/notifications", label: "Notifications", icon: Bell, badge: unreadCount },
        { to: "/profile", label: "Profile & Settings", icon: UserCircle2 },
      ],
    },
  ];

  if (isOrgAdmin) {
    sections.push({
      title: "Administration",
      items: [
        { to: "/admin/organization", label: "Admin Console", icon: ShieldCheck },
        { to: "/admin/ai-monitoring", label: "Agent Monitoring", icon: Activity },
        ...(isSuperAdmin ? [{ to: "/admin/super", label: "Platform Admin", icon: Building2 }] : []),
      ],
    });
  }

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const initials = (user?.name || "U")
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-200 bg-white lg:flex">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-200 px-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-xs font-bold text-white">
            RG
          </div>
          <div>
            <div className="text-sm font-semibold text-slate-900">RecoverGrid</div>
            <div className="text-[11px] text-slate-500">AI Lost &amp; Found</div>
          </div>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
          {sections.map((section) => (
            <div key={section.title}>
              <div className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                {section.title}
              </div>
              <div className="mt-1.5 space-y-0.5">
                {section.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      className={({ isActive }) =>
                        cn(
                          "flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                          isActive
                            ? "bg-indigo-50 text-indigo-700"
                            : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                        )
                      }
                    >
                      <span className="flex items-center gap-2.5">
                        <Icon className="h-4 w-4" />
                        {item.label}
                      </span>
                      {item.badge ? (
                        <span className="rounded-full bg-indigo-600 px-2 py-0.5 text-[11px] font-semibold text-white">
                          {item.badge}
                        </span>
                      ) : null}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-slate-200 p-4">
          <div className="mb-3 flex items-center gap-2.5">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-900 text-xs font-semibold text-white">
              {initials}
            </div>
            <div className="min-w-0">
              <div className="truncate text-sm font-medium text-slate-900">{user?.name}</div>
              <div className="truncate text-xs text-slate-500">{user?.email}</div>
            </div>
          </div>
          <Button variant="outline" size="sm" className="w-full" onClick={handleLogout}>
            <LogOut className="h-4 w-4" />
            Sign Out
          </Button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur-xs lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
              onClick={() => setMobileOpen(!mobileOpen)}
              aria-label="Toggle navigation"
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <div className="hidden items-center gap-2 text-xs text-slate-500 sm:flex">
              <MapPin className="h-3.5 w-3.5 text-indigo-600" />
              <span className="font-medium text-slate-700">{user?.location || "Area not set"}</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Badge variant="indigo">{user?.role.replace("_", " ")}</Badge>
            <Link
              to="/notifications"
              className="relative rounded-lg p-2 text-slate-600 hover:bg-slate-100"
              aria-label="Notifications"
            >
              <Bell className="h-5 w-5" />
              {unreadCount > 0 && (
                <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-indigo-600" />
              )}
            </Link>
            <Link to="/profile" className="hidden text-sm font-medium text-slate-800 hover:text-indigo-600 sm:block">
              {user?.name}
            </Link>
          </div>
        </header>

        {mobileOpen && (
          <div className="border-b border-slate-200 bg-white p-3 lg:hidden">
            <nav className="grid grid-cols-1 gap-1">
              {sections.flatMap((s) => s.items).map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      cn(
                        "flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium",
                        isActive ? "bg-indigo-50 text-indigo-700" : "text-slate-700 hover:bg-slate-100"
                      )
                    }
                  >
                    <span className="flex items-center gap-2.5">
                      <Icon className="h-4 w-4" />
                      {item.label}
                    </span>
                    {item.badge ? <Badge variant="indigo">{item.badge}</Badge> : null}
                  </NavLink>
                );
              })}
              <Button variant="outline" size="sm" className="mt-2" onClick={handleLogout}>
                <LogOut className="h-4 w-4" /> Sign Out
              </Button>
            </nav>
          </div>
        )}

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 md:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
