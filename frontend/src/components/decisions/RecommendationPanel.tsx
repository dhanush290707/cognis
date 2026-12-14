import { Loader2, Sparkles } from "lucide-react";
import type { RecommendationEntry } from "../../hooks/useCognisStore";
import type { RecommendationProvenance } from "../../types";
import { HUMAN_REVIEW_INTERVENTION_ID } from "../../utils/formatters";
import { StatusBadge } from "../common/StatusBadge";

interface RecommendationPanelProps {
  entry?: RecommendationEntry;
  nvidiaConfigured: boolean;
  onGenerate: () => void;
  disabled?: boolean;
}

const PROVENANCE_LABEL: Record<
  RecommendationProvenance,
  { text: string; cls: string }
> = {
  nvidia_nemotron: {
    text: "NVIDIA Nemotron",
    cls: "border-emerald-200 bg-emerald-50 text-emerald-700",
  },
  deterministic_fallback: {
    text: "Deterministic Fallback",
    cls: "border-amber-200 bg-amber-50 text-amber-800",
  },
  mock_adapter: {
    text: "Backend Mock Adapter",
    cls: "border-amber-200 bg-amber-50 text-amber-800",
  },
  unavailable: {
    text: "Recommendation Unavailable",
    cls: "border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]",
  },
};

export function RecommendationPanel({
  entry,
  nvidiaConfigured,
  onGenerate,
  disabled = false,
}: RecommendationPanelProps) {
  const rec = entry?.data ?? null;
  const provenance = entry?.provenance ?? "unavailable";
  const badge = PROVENANCE_LABEL[provenance];
  const loading = entry?.loading ?? false;

  return (
    <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] pb-3.5">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-50 text-[#0D9488]">
            <Sparkles className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <h3 className="text-sm font-semibold text-[#10243A]">
              AI Contextual Recommendation
            </h3>
            <p className="text-xs text-[#64748B]">
              Root-cause hypotheses and action rationale grounded on decision metrics
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${badge.cls}`}
          >
            {badge.text}
          </span>
          <button
            type="button"
            disabled={loading || disabled}
            onClick={onGenerate}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#10243A] transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading
              ? "Generating..."
              : rec
                ? "Refresh"
                : "Generate Recommendation"}
          </button>
        </div>
      </div>

      {entry?.error ? (
        <p className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {entry.error}
        </p>
      ) : null}

      {loading ? (
        <div
          role="status"
          aria-live="polite"
          className="mt-4 flex items-center gap-3 rounded-lg border border-teal-200 bg-teal-50/50 p-4 text-xs"
        >
          <Loader2
            className="h-4 w-4 shrink-0 animate-spin text-[#0D9488]"
            aria-hidden="true"
          />
          <div>
            <p className="font-semibold text-[#10243A]">
              Generating AI recommendation...
            </p>
            <p className="mt-0.5 text-[#64748B]">
              Requesting grounded NVIDIA Nemotron guidance asynchronously while impact and intervention tables remain interactive.
            </p>
          </div>
        </div>
      ) : null}

      {!loading && !rec ? (
        <div className="mt-4 rounded-lg border border-dashed border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs text-[#64748B]">
          <p className="font-medium text-[#10243A]">
            No contextual recommendation generated yet for this alert.
          </p>
          <p className="mt-1">
            {disabled
              ? "Recommendation generation requires Decision Engine interventions before invocation."
              : nvidiaConfigured
                ? "Click Generate Recommendation to request NVIDIA Nemotron analysis (with automatic fallback on timeout)."
                : "NVIDIA API key is not configured on the backend; deterministic fallback will respond."}
          </p>
        </div>
      ) : rec ? (
        <div className="mt-4 space-y-4">
          <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-[#64748B]">
                Executive Summary
              </span>
              <div className="flex items-center gap-2">
                <StatusBadge value={rec.urgency} />
                <span className="rounded-full border border-[#E2E8F0] bg-white px-2.5 py-0.5 text-xs font-medium text-[#10243A]">
                  Team: {rec.suggested_department}
                </span>
              </div>
            </div>
            <p className="mt-2 text-sm leading-relaxed text-[#10243A]">
              {rec.summary}
            </p>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <h4 className="text-xs font-semibold text-[#10243A]">
                Plausible Root-Cause Hypotheses
              </h4>
              <ul className="mt-2 space-y-1.5 text-xs text-[#64748B]">
                {rec.likely_root_causes.map((cause, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span
                      className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-500"
                      aria-hidden="true"
                    />
                    <span>{cause}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-xs font-semibold text-[#10243A]">
                  Selected Intervention Rationale
                </h4>
                <span
                  className={`rounded-full border px-2 py-0.5 text-xs font-medium ${
                    rec.recommended_intervention_id ===
                    HUMAN_REVIEW_INTERVENTION_ID
                      ? "border-amber-200 bg-amber-50 text-amber-800"
                      : "border-teal-200 bg-teal-50 text-[#0F766E]"
                  }`}
                >
                  {rec.recommended_intervention_id}
                </span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-[#64748B]">
                {rec.reasoning}
              </p>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
