import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { AuthProvider, ProtectedRoute } from "@/features/auth/AuthContext";
import { AgentMonitoringPage } from "@/pages/AgentMonitoringPage";
import { ForgotPasswordPage, LoginPage, RegisterPage } from "@/pages/AuthPages";
import { ClaimsPage } from "@/pages/ClaimsPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { ExploreReportsPage } from "@/pages/ExploreReportsPage";
import { LandingPage } from "@/pages/LandingPage";
import { MatchesPage } from "@/pages/MatchesPage";
import { NotificationsPage } from "@/pages/NotificationsPage";
import { OrgAdminPage } from "@/pages/OrgAdminPage";
import { ProfilePage } from "@/pages/ProfilePage";
import { PublicSearchPage } from "@/pages/PublicSearchPage";
import { ReportDetailPage } from "@/pages/ReportDetailPage";
import { SubmitReportPage } from "@/pages/SubmitReportPage";
import { SuperAdminPage } from "@/pages/SuperAdminPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 10_000,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/search" element={<PublicSearchPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />

            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <AppShell>
                    <DashboardPage />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/explore"
              element={
                <ProtectedRoute>
                  <AppShell>
                    <ExploreReportsPage />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/submit/lost"
              element={
                <ProtectedRoute>
                  <AppShell>
                    <SubmitReportPage key="lost" mode="LOST" />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/submit/found"
              element={
                <ProtectedRoute>
                  <AppShell>
                    <SubmitReportPage key="found" mode="FOUND" />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/reports/:id"
              element={
                <ProtectedRoute>
                  <AppShell>
                    <ReportDetailPage />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/matches"
              element={
                <ProtectedRoute>
                  <AppShell>
                    <MatchesPage />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/claims"
              element={
                <ProtectedRoute>
                  <AppShell>
                    <ClaimsPage />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/notifications"
              element={
                <ProtectedRoute>
                  <AppShell>
                    <NotificationsPage />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/profile"
              element={
                <ProtectedRoute>
                  <AppShell>
                    <ProfilePage />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin/organization"
              element={
                <ProtectedRoute allowedRoles={["ORGANIZATION_ADMIN", "STAFF", "SUPER_ADMIN"]}>
                  <AppShell>
                    <OrgAdminPage />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin/ai-monitoring"
              element={
                <ProtectedRoute allowedRoles={["ORGANIZATION_ADMIN", "STAFF", "SUPER_ADMIN"]}>
                  <AppShell>
                    <AgentMonitoringPage />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin/super"
              element={
                <ProtectedRoute allowedRoles={["SUPER_ADMIN"]}>
                  <AppShell>
                    <SuperAdminPage />
                  </AppShell>
                </ProtectedRoute>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
