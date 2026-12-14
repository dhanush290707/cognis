import { ArrowRight, CheckCircle2, Cpu, Database, Server } from "lucide-react";
import { useCognis } from "../hooks/useCognisStore";
import { formatTimestamp } from "../utils/formatters";

const PIPELINE_STEPS = [
  {
    title: "1. Data Simulation Engine",
    detail:
      "Simulates 5-minute machine telemetry, inventory, workforce, quality, and customer orders across 3 lines and 9 machines.",
  },
  {
    title: "2. Random Forest Failure Prediction",
    detail:
      "Evaluates 15 causal trailing features over a 60-minute horizon, producing uncalibrated synthetic failure estimates.",
  },
  {
    title: "3. Isolation Forest Anomaly Detection",
    detail:
      "Trained exclusively on nominal running data; outputs raw decision_function scores (negative = outlier, never a probability).",
  },
  {
    title: "4. Deterministic Operational Risks",
    detail:
      "Computes inventory exhaustion gaps, shift capacity deficits, and quality defect rate threshold exceedance.",
  },
  {
    title: "5. NetworkX Dependency Graph",
    detail:
      "Maps cascading propagation from entities through production lines to affected customer orders.",
  },
  {
    title: "6. Business Impact Analysis",
    detail:
      "Estimates downtime hours, lost production units, and unmitigated / expected INR financial loss.",
  },
  {
    title: "7. What-If Intervention Simulation",
    detail:
      "Evaluates mitigation feasibility, direct action cost, residual loss, net INR savings, and schedule delay.",
  },
  {
    title: "8. NVIDIA Nemotron Reasoning",
    detail:
      "Produces structured summaries and root-cause hypotheses with automatic deterministic fallback.",
  },
  {
    title: "9. Human Approval Workflow",
    detail:
      "Operator confirmation modal records simulated approvals in SQLite without actuating physical equipment.",
  },
];

export function SystemInformationPage() {
  const { health, connectionStatus, dataSource, isMockMode } = useCognis();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#10243A]">
          System Information
        </h1>
        <p className="mt-1 text-sm text-[#64748B]">
          Platform architecture, model transparency benchmarks, and live backend health telemetry
        </p>
      </div>

      {/* Architecture Flow */}
      <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
        <h2 className="text-base font-semibold text-[#10243A]">
          Platform Architecture
        </h2>
        <p className="mt-0.5 text-xs text-[#64748B]">
          Modular separation across telemetry simulation, predictive ML, decision intelligence, and contextual AI
        </p>

        <div className="mt-4 flex flex-col items-stretch gap-2.5 lg:flex-row lg:items-center">
          {[
            { label: "Data Engine", sub: "PlantSnapshot + Scenarios", icon: Database },
            { label: "AI / ML Engine", sub: "RF + IF + Operational Rules", icon: Cpu },
            { label: "Decision Engine", sub: "Graph + INR Impact + What-If", icon: Server },
            { label: "NVIDIA Nemotron", sub: "Grounded GenAI + Fallback", icon: CheckCircle2 },
          ].map(({ label, sub, icon: Icon }, idx, arr) => (
            <div key={label} className="flex flex-1 items-center gap-2.5">
              <div className="flex-1 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#10243A]">
                  <Icon className="h-4 w-4 text-[#0D9488]" aria-hidden="true" />
                  <span>{label}</span>
                </div>
                <p className="mt-1 text-xs text-[#64748B]">{sub}</p>
              </div>
              {idx < arr.length - 1 ? (
                <ArrowRight
                  className="hidden h-4 w-4 shrink-0 text-[#94A3B8] lg:block"
                  aria-hidden="true"
                />
              ) : null}
            </div>
          ))}
        </div>
      </section>

      {/* Health & Synthetic Evaluation Metrics */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
          <h2 className="text-base font-semibold text-[#10243A]">
            Backend Connectivity &amp; Status
          </h2>
          {health ? (
            <dl className="mt-4 divide-y divide-[#E2E8F0] text-xs">
              <div className="flex justify-between py-2.5">
                <dt className="text-[#64748B]">Connection State</dt>
                <dd className="font-semibold text-[#10243A] capitalize">
                  {connectionStatus}
                </dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-[#64748B]">Service / Version</dt>
                <dd className="font-medium text-[#10243A]">
                  {health.service} v{health.version} ({health.environment})
                </dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-[#64748B]">Active Data Mode</dt>
                <dd className="font-medium text-[#10243A]">
                  {isMockMode
                    ? `Mock Adapter (${dataSource})`
                    : `Live Pipeline (${dataSource})`}
                </dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-[#64748B]">SQLite Persistence</dt>
                <dd className="font-medium text-emerald-700">
                  {health.database_ready ? "Ready" : "Unavailable"}
                </dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-[#64748B]">NVIDIA API Key</dt>
                <dd className="font-medium text-[#10243A]">
                  {health.nvidia_configured
                    ? "Configured (backend)"
                    : "Not set (deterministic fallback active)"}
                </dd>
              </div>
              <div className="flex justify-between pt-2.5">
                <dt className="text-[#64748B]">Last Health Check</dt>
                <dd className="text-[#64748B]">{formatTimestamp(health.timestamp)}</dd>
              </div>
            </dl>
          ) : (
            <p className="mt-3 text-xs text-red-700">
              Backend health endpoint (/api/health) could not be reached. Service health metrics are unavailable.
            </p>
          )}
        </section>

        <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-[#10243A]">
              Random Forest Model Evaluation
            </h2>
            <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800">
              Synthetic Data Benchmark
            </span>
          </div>
          <p className="mt-1 text-xs text-[#64748B]">
            Holdout test evaluation on synthetic dataset (machine_history.csv) — not a real-world plant performance guarantee.
          </p>

          <dl className="mt-4 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
            <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
              <dt className="text-[#64748B]">Test Recall</dt>
              <dd className="mt-1 text-lg font-semibold text-emerald-700">91.67%</dd>
            </div>
            <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
              <dt className="text-[#64748B]">Test Precision</dt>
              <dd className="mt-1 text-lg font-semibold text-[#10243A]">73.33%</dd>
            </div>
            <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
              <dt className="text-[#64748B]">Test F1 Score</dt>
              <dd className="mt-1 text-lg font-semibold text-[#0D9488]">81.48%</dd>
            </div>
            <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
              <dt className="text-[#64748B]">Test ROC-AUC</dt>
              <dd className="mt-1 text-lg font-semibold text-[#10243A]">0.9946</dd>
            </div>
            <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 sm:col-span-2">
              <dt className="text-[#64748B]">Prediction Horizon</dt>
              <dd className="mt-1 text-lg font-semibold text-[#10243A]">60 minutes</dd>
            </div>
          </dl>
        </section>
      </div>

      {/* Nine Pipeline Stages */}
      <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]">
        <h2 className="text-base font-semibold text-[#10243A]">
          End-to-End Pipeline Stages
        </h2>
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          {PIPELINE_STEPS.map((step) => (
            <article
              key={step.title}
              className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4"
            >
              <h3 className="text-xs font-semibold text-[#10243A]">
                {step.title}
              </h3>
              <p className="mt-1 text-xs leading-relaxed text-[#64748B]">
                {step.detail}
              </p>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
