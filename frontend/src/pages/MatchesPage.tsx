import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, Sparkles } from "lucide-react";
import { useState, type ChangeEvent, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Label, Textarea } from "@/components/ui/form";
import { apiRequest } from "@/lib/api";
import type { Match } from "@/lib/types";

interface PaginatedMatches {
  items: Match[];
  total: number;
}

function tierLabel(tier: Match["confidence_tier"]) {
  if (tier === "STRONG") return "Strong candidate";
  if (tier === "POSSIBLE") return "Possible candidate";
  return "Weak candidate";
}

function ScoreBar({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <div className="flex justify-between text-xs text-slate-600">
        <span>{label}</span>
        <span className="font-medium text-slate-900">{value.toFixed(1)}%</span>
      </div>
      <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
        <div className="h-full rounded-full bg-indigo-600" style={{ width: `${Math.min(100, Math.max(0, value))}%` }} />
      </div>
    </div>
  );
}

export function MatchesPage() {
  const qc = useQueryClient();
  const [claimingMatch, setClaimingMatch] = useState<Match | null>(null);
  const [explanation, setExplanation] = useState("");
  const [evidenceFiles, setEvidenceFiles] = useState<File[]>([]);
  const [claimError, setClaimError] = useState<string | null>(null);
  const [claimSuccess, setClaimSuccess] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["matches-list"],
    queryFn: () => apiRequest<PaginatedMatches>("/matches?page=1&page_size=50"),
  });

  const submitClaimMutation = useMutation({
    mutationFn: async () => {
      if (!claimingMatch) return;
      const fd = new FormData();
      fd.append("match_id", claimingMatch.id);
      fd.append("explanation", explanation);
      for (const f of evidenceFiles) {
        fd.append("evidence_files", f);
      }
      return apiRequest("/claims", { method: "POST", body: fd });
    },
    onSuccess: () => {
      setClaimingMatch(null);
      setExplanation("");
      setEvidenceFiles([]);
      setClaimSuccess("Ownership claim submitted for administrator verification.");
      qc.invalidateQueries({ queryKey: ["matches-list"] });
      qc.invalidateQueries({ queryKey: ["my-claims"] });
    },
    onError: (err) => {
      setClaimError(err instanceof Error ? err.message : "Failed to submit claim");
    },
  });

  const handleSubmitClaim = (e: FormEvent) => {
    e.preventDefault();
    setClaimError(null);
    submitClaimMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">AI Potential Matches</h1>
        <p className="text-sm text-slate-500">
          Ranked using CLIP visual embeddings, Sentence-Transformer semantics, location, category, and date compatibility.
        </p>
      </div>

      <div className="flex items-start gap-2.5 rounded-xl border border-indigo-200 bg-indigo-50/60 p-4 text-sm text-indigo-900">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600" />
        <span>
          <strong>Important:</strong> AI match scores indicate similarity and do not establish ownership. Final ownership
          verification is performed solely by an authorized human administrator using your private evidence.
        </span>
      </div>

      {claimSuccess && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
          <CheckCircle2 className="h-4 w-4" />
          <span>{claimSuccess}</span>
          <Link to="/claims" className="ml-auto font-medium underline">
            View My Claims
          </Link>
        </div>
      )}

      {isLoading ? (
        <div className="text-sm text-slate-500">Loading AI matches...</div>
      ) : !data || data.items.length === 0 ? (
        <Card>
          <CardContent className="p-8 text-center text-sm text-slate-500">
            No AI matches available yet. Submit a lost or found report to trigger candidate matching.
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-5">
          {data.items.map((match) => (
            <Card key={match.id}>
              <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={statusBadgeVariant(match.confidence_tier)}>{tierLabel(match.confidence_tier)}</Badge>
                    <Badge variant={statusBadgeVariant(match.match_status)}>{match.match_status}</Badge>
                    <span className="text-base font-bold text-slate-900">{match.final_score.toFixed(1)}% Match Score</span>
                  </div>
                  <CardDescription className="mt-1">
                    {(match.explanation?.reasons || []).join(" • ") || "Multi-factor similarity match"}
                  </CardDescription>
                </div>
                {match.match_status !== "RESOLVED" && match.match_status !== "FALSE_POSITIVE" && (
                  <Button
                    onClick={() => {
                      setClaimError(null);
                      setClaimingMatch(match);
                    }}
                  >
                    <Sparkles className="h-4 w-4" /> Submit Ownership Claim
                  </Button>
                )}
              </CardHeader>
              <CardContent className="space-y-5">
                <div className="grid gap-4 md:grid-cols-2">
                  {[
                    { label: "Lost Report", report: match.lost_report },
                    { label: "Found Report", report: match.found_report },
                  ].map(({ label, report }) => (
                    <div key={label} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                      <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</div>
                      {report ? (
                        <div className="mt-2 space-y-1.5">
                          <Link to={`/reports/${report.id}`} className="font-semibold text-indigo-700 hover:underline">
                            {report.item_name} ({report.report_number})
                          </Link>
                          <p className="text-sm text-slate-600">{report.description}</p>
                          <div className="text-xs text-slate-500">
                            {report.category} • {report.location}
                          </div>
                          {report.images[0] && (
                            <img
                              src={report.images[0].url}
                              alt={report.item_name}
                              className="mt-2 h-32 w-full rounded-md object-cover"
                            />
                          )}
                        </div>
                      ) : (
                        <p className="mt-2 text-xs text-slate-500">Details unavailable</p>
                      )}
                    </div>
                  ))}
                </div>

                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
                  <ScoreBar label="Image Similarity (40%)" value={match.image_score} />
                  <ScoreBar label="Text Semantics (25%)" value={match.text_score} />
                  <ScoreBar label="Location (15%)" value={match.location_score} />
                  <ScoreBar label="Category (10%)" value={match.category_score} />
                  <ScoreBar label="Date Window (10%)" value={match.date_score} />
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Dialog
        open={Boolean(claimingMatch)}
        onClose={() => setClaimingMatch(null)}
        title="Submit Private Ownership Claim"
        description="Your explanation and evidence files are stored privately and reviewed only by authorized organization staff."
      >
        <form onSubmit={handleSubmitClaim} className="space-y-4">
          {claimError && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {claimError}
            </div>
          )}
          <div>
            <Label htmlFor="claim-exp">Ownership Proof Explanation</Label>
            <Textarea
              id="claim-exp"
              required
              minLength={10}
              placeholder="Describe unique serial numbers, hidden marks, contents, or purchase details..."
              value={explanation}
              onChange={(e) => setExplanation(e.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="claim-ev">Supporting Evidence Photographs (Optional — Receipts, Old Photos)</Label>
            <input
              id="claim-ev"
              type="file"
              multiple
              accept="image/jpeg,image/png,image/webp"
              className="block w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-sm file:font-medium file:text-indigo-700"
              onChange={(e: ChangeEvent<HTMLInputElement>) => setEvidenceFiles(Array.from(e.target.files || []))}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setClaimingMatch(null)}>
              Cancel
            </Button>
            <Button type="submit" disabled={submitClaimMutation.isPending}>
              {submitClaimMutation.isPending ? "Submitting..." : "Submit Private Claim"}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
