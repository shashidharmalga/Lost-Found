import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Loader2, Trash2, Upload } from "lucide-react";
import { useState, type ChangeEvent } from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import { z } from "zod";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { LocationDetectorInput } from "@/components/LocationDetectorInput";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Select, Textarea } from "@/components/ui/form";
import { useAuth } from "@/features/auth/AuthContext";
import { apiRequest } from "@/lib/api";
import type { Organization, Report } from "@/lib/types";

const CATEGORIES = [
  "Wallet",
  "Phone",
  "Laptop",
  "Backpack",
  "Keys",
  "ID Card",
  "Headphones",
  "Glasses",
  "Watch",
  "Clothing",
  "Other",
];

const reportSchema = z.object({
  item_name: z.string().min(2, "Item name must be at least 2 characters"),
  category: z.string().min(2, "Select a category"),
  description: z.string().min(5, "Provide a clear description (min 5 characters)"),
  private_verification_description: z.string().optional(),
  handover_notes: z.string().optional(),
  brand: z.string().optional(),
  color: z.string().optional(),
  location: z.string().min(2, "Location is required"),
  event_datetime: z.string().min(1, "Date and time are required"),
});

type FormValues = z.infer<typeof reportSchema>;

export function SubmitReportPage({ mode }: { mode: "LOST" | "FOUND" }) {
  const { user } = useAuth();
  const [files, setFiles] = useState<{ file: File; preview: string }[]>([]);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState<{
    report: Report;
    workflow_id: string;
    processing_status: string;
  } | null>(null);

  const { data: org } = useQuery({
    queryKey: ["my-org", user?.organization_id],
    queryFn: () => apiRequest<Organization>(`/organizations/${user!.organization_id}`),
    enabled: Boolean(user?.organization_id),
  });

  const { data: liveStatus } = useQuery({
    queryKey: ["processing-status", submitted?.report.id],
    queryFn: () =>
      apiRequest<{
        report_status: string;
        workflow_status: string | null;
        processing_error: string | null;
      }>(`/reports/${submitted!.report.id}/processing-status`),
    enabled: Boolean(submitted?.report.id),
    refetchInterval: (query) => {
      const st = query.state.data?.report_status;
      return st === "PROCESSING" || st === "SUBMITTED" ? 3000 : false;
    },
  });

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(reportSchema),
    defaultValues: {
      category: "Wallet",
      location: user?.location || "",
    },
  });
  const locationValue = watch("location") || "";

  const onFileSelect = (e: ChangeEvent<HTMLInputElement>) => {
    const selected = Array.from(e.target.files || []);
    const next = [...files];
    for (const f of selected) {
      if (next.length >= 5) break;
      next.push({ file: f, preview: URL.createObjectURL(f) });
    }
    setFiles(next);
    e.target.value = "";
  };

  const removeFile = (idx: number) => {
    const copy = [...files];
    URL.revokeObjectURL(copy[idx].preview);
    copy.splice(idx, 1);
    setFiles(copy);
  };

  const onSubmit = async (values: FormValues) => {
    setSubmitError(null);
    try {
      const fd = new FormData();
      fd.append("item_name", values.item_name);
      fd.append("category", values.category);
      fd.append("description", values.description);
      fd.append("location", values.location);
      fd.append("event_datetime", new Date(values.event_datetime).toISOString());
      if (values.brand) fd.append("brand", values.brand);
      if (values.color) fd.append("color", values.color);
      if (mode === "FOUND") {
        if (values.private_verification_description) {
          fd.append("private_verification_description", values.private_verification_description);
        }
        if (values.handover_notes) fd.append("handover_notes", values.handover_notes);
      }
      for (const item of files) {
        fd.append("images", item.file);
      }

      const endpoint = mode === "LOST" ? "/reports/lost" : "/reports/found";
      const result = await apiRequest<{
        report: Report;
        workflow_id: string;
        processing_status: string;
      }>(endpoint, { method: "POST", body: fd });
      setSubmitted(result);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Failed to submit report");
    }
  };

  if (submitted) {
    const currentStatus = liveStatus?.report_status || submitted.processing_status;
    return (
      <Card className="mx-auto max-w-2xl">
        <CardHeader>
          <div className="flex items-center gap-2 text-emerald-600">
            <CheckCircle2 className="h-5 w-5" />
            <CardTitle>Report Submitted Successfully</CardTitle>
          </div>
          <CardDescription>
            Reference Number: <span className="font-semibold text-slate-900">{submitted.report.report_number}</span>
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div>
              <div className="text-sm font-medium text-slate-900">AI Analysis &amp; Matching Pipeline</div>
              <div className="text-xs text-slate-500">Workflow ID: {submitted.workflow_id}</div>
            </div>
            <div className="flex items-center gap-2">
              {(currentStatus === "PROCESSING" || currentStatus === "SUBMITTED") && (
                <Loader2 className="h-4 w-4 animate-spin text-indigo-600" />
              )}
              <Badge variant={statusBadgeVariant(currentStatus)}>{currentStatus}</Badge>
            </div>
          </div>
          {liveStatus?.processing_error && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
              {liveStatus.processing_error}
            </div>
          )}
          <div className="flex gap-3">
            <Link to={`/reports/${submitted.report.id}`}>
              <Button>View Report &amp; Matches</Button>
            </Link>
            <Button
              variant="outline"
              onClick={() => {
                setSubmitted(null);
                setFiles([]);
                reset({ category: "Wallet", location: user?.location || "" });
              }}
            >
              Submit Another Report
            </Button>
          </div>
        </CardContent>
      </Card>
    );
  }

  const presetLocations = org?.predefined_locations || [];

  return (
    <Card className="mx-auto max-w-3xl">
      <CardHeader>
        <CardTitle>{mode === "LOST" ? "Submit a Lost Item Report" : "Submit a Found Item Report"}</CardTitle>
        <CardDescription>
          {mode === "LOST"
            ? "Describe what you lost and upload clear photos so our AI workflow can search found items."
            : "Provide a public-safe description and keep hidden identifying attributes private for claim verification."}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
          {submitError && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {submitError}
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="item_name">Item Name</Label>
              <Input id="item_name" placeholder="e.g., Black Leather Wallet" {...register("item_name")} />
              {errors.item_name && <p className="mt-1 text-xs text-red-600">{errors.item_name.message}</p>}
            </div>
            <div>
              <Label htmlFor="category">Category</Label>
              <Select id="category" {...register("category")}>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="brand">Brand (Optional)</Label>
              <Input id="brand" placeholder="e.g., Bellroy, Apple" {...register("brand")} />
            </div>
            <div>
              <Label htmlFor="color">Color (Optional)</Label>
              <Input id="color" placeholder="e.g., Matte Black, Silver" {...register("color")} />
            </div>
          </div>

          <div>
            <Label htmlFor="description">
              {mode === "FOUND" ? "Public Description (Safe for Match Cards)" : "Detailed Description"}
            </Label>
            <Textarea
              id="description"
              placeholder={
                mode === "FOUND"
                  ? "Describe outward appearance without revealing secret contents or serial numbers..."
                  : "Describe appearance, distinguishing marks, case, stickers, or contents..."
              }
              {...register("description")}
            />
            {errors.description && <p className="mt-1 text-xs text-red-600">{errors.description.message}</p>}
          </div>

          {mode === "FOUND" && (
            <div className="grid gap-4 rounded-xl border border-amber-200 bg-amber-50/50 p-4">
              <div>
                <Label htmlFor="private_desc">Private Verification Details (Admin-Only, Never Public)</Label>
                <Textarea
                  id="private_desc"
                  placeholder="e.g., Contains a specific ID badge, engraved initials inside, or custom lock screen..."
                  {...register("private_verification_description")}
                />
              </div>
              <div>
                <Label htmlFor="handover_notes">Storage / Handover Desk Location (Optional)</Label>
                <Input
                  id="handover_notes"
                  placeholder="e.g., Central Security Desk Locker #14"
                  {...register("handover_notes")}
                />
              </div>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="location">{mode === "LOST" ? "Lost Location" : "Found Location"}</Label>
              <LocationDetectorInput
                id="location"
                value={locationValue}
                onChange={(val) => setValue("location", val, { shouldValidate: true })}
                presets={presetLocations}
              />
              {errors.location && <p className="mt-1 text-xs text-red-600">{errors.location.message}</p>}
            </div>

            <div>
              <Label htmlFor="event_datetime">{mode === "LOST" ? "Lost Date & Time" : "Found Date & Time"}</Label>
              <Input id="event_datetime" type="datetime-local" {...register("event_datetime")} />
              {errors.event_datetime && (
                <p className="mt-1 text-xs text-red-600">{errors.event_datetime.message}</p>
              )}
            </div>
          </div>

          <div>
            <Label>Item Photographs (Up to 5 images — JPEG, PNG, WebP)</Label>
            <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-center hover:border-indigo-500">
              <Upload className="h-6 w-6 text-slate-400" />
              <span className="mt-2 text-sm font-medium text-slate-700">Click to select photographs</span>
              <span className="text-xs text-slate-500">EXIF metadata is stripped automatically for privacy</span>
              <input type="file" multiple accept="image/jpeg,image/png,image/webp" className="hidden" onChange={onFileSelect} />
            </label>
            {files.length > 0 && (
              <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-5">
                {files.map((item, idx) => (
                  <div key={item.preview} className="relative overflow-hidden rounded-lg border border-slate-200">
                    <img src={item.preview} alt="Preview" className="h-24 w-full object-cover" />
                    <button
                      type="button"
                      onClick={() => removeFile(idx)}
                      className="absolute right-1 top-1 rounded-md bg-white/90 p-1 text-red-600 shadow-xs hover:bg-white"
                      aria-label="Remove photo"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="flex justify-end gap-3 pt-2">
            <Button type="submit" size="lg" disabled={isSubmitting}>
              {isSubmitting ? "Uploading & Starting AI Pipeline..." : `Submit ${mode === "LOST" ? "Lost" : "Found"} Report`}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
