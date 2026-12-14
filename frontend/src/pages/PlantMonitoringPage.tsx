import { useState, type KeyboardEvent } from "react";
import {
  Boxes,
  ClipboardCheck,
  Cpu,
  PackageCheck,
  Users,
} from "lucide-react";
import { EmptyState } from "../components/common/EmptyState";
import { StatusBadge } from "../components/common/StatusBadge";
import { useCognis } from "../hooks/useCognisStore";
import { formatINR, formatTimestamp } from "../utils/formatters";

type MonitoringTabId =
  | "machines"
  | "inventory"
  | "workforce"
  | "quality"
  | "orders";

const TABS: Array<{
  id: MonitoringTabId;
  label: string;
  icon: typeof Cpu;
}> = [
  { id: "machines", label: "Machines", icon: Cpu },
  { id: "inventory", label: "Inventory", icon: Boxes },
  { id: "workforce", label: "Workforce", icon: Users },
  { id: "quality", label: "Quality", icon: ClipboardCheck },
  { id: "orders", label: "Customer Orders", icon: PackageCheck },
];

export function PlantMonitoringPage() {
  const { snapshot, machines, alerts } = useCognis();
  const [activeTab, setActiveTab] = useState<MonitoringTabId>("machines");

  const handleTabKeyDown = (
    e: KeyboardEvent<HTMLButtonElement>,
    idx: number
  ) => {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      setActiveTab(TABS[(idx + 1) % TABS.length].id);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      setActiveTab(TABS[(idx - 1 + TABS.length) % TABS.length].id);
    }
  };

  const inventory = snapshot?.inventory ?? [];
  const workforce = snapshot?.workforce ?? [];
  const quality = snapshot?.quality ?? [];
  const orders = snapshot?.customer_orders ?? [];

  const getEntityAlert = (entityId: string) =>
    alerts.find(
      (a) =>
        a.prediction.entity_id === entityId &&
        (a.status === "open" || a.status === "acknowledged")
    );

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#10243A]">
          Plant Monitoring
        </h1>
        <p className="mt-1 text-sm text-[#64748B]">
          Detailed operational status across machines, raw materials, shift staffing, quality inspections, and customer orders
        </p>
      </div>

      {/* Accessible Tablist */}
      <div className="border-b border-[#E2E8F0]">
        <div
          role="tablist"
          aria-label="Plant monitoring categories"
          className="flex flex-wrap gap-1"
        >
          {TABS.map(({ id, label, icon: Icon }, idx) => {
            const selected = activeTab === id;
            const count =
              id === "machines"
                ? machines.length
                : id === "inventory"
                  ? inventory.length
                  : id === "workforce"
                    ? workforce.length
                    : id === "quality"
                      ? quality.length
                      : orders.length;

            return (
              <button
                key={id}
                id={`tab-${id}`}
                type="button"
                role="tab"
                aria-selected={selected}
                tabIndex={selected ? 0 : -1}
                onClick={() => setActiveTab(id)}
                onKeyDown={(e) => handleTabKeyDown(e, idx)}
                className={`flex items-center gap-2 px-4 py-2.5 text-xs font-semibold transition ${
                  selected
                    ? "text-[#10243A]"
                    : "text-[#64748B] hover:text-[#10243A]"
                }`}
              >
                <Icon
                  className={`h-3.5 w-3.5 ${selected ? "text-[#0D9488]" : "text-[#64748B]"}`}
                  aria-hidden="true"
                />
                <span>{label}</span>
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-[#64748B]">
                  {count}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Machines Panel */}
      <div
        role="tabpanel"
        aria-labelledby="tab-machines"
        hidden={activeTab !== "machines"}
        className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]"
      >
        {machines.length === 0 ? (
          <EmptyState
            icon={<Cpu className="h-5 w-5" />}
            title="No Machine Telemetry Available"
            description="Machine sensor readings appear once connected to the backend."
          />
        ) : (
          <div
            tabIndex={0}
            role="region"
            aria-labelledby="machines-table-caption"
            className="table-wrapper"
          >
            <table className="w-full text-left text-sm">
              <caption
                id="machines-table-caption"
                className="pb-3 text-left text-xs text-[#64748B]"
              >
                Monitored machine sensor telemetry, maintenance hours, and AI risk state
              </caption>
              <thead className="border-b border-[#E2E8F0] text-xs font-medium text-[#64748B]">
                <tr>
                  <th scope="col" className="py-2.5 pr-3">Machine</th>
                  <th scope="col" className="py-2.5 pr-3">Line</th>
                  <th scope="col" className="py-2.5 pr-3">Status</th>
                  <th scope="col" className="py-2.5 pr-3">Temp</th>
                  <th scope="col" className="py-2.5 pr-3">Vibration</th>
                  <th scope="col" className="py-2.5 pr-3">Oper. Age</th>
                  <th scope="col" className="py-2.5 pr-3">Since Maint.</th>
                  <th scope="col" className="py-2.5 pr-3">Cycle Time</th>
                  <th scope="col" className="py-2.5">Machine Risk</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] text-xs">
                {machines.map((m) => {
                  const linkedAlert = getEntityAlert(m.machine_id);
                  const sensorWarning =
                    m.temperature_c >= 82 ||
                    m.vibration_mm_s >= 3.5 ||
                    m.hours_since_maintenance >= 300;
                  const riskLevel =
                    linkedAlert?.prediction.risk_level ??
                    (m.machine_status === "critical" || m.machine_status === "down"
                      ? "critical"
                      : sensorWarning
                        ? "medium"
                        : "low");

                  return (
                    <tr key={m.machine_id} className="hover:bg-[#F8FAFC]">
                      <th scope="row" className="py-3.5 pr-3 font-semibold text-[#10243A]">
                        {m.machine_id}
                      </th>
                      <td className="py-3.5 pr-3 text-[#64748B]">{m.production_line_id}</td>
                      <td className="py-3.5 pr-3">
                        <StatusBadge value={m.machine_status} />
                      </td>
                      <td
                        className={`py-3.5 pr-3 font-medium whitespace-nowrap ${
                          m.temperature_c >= 85
                            ? "text-red-700"
                            : m.temperature_c >= 80
                              ? "text-amber-700"
                              : "text-[#10243A]"
                        }`}
                      >
                        {m.temperature_c.toFixed(1)} °C
                      </td>
                      <td
                        className={`py-3.5 pr-3 font-medium whitespace-nowrap ${
                          m.vibration_mm_s >= 5.0
                            ? "text-red-700"
                            : m.vibration_mm_s >= 3.2
                              ? "text-amber-700"
                              : "text-[#10243A]"
                        }`}
                      >
                        {m.vibration_mm_s.toFixed(2)} mm/s
                      </td>
                      <td className="py-3.5 pr-3 text-[#64748B] whitespace-nowrap">
                        {m.operating_hours.toFixed(0)} h
                      </td>
                      <td
                        className={`py-3.5 pr-3 whitespace-nowrap ${
                          m.hours_since_maintenance >= 300
                            ? "font-medium text-amber-700"
                            : "text-[#64748B]"
                        }`}
                      >
                        {m.hours_since_maintenance.toFixed(1)} h
                      </td>
                      <td className="py-3.5 pr-3 text-[#64748B] whitespace-nowrap">
                        {m.cycle_time_seconds.toFixed(1)} s
                      </td>
                      <td className="py-3.5">
                        <div className="flex items-center gap-2">
                          <StatusBadge value={riskLevel} />
                          {linkedAlert?.prediction.probability !== null &&
                          linkedAlert?.prediction.probability !== undefined ? (
                            <span className="text-xs text-[#64748B] whitespace-nowrap">
                              est. {(linkedAlert.prediction.probability * 100).toFixed(0)}%
                            </span>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Inventory Panel */}
      <div
        role="tabpanel"
        aria-labelledby="tab-inventory"
        hidden={activeTab !== "inventory"}
        className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]"
      >
        {inventory.length === 0 ? (
          <EmptyState
            icon={<Boxes className="h-5 w-5" />}
            title="Inventory Snapshot Unavailable"
            description="Inventory levels populate once a full PlantSnapshot is returned."
          />
        ) : (
          <div
            tabIndex={0}
            role="region"
            aria-labelledby="inventory-table-caption"
            className="table-wrapper"
          >
            <table className="w-full text-left text-sm">
              <caption
                id="inventory-table-caption"
                className="pb-3 text-left text-xs text-[#64748B]"
              >
                Raw material stock levels, consumption rates, supplier ETA, and stockout runway
              </caption>
              <thead className="border-b border-[#E2E8F0] text-xs font-medium text-[#64748B]">
                <tr>
                  <th scope="col" className="py-2.5 pr-3">Material</th>
                  <th scope="col" className="py-2.5 pr-3">Line</th>
                  <th scope="col" className="py-2.5 pr-3">Available Qty</th>
                  <th scope="col" className="py-2.5 pr-3">Consumption</th>
                  <th scope="col" className="py-2.5 pr-3">Min Stock</th>
                  <th scope="col" className="py-2.5 pr-3">Replenish ETA</th>
                  <th scope="col" className="py-2.5 pr-3">Time to Stockout</th>
                  <th scope="col" className="py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] text-xs">
                {inventory.map((inv) => {
                  const hoursToStockout =
                    inv.hourly_consumption > 0
                      ? inv.available_quantity / inv.hourly_consumption
                      : null;
                  const gapRisk =
                    inv.available_quantity <= 0 ||
                    (hoursToStockout !== null &&
                      hoursToStockout < inv.replenishment_eta_hours)
                      ? hoursToStockout !== null && hoursToStockout <= 1
                        ? "critical"
                        : "high"
                      : inv.available_quantity <= inv.minimum_stock_level
                        ? "medium"
                        : "low";

                  return (
                    <tr key={inv.material_id} className="hover:bg-[#F8FAFC]">
                      <th scope="row" className="py-3.5 pr-3 font-semibold text-[#10243A]">
                        {inv.material_id}
                      </th>
                      <td className="py-3.5 pr-3 text-[#64748B]">{inv.production_line_id}</td>
                      <td className="py-3.5 pr-3 font-medium text-[#10243A]">
                        {inv.available_quantity.toFixed(1)} units
                      </td>
                      <td className="py-3.5 pr-3 text-[#64748B]">
                        {inv.hourly_consumption.toFixed(1)} units/hr
                      </td>
                      <td className="py-3.5 pr-3 text-[#64748B]">
                        {inv.minimum_stock_level.toFixed(1)} units
                      </td>
                      <td className="py-3.5 pr-3 text-[#64748B]">
                        {inv.replenishment_eta_hours.toFixed(1)} h
                      </td>
                      <td
                        className={`py-3.5 pr-3 font-medium ${
                          hoursToStockout !== null &&
                          hoursToStockout < inv.replenishment_eta_hours
                            ? "text-amber-700"
                            : "text-[#10243A]"
                        }`}
                      >
                        {hoursToStockout !== null
                          ? `${hoursToStockout.toFixed(2)} h`
                          : inv.available_quantity <= 0
                            ? "0.00 h (Depleted)"
                            : "Idle (0/hr)"}
                      </td>
                      <td className="py-3.5">
                        <StatusBadge value={gapRisk} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Workforce Panel */}
      <div
        role="tabpanel"
        aria-labelledby="tab-workforce"
        hidden={activeTab !== "workforce"}
        className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]"
      >
        {workforce.length === 0 ? (
          <EmptyState
            icon={<Users className="h-5 w-5" />}
            title="Workforce Data Unavailable"
            description="Shift staffing metrics populate once a full PlantSnapshot is returned."
          />
        ) : (
          <div
            tabIndex={0}
            role="region"
            aria-labelledby="workforce-table-caption"
            className="table-wrapper"
          >
            <table className="w-full text-left text-sm">
              <caption
                id="workforce-table-caption"
                className="pb-3 text-left text-xs text-[#64748B]"
              >
                Shift headcount availability, deficit, and capacity coverage ratio
              </caption>
              <thead className="border-b border-[#E2E8F0] text-xs font-medium text-[#64748B]">
                <tr>
                  <th scope="col" className="py-2.5 pr-3">Shift</th>
                  <th scope="col" className="py-2.5 pr-3">Line</th>
                  <th scope="col" className="py-2.5 pr-3">Required</th>
                  <th scope="col" className="py-2.5 pr-3">Available</th>
                  <th scope="col" className="py-2.5 pr-3">Availability Ratio</th>
                  <th scope="col" className="py-2.5 pr-3">Worker Deficit</th>
                  <th scope="col" className="py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] text-xs">
                {workforce.map((w) => {
                  const deficit = Math.max(0, w.required_workers - w.available_workers);
                  const ratio =
                    w.required_workers > 0
                      ? Math.min(1, w.available_workers / w.required_workers)
                      : 1;
                  const reduction = 1 - ratio;
                  const risk =
                    deficit === 0
                      ? "low"
                      : reduction >= 0.4 || w.available_workers === 0
                        ? "critical"
                        : reduction >= 0.2
                          ? "high"
                          : "medium";

                  return (
                    <tr
                      key={`${w.shift_id}-${w.production_line_id}`}
                      className="hover:bg-[#F8FAFC]"
                    >
                      <th scope="row" className="py-3.5 pr-3 font-semibold text-[#10243A]">
                        {w.shift_id}
                      </th>
                      <td className="py-3.5 pr-3 text-[#64748B]">{w.production_line_id}</td>
                      <td className="py-3.5 pr-3 text-[#64748B]">{w.required_workers}</td>
                      <td className="py-3.5 pr-3 font-medium text-[#10243A]">
                        {w.available_workers}
                      </td>
                      <td className="py-3.5 pr-3 text-[#10243A]">
                        {(ratio * 100).toFixed(1)}%
                      </td>
                      <td
                        className={`py-3.5 pr-3 font-medium ${
                          deficit > 0 ? "text-amber-700" : "text-[#64748B]"
                        }`}
                      >
                        {deficit > 0 ? `-${deficit} workers` : "0"}
                      </td>
                      <td className="py-3.5">
                        <StatusBadge value={risk} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Quality Panel */}
      <div
        role="tabpanel"
        aria-labelledby="tab-quality"
        hidden={activeTab !== "quality"}
        className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]"
      >
        {quality.length === 0 ? (
          <EmptyState
            icon={<ClipboardCheck className="h-5 w-5" />}
            title="Quality Readings Unavailable"
            description="Line inspection counts and defect rates appear once a PlantSnapshot is returned."
          />
        ) : (
          <div
            tabIndex={0}
            role="region"
            aria-labelledby="quality-table-caption"
            className="table-wrapper"
          >
            <table className="w-full text-left text-sm">
              <caption
                id="quality-table-caption"
                className="pb-3 text-left text-xs text-[#64748B]"
              >
                Production line inspection counts and defect rates (3.0% nominal limit)
              </caption>
              <thead className="border-b border-[#E2E8F0] text-xs font-medium text-[#64748B]">
                <tr>
                  <th scope="col" className="py-2.5 pr-3">Line</th>
                  <th scope="col" className="py-2.5 pr-3">Inspected</th>
                  <th scope="col" className="py-2.5 pr-3">Rejected</th>
                  <th scope="col" className="py-2.5 pr-3">Defect Rate</th>
                  <th scope="col" className="py-2.5 pr-3">Last Inspection</th>
                  <th scope="col" className="py-2.5">Quality Risk</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] text-xs">
                {quality.map((q) => {
                  const risk =
                    q.defect_rate > 0.08
                      ? "critical"
                      : q.defect_rate > 0.05
                        ? "high"
                        : q.defect_rate > 0.03
                          ? "medium"
                          : "low";

                  return (
                    <tr key={q.production_line_id} className="hover:bg-[#F8FAFC]">
                      <th scope="row" className="py-3.5 pr-3 font-semibold text-[#10243A]">
                        {q.production_line_id}
                      </th>
                      <td className="py-3.5 pr-3 text-[#10243A]">{q.inspected_units} units</td>
                      <td className="py-3.5 pr-3 font-medium text-[#10243A]">
                        {q.rejected_units} units
                      </td>
                      <td
                        className={`py-3.5 pr-3 font-semibold ${
                          q.defect_rate > 0.05
                            ? "text-red-700"
                            : q.defect_rate > 0.03
                              ? "text-amber-700"
                              : "text-emerald-700"
                        }`}
                      >
                        {(q.defect_rate * 100).toFixed(2)}%
                      </td>
                      <td className="py-3.5 pr-3 text-[#64748B]">
                        {formatTimestamp(q.timestamp)}
                      </td>
                      <td className="py-3.5">
                        <StatusBadge value={risk} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Customer Orders Panel */}
      <div
        role="tabpanel"
        aria-labelledby="tab-orders"
        hidden={activeTab !== "orders"}
        className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(16,36,58,0.04)]"
      >
        {orders.length === 0 ? (
          <EmptyState
            icon={<PackageCheck className="h-5 w-5" />}
            title="Customer Order Book Unavailable"
            description="Order backlog and delivery deadlines populate once a PlantSnapshot is returned."
          />
        ) : (
          <div
            tabIndex={0}
            role="region"
            aria-labelledby="orders-table-caption"
            className="table-wrapper"
          >
            <table className="w-full text-left text-sm">
              <caption
                id="orders-table-caption"
                className="pb-3 text-left text-xs text-[#64748B]"
              >
                Active customer orders, contractual deadlines, penalty exposure, and disruption links
              </caption>
              <thead className="border-b border-[#E2E8F0] text-xs font-medium text-[#64748B]">
                <tr>
                  <th scope="col" className="py-2.5 pr-3">Order ID</th>
                  <th scope="col" className="py-2.5 pr-3">Line</th>
                  <th scope="col" className="py-2.5 pr-3">Remaining / Total</th>
                  <th scope="col" className="py-2.5 pr-3">Deadline</th>
                  <th scope="col" className="py-2.5 pr-3">Priority</th>
                  <th scope="col" className="py-2.5 pr-3">Delay Penalty</th>
                  <th scope="col" className="py-2.5">Projected Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] text-xs">
                {orders.map((ord) => {
                  const impactingAlert = alerts.find(
                    (a) =>
                      (a.status === "open" || a.status === "acknowledged") &&
                      a.business_impact.affected_customer_orders.includes(ord.order_id)
                  );
                  return (
                    <tr key={ord.order_id} className="hover:bg-[#F8FAFC]">
                      <th scope="row" className="py-3.5 pr-3 font-semibold text-[#10243A]">
                        {ord.order_id}
                      </th>
                      <td className="py-3.5 pr-3 text-[#64748B]">{ord.production_line_id}</td>
                      <td className="py-3.5 pr-3 text-[#10243A]">
                        {ord.remaining_quantity} / {ord.quantity} units
                      </td>
                      <td className="py-3.5 pr-3 text-[#64748B]">
                        {formatTimestamp(ord.delivery_deadline)}
                      </td>
                      <td className="py-3.5 pr-3">
                        <StatusBadge value={ord.priority} />
                      </td>
                      <td className="py-3.5 pr-3 font-medium text-[#10243A]">
                        {formatINR(ord.delay_penalty)}
                      </td>
                      <td className="py-3.5">
                        {impactingAlert ? (
                          <span className="font-medium text-amber-700">
                            At risk via {impactingAlert.prediction.entity_id} (est.{" "}
                            {impactingAlert.business_impact.estimated_downtime_hours.toFixed(1)}h)
                          </span>
                        ) : (
                          <span className="text-[#64748B]">On schedule</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
