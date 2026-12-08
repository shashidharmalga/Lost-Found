import type { HTMLAttributes } from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset",
  {
    variants: {
      variant: {
        neutral: "bg-slate-100 text-slate-700 ring-slate-200",
        indigo: "bg-indigo-50 text-indigo-700 ring-indigo-200",
        success: "bg-emerald-50 text-emerald-700 ring-emerald-200",
        warning: "bg-amber-50 text-amber-700 ring-amber-200",
        danger: "bg-red-50 text-red-700 ring-red-200",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  }
);

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export function statusBadgeVariant(status: string): BadgeProps["variant"] {
  if (["APPROVED", "RECOVERED", "HANDED_OVER", "COMPLETED", "STRONG", "ACTIVE", "RESOLVED"].includes(status)) {
    return "success";
  }
  if (["PROCESSING", "QUEUED", "SUBMITTED", "UNDER_REVIEW", "PENDING_REVIEW", "POSSIBLE", "SCHEDULED", "MORE_INFO_REQUESTED", "PARTIAL_FAILURE"].includes(status)) {
    return "warning";
  }
  if (["REJECTED", "FAILED", "FAILED_AI", "SUSPENDED", "FALSE_POSITIVE", "INVALID", "CANCELLED"].includes(status)) {
    return "danger";
  }
  if (["MATCHED", "NOTIFIED", "CLAIMED", "CLAIM_PENDING"].includes(status)) {
    return "indigo";
  }
  return "neutral";
}
