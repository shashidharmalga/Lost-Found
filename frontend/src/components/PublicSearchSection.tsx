import { useMutation, useQuery } from "@tanstack/react-query";
import { Calendar, ExternalLink, Mail, MapPin, Search, Send, X } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select, Textarea } from "@/components/ui/form";
import { apiRequest } from "@/lib/api";
import type { Report } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

interface PublicReportsResponse {
  items: Report[];
  total: number;
  page: number;
  page_size: number;
}

const QUICK_CATEGORIES = ["Wallet", "Phone", "Keys", "Backpack", "ID Card", "Laptop"];

export function PublicSearchSection({ initialSearch = "" }: { initialSearch?: string }) {
  const [searchInput, setSearchInput] = useState(initialSearch);
  const [committedSearch, setCommittedSearch] = useState(initialSearch);

  useEffect(() => {
    setSearchInput(initialSearch);
    setCommittedSearch(initialSearch);
    setPage(1);
  }, [initialSearch]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setCommittedSearch(searchInput);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [searchInput]);
  const [reportType, setReportType] = useState<"" | "LOST" | "FOUND">("");
  const [category, setCategory] = useState("");
  const [locationFilter, setLocationFilter] = useState("");
  const [page, setPage] = useState(1);

  // Contact / Gmail modal state
  const [contactReport, setContactReport] = useState<Report | null>(null);
  const [senderName, setSenderName] = useState("");
  const [senderEmail, setSenderEmail] = useState("");
  const [message, setMessage] = useState("");
  const [contactError, setContactError] = useState<string | null>(null);
  const [contactResult, setContactResult] = useState<{
    message: string;
    email_dispatched: boolean;
    gmail_compose_url: string;
  } | null>(null);

  const hasActiveQuery = Boolean(
    committedSearch.trim() || category.trim() || locationFilter.trim() || reportType
  );

  const queryParams = new URLSearchParams({
    page: String(page),
    page_size: "9",
    ...(committedSearch.trim() ? { search: committedSearch.trim() } : {}),
    ...(reportType ? { report_type: reportType } : {}),
    ...(category.trim() ? { category: category.trim() } : {}),
    ...(locationFilter.trim() ? { location: locationFilter.trim() } : {}),
  }).toString();

  const { data, isLoading } = useQuery({
    queryKey: ["public-search-reports", queryParams],
    queryFn: () => apiRequest<PublicReportsResponse>(`/public/reports?${queryParams}`, { skipAuth: true }),
    enabled: hasActiveQuery,
  });

  const sendContactMutation = useMutation({
    mutationFn: () =>
      apiRequest<{
        message: string;
        notification_saved: boolean;
        email_dispatched: boolean;
        gmail_compose_url: string;
      }>(`/public/reports/${contactReport!.id}/contact`, {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({
          sender_name: senderName,
          sender_email: senderEmail,
          message,
        }),
      }),
    onSuccess: (res) => {
      setContactResult(res);
      setContactError(null);
    },
    onError: (err) => {
      setContactError(err instanceof Error ? err.message : "Failed to send message");
    },
  });

  const handleOpenGmailDirect = async (rep: Report) => {
    try {
      const res = await apiRequest<{ gmail_compose_url: string }>(`/public/reports/${rep.id}/gmail-link`, {
        skipAuth: true,
      });
      window.open(res.gmail_compose_url, "_blank", "noopener,noreferrer");
    } catch {
      // ignore
    }
  };

  const handleSearchSubmit = (e: FormEvent) => {
    e.preventDefault();
    setCommittedSearch(searchInput);
    setPage(1);
  };

  const clearAllFilters = () => {
    setSearchInput("");
    setCommittedSearch("");
    setReportType("");
    setCategory("");
    setLocationFilter("");
    setPage(1);
  };

  const handleSubmitContact = (e: FormEvent) => {
    e.preventDefault();
    setContactError(null);
    sendContactMutation.mutate();
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div id="public-search" className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Public Lookup Directory
          </span>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Search Lost &amp; Found Reports
          </h1>
          <p className="mt-1.5 text-sm text-slate-600">
            No account required. Enter keywords, category, or location to search matching items and message the reporter via Gmail.
          </p>
        </div>
        {hasActiveQuery && (
          <Button variant="ghost" size="sm" onClick={clearAllFilters}>
            <X className="h-4 w-4" /> Clear Search
          </Button>
        )}
      </div>

      <Card className="border-slate-200/90 shadow-sm">
        <CardContent className="space-y-4 p-5">
          <form onSubmit={handleSearchSubmit} className="flex flex-col gap-3 sm:flex-row">
            <div className="relative flex-1">
              <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
              <Input
                placeholder="Search by item name, brand, color, description, or report #..."
                className="h-11 pl-10"
                value={searchInput}
                onChange={(e) => {
                  setSearchInput(e.target.value);
                  setPage(1);
                }}
              />
            </div>
            <Button type="submit" size="lg" className="sm:px-7">
              Search
            </Button>
          </form>

          <div className="grid gap-3 sm:grid-cols-3">
            <Select
              aria-label="Report Type"
              value={reportType}
              onChange={(e) => {
                setReportType(e.target.value as "" | "LOST" | "FOUND");
                setPage(1);
              }}
            >
              <option value="">All Report Types</option>
              <option value="LOST">Lost Items Only</option>
              <option value="FOUND">Found Items Only</option>
            </Select>
            <Select
              aria-label="Category"
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Categories</option>
              {["Wallet", "Phone", "Laptop", "Backpack", "Keys", "ID Card", "Headphones", "Glasses", "Watch", "Clothing", "Other"].map(
                (c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                )
              )}
            </Select>
            <Input
              aria-label="Location Filter"
              placeholder="Filter by area (e.g., Library)"
              value={locationFilter}
              onChange={(e) => {
                setLocationFilter(e.target.value);
                setPage(1);
              }}
            />
          </div>
        </CardContent>
      </Card>

      {!hasActiveQuery ? (
        <Card className="border-dashed border-slate-300 bg-white">
          <CardContent className="flex flex-col items-center justify-center px-6 py-14 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-indigo-50 text-indigo-600">
              <Search className="h-5 w-5" />
            </div>
            <h3 className="mt-4 text-base font-semibold text-slate-900">
              Start a search to view matching reports
            </h3>
            <p className="mt-1.5 max-w-md text-sm text-slate-500">
              For privacy and clarity, reports are only displayed when you search by keyword, category, or location.
            </p>
            <div className="mt-5 flex flex-wrap justify-center gap-2">
              {QUICK_CATEGORIES.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  onClick={() => {
                    setCategory(cat);
                    setPage(1);
                  }}
                  className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 transition-colors hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
                >
                  {cat}
                </button>
              ))}
            </div>
          </CardContent>
        </Card>
      ) : isLoading ? (
        <div className="py-10 text-center text-sm text-slate-500">Searching matching reports...</div>
      ) : !data || data.items.length === 0 ? (
        <Card>
          <CardContent className="p-10 text-center text-sm text-slate-500">
            No public lost or found reports matched your query. Try a broader keyword or different category.
          </CardContent>
        </Card>
      ) : (
        <>
          <div className="text-xs font-medium uppercase tracking-wider text-slate-500">
            Showing {data.items.length} of {data.total} matching report{data.total === 1 ? "" : "s"}
          </div>

          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {data.items.map((rep) => (
              <Card key={rep.id} className="flex h-full flex-col overflow-hidden transition-shadow hover:shadow-md">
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
                <CardContent className="flex flex-1 flex-col justify-between space-y-4 p-5">
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant={rep.report_type === "LOST" ? "danger" : "indigo"}>{rep.report_type}</Badge>
                      <Badge variant={statusBadgeVariant(rep.status)}>{rep.status}</Badge>
                    </div>
                    <div>
                      <div className="font-mono text-[11px] text-slate-400">{rep.report_number}</div>
                      <h3 className="mt-0.5 text-base font-semibold text-slate-900">{rep.item_name}</h3>
                    </div>
                    <p className="line-clamp-3 text-sm text-slate-600">{rep.description}</p>
                    <div className="space-y-1 pt-1 text-xs text-slate-500">
                      <div className="flex items-center gap-1.5">
                        <MapPin className="h-3.5 w-3.5 text-slate-400" /> {rep.location}
                      </div>
                      <div className="flex items-center gap-1.5">
                        <Calendar className="h-3.5 w-3.5 text-slate-400" /> {formatDateTime(rep.event_datetime)}
                      </div>
                    </div>
                  </div>

                  <div className="flex gap-2 border-t border-slate-100 pt-3">
                    <Button
                      size="sm"
                      className="flex-1"
                      onClick={() => {
                        setContactReport(rep);
                        setContactResult(null);
                        setContactError(null);
                        setMessage("");
                      }}
                    >
                      <Mail className="h-3.5 w-3.5" />
                      {rep.report_type === "LOST" ? "Message Owner" : "Message Finder"}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      title="Compose in Gmail"
                      onClick={() => handleOpenGmailDirect(rep)}
                    >
                      Gmail <ExternalLink className="h-3 w-3" />
                    </Button>
                  </div>
                </CardContent>
              </Card>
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

      <Dialog
        open={Boolean(contactReport)}
        onClose={() => setContactReport(null)}
        title={
          contactReport
            ? `Contact regarding ${contactReport.item_name} (${contactReport.report_number})`
            : "Message Reporter"
        }
        description="No sign-in required. Send a message directly or open Gmail to share details."
      >
        {contactResult ? (
          <div className="space-y-4">
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-800">
              {contactResult.message}
              {!contactResult.email_dispatched && (
                <div className="mt-1 text-xs text-emerald-700">
                  Delivered to their workspace inbox. You can also send a direct email via Gmail below.
                </div>
              )}
            </div>
            <div className="flex justify-end gap-2">
              <a href={contactResult.gmail_compose_url} target="_blank" rel="noreferrer">
                <Button>
                  <Mail className="h-4 w-4" /> Open in Gmail <ExternalLink className="h-3.5 w-3.5" />
                </Button>
              </a>
              <Button variant="outline" onClick={() => setContactReport(null)}>
                Done
              </Button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmitContact} className="space-y-4">
            {contactError && (
              <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                {contactError}
              </div>
            )}
            <div>
              <Label htmlFor="pub-sender-name">Your Name</Label>
              <Input
                id="pub-sender-name"
                required
                minLength={2}
                placeholder="Jordan Patel"
                value={senderName}
                onChange={(e) => setSenderName(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="pub-sender-email">Your Email / Gmail</Label>
              <Input
                id="pub-sender-email"
                type="email"
                required
                placeholder="you@gmail.com"
                value={senderEmail}
                onChange={(e) => setSenderEmail(e.target.value)}
              />
            </div>
            <div>
              <Label htmlFor="pub-message">Details / Message</Label>
              <Textarea
                id="pub-message"
                required
                minLength={5}
                placeholder="Share where/when you saw the item or details to coordinate return..."
                value={message}
                onChange={(e) => setMessage(e.target.value)}
              />
            </div>
            <div className="flex flex-wrap justify-between gap-2 pt-2">
              {contactReport && (
                <Button type="button" variant="outline" onClick={() => handleOpenGmailDirect(contactReport)}>
                  <Mail className="h-4 w-4" /> Compose in Gmail
                </Button>
              )}
              <div className="ml-auto flex gap-2">
                <Button type="button" variant="ghost" onClick={() => setContactReport(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={sendContactMutation.isPending}>
                  <Send className="h-4 w-4" />
                  {sendContactMutation.isPending ? "Sending..." : "Send Message"}
                </Button>
              </div>
            </div>
          </form>
        )}
      </Dialog>
    </div>
  );
}
