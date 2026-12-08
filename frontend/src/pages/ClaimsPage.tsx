import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ChangeEvent, type FormEvent } from "react";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Label, Textarea } from "@/components/ui/form";
import { apiRequest } from "@/lib/api";
import type { Claim } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

export function ClaimsPage() {
  const qc = useQueryClient();
  const [selectedClaim, setSelectedClaim] = useState<Claim | null>(null);
  const [additionalInfo, setAdditionalInfo] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["my-claims"],
    queryFn: () => apiRequest<{ items: Claim[]; total: number }>("/claims/my"),
  });

  const addEvidenceMutation = useMutation({
    mutationFn: async () => {
      if (!selectedClaim) return;
      const fd = new FormData();
      if (additionalInfo.trim()) fd.append("additional_info", additionalInfo.trim());
      for (const f of files) fd.append("evidence_files", f);
      return apiRequest(`/claims/${selectedClaim.id}/evidence`, { method: "POST", body: fd });
    },
    onSuccess: () => {
      setSelectedClaim(null);
      setAdditionalInfo("");
      setFiles([]);
      qc.invalidateQueries({ queryKey: ["my-claims"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "Failed to upload additional evidence");
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    addEvidenceMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">My Ownership Claims</h1>
        <p className="text-sm text-slate-500">Track verification decisions and respond to administrator requests.</p>
      </div>

      {isLoading ? (
        <div className="text-sm text-slate-500">Loading your claims...</div>
      ) : !data || data.items.length === 0 ? (
        <Card>
          <CardContent className="p-8 text-center text-sm text-slate-500">
            You have not submitted any ownership claims yet.
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {data.items.map((claim) => (
            <Card key={claim.id}>
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle>Claim #{claim.id.slice(0, 8)}</CardTitle>
                  <CardDescription>Submitted {formatDateTime(claim.created_at)}</CardDescription>
                </div>
                <Badge variant={statusBadgeVariant(claim.status)}>{claim.status}</Badge>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <div>
                  <span className="font-medium text-slate-700">Your Ownership Explanation:</span>
                  <p className="mt-1 text-slate-600">{claim.explanation}</p>
                </div>
                {claim.additional_info_response && (
                  <div className="rounded-lg bg-slate-50 p-3">
                    <span className="font-medium text-slate-700">Additional Information Provided:</span>
                    <p className="mt-1 text-slate-600">{claim.additional_info_response}</p>
                  </div>
                )}
                {claim.reviewer_notes && (
                  <div className="rounded-lg border border-indigo-200 bg-indigo-50 p-3 text-indigo-900">
                    <span className="font-medium">Reviewer Notes:</span> {claim.reviewer_notes}
                  </div>
                )}
                {claim.rejection_reason && (
                  <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-red-800">
                    <span className="font-medium">Rejection Reason:</span> {claim.rejection_reason}
                  </div>
                )}
                {claim.evidence_items.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {claim.evidence_items.map((ev) => (
                      <a
                        key={ev.evidence_id}
                        href={ev.url || "#"}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs text-indigo-700 hover:bg-slate-50"
                      >
                        {ev.original_filename}
                      </a>
                    ))}
                  </div>
                )}
                {claim.status === "MORE_INFO_REQUESTED" && (
                  <Button
                    size="sm"
                    onClick={() => {
                      setErrorMsg(null);
                      setSelectedClaim(claim);
                    }}
                  >
                    Provide Additional Information
                  </Button>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Dialog
        open={Boolean(selectedClaim)}
        onClose={() => setSelectedClaim(null)}
        title="Provide Additional Ownership Evidence"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          {errorMsg && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>
          )}
          <div>
            <Label htmlFor="add-info">Additional Details</Label>
            <Textarea
              id="add-info"
              value={additionalInfo}
              onChange={(e) => setAdditionalInfo(e.target.value)}
              placeholder="Answer the administrator's verification question..."
            />
          </div>
          <div>
            <Label htmlFor="add-files">Additional Evidence Images</Label>
            <input
              id="add-files"
              type="file"
              multiple
              accept="image/jpeg,image/png,image/webp"
              onChange={(e: ChangeEvent<HTMLInputElement>) => setFiles(Array.from(e.target.files || []))}
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setSelectedClaim(null)}>
              Cancel
            </Button>
            <Button type="submit" disabled={addEvidenceMutation.isPending}>
              Submit Evidence
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
