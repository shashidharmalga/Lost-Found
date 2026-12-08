import { useQuery } from "@tanstack/react-query";
import { Calendar, MapPin, Search } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form";
import { useAuth } from "@/features/auth/AuthContext";
import { apiRequest } from "@/lib/api";
import type { Organization, Report } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

interface PaginatedReports {
  items: Report[];
  total: number;
  page: number;
  page_size: number;
}

export function ExploreReportsPage() {
  const { user } = useAuth();
  const isRegularUser = user?.role === "USER";
  const [params] = useSearchParams();
  const [search, setSearch] = useState(params.get("search") || "");
  const [reportType, setReportType] = useState(isRegularUser ? "LOST" : "");
  const [category, setCategory] = useState("");
  const [nearLocation, setNearLocation] = useState(user?.location || "");
  const [nearestOnly, setNearestOnly] = useState(isRegularUser);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sortBy, setSortBy] = useState("newest");
  const [page, setPage] = useState(1);

  const { data: org } = useQuery({
    queryKey: ["my-org", user?.organization_id],
    queryFn: () => apiRequest<Organization>(`/organizations/${user!.organization_id}`),
    enabled: Boolean(user?.organization_id),
  });

  const queryString = new URLSearchParams({
    page: String(page),
    page_size: "12",
    sort_by: sortBy,
    nearest_only: String(nearestOnly),
    ...(nearestOnly && nearLocation ? { near_location: nearLocation } : {}),
    ...(search ? { search } : {}),
    ...(reportType ? { report_type: reportType } : {}),
    ...(category ? { category } : {}),
    ...(dateFrom ? { date_from: new Date(dateFrom).toISOString() } : {}),
    ...(dateTo ? { date_to: new Date(dateTo).toISOString() } : {}),
  }).toString();

  const { data, isLoading } = useQuery({
    queryKey: ["reports-explore", queryString],
    queryFn: () => apiRequest<PaginatedReports>(`/reports?${queryString}`),
  });

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {nearestOnly ? "Nearest Location Lost Items" : "Explore Reports"}
          </h1>
          <p className="text-sm text-slate-500">
            {nearestOnly
              ? `Showing lost items nearest to ${nearLocation || "your profile location"}.`
              : "Public-safe view of reports. Private verification details are never shown."}
          </p>
        </div>
        <div className="flex gap-2">
          <Button
            size="sm"
            variant={nearestOnly ? "default" : "outline"}
            onClick={() => {
              setNearestOnly(true);
              setReportType("LOST");
              setPage(1);
            }}
          >
            <MapPin className="h-3.5 w-3.5" /> Nearest Lost Items
          </Button>
          <Button
            size="sm"
            variant={!nearestOnly ? "default" : "outline"}
            onClick={() => {
              setNearestOnly(false);
              setPage(1);
            }}
          >
            Show All Reports
          </Button>
        </div>
      </div>

      <Card>
        <CardContent className="grid gap-3 p-4 md:grid-cols-3 lg:grid-cols-6">
          <div className="relative md:col-span-2">
            <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <Input
              placeholder="Search item name, description, brand..."
              className="pl-9"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <Select
            value={reportType}
            onChange={(e) => {
              setReportType(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Types</option>
            <option value="LOST">Lost Items</option>
            <option value="FOUND">Found Items</option>
          </Select>
          <Input
            placeholder="Category (e.g., Wallet)"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setPage(1);
            }}
          />
          {org && org.predefined_locations.length > 0 ? (
            <Select
              value={nearLocation}
              onChange={(e) => {
                setNearLocation(e.target.value);
                setNearestOnly(Boolean(e.target.value));
                setPage(1);
              }}
            >
              <option value="">-- Any location --</option>
              {nearLocation && !org.predefined_locations.some((loc) => loc.name === nearLocation) && (
                <option value={nearLocation}>Near: {nearLocation}</option>
              )}
              {org.predefined_locations.map((loc) => (
                <option key={loc.name} value={loc.name}>
                  Near: {loc.name}
                </option>
              ))}
            </Select>
          ) : (
            <Input
              placeholder="Near location"
              value={nearLocation}
              onChange={(e) => {
                setNearLocation(e.target.value);
                setPage(1);
              }}
            />
          )}
          <Select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
            <option value="newest">Newest Submitted</option>
            <option value="oldest">Oldest Submitted</option>
            <option value="event_desc">Latest Incident Date</option>
            <option value="event_asc">Earliest Incident Date</option>
          </Select>
          <Input
            type="date"
            aria-label="From date"
            value={dateFrom}
            onChange={(e) => {
              setDateFrom(e.target.value);
              setPage(1);
            }}
          />
          <Input
            type="date"
            aria-label="To date"
            value={dateTo}
            onChange={(e) => {
              setDateTo(e.target.value);
              setPage(1);
            }}
          />
        </CardContent>
      </Card>

      {isLoading ? (
        <div className="text-sm text-slate-500">Loading reports...</div>
      ) : !data || data.items.length === 0 ? (
        <Card>
          <CardContent className="p-8 text-center text-sm text-slate-500">
            {nearestOnly && !nearLocation
              ? "Set your location in Profile Settings or select a location above to view nearest lost items."
              : "No matching reports found near your selected location."}
          </CardContent>
        </Card>
      ) : (
        <>
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {data.items.map((rep) => (
              <Link key={rep.id} to={`/reports/${rep.id}`} className="group">
                <Card className="h-full overflow-hidden transition-shadow group-hover:shadow-md">
                  {rep.images[0] ? (
                    <img
                      src={rep.images[0].url}
                      alt={rep.item_name}
                      className="h-44 w-full border-b border-slate-100 object-cover"
                    />
                  ) : (
                    <div className="flex h-44 w-full items-center justify-center border-b border-slate-100 bg-slate-100 text-xs text-slate-400">
                      No photograph uploaded
                    </div>
                  )}
                  <CardContent className="space-y-2.5 p-4">
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant={rep.report_type === "LOST" ? "danger" : "indigo"}>
                        {rep.report_type}
                      </Badge>
                      <Badge variant={statusBadgeVariant(rep.status)}>{rep.status}</Badge>
                    </div>
                    <div>
                      <div className="font-mono text-xs text-slate-400">{rep.report_number}</div>
                      <h3 className="font-semibold text-slate-900 group-hover:text-indigo-600">{rep.item_name}</h3>
                    </div>
                    <p className="line-clamp-2 text-sm text-slate-600">{rep.description}</p>
                    <div className="space-y-1 pt-1 text-xs text-slate-500">
                      <div className="flex items-center gap-1.5">
                        <MapPin className="h-3.5 w-3.5" /> {rep.location}
                      </div>
                      <div className="flex items-center gap-1.5">
                        <Calendar className="h-3.5 w-3.5" /> {formatDateTime(rep.event_datetime)}
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </Link>
            ))}
          </div>

          <div className="flex items-center justify-between pt-2">
            <div className="text-sm text-slate-500">
              Page {page} of {totalPages} ({data.total} total)
            </div>
            <div className="flex gap-2">
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                Previous
              </Button>
              <Button variant="outline" size="sm" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
                Next
              </Button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
