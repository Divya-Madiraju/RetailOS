import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiRequest } from "../api/client";
import { DataTable } from "../components/ui/DataTable";
import { KpiCard } from "../components/ui/KpiCard";
import { StatusBadge } from "../components/ui/StatusBadge";
import type {
  BranchComparisonRow,
  InventoryAlert,
  InventoryValuation,
  ProfitAndLossReport,
} from "../types/api";

export function OverviewPage() {
  const [pnl, setPnl] = useState<ProfitAndLossReport | null>(null);
  const [valuation, setValuation] = useState<InventoryValuation | null>(null);
  const [alerts, setAlerts] = useState<InventoryAlert[]>([]);
  const [branches, setBranches] = useState<BranchComparisonRow[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [pnlRes, valRes, alertRes, branchRes] = await Promise.all([
          apiRequest<ProfitAndLossReport>("/finance/pnl").catch(() => null),
          apiRequest<InventoryValuation>("/inventory/valuation").catch(() => null),
          apiRequest<InventoryAlert[]>("/inventory/alerts").catch(() => []),
          apiRequest<BranchComparisonRow[]>("/stores/branches/comparison").catch(() => []),
        ]);
        if (!active) return;
        setPnl(pnlRes);
        setValuation(valRes);
        setAlerts(alertRes);
        setBranches(branchRes);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Failed to load overview");
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  const branchChartData = branches.map((b) => ({
    branch: b.branch_code,
    netRevenue: Number(b.total_net_revenue),
    transactions: b.total_transactions,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Executive Store Overview</h1>
          <p className="text-sm text-slate-500">
            Live multi-branch financial performance, inventory valuation, and operational alerts.
          </p>
        </div>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Net Revenue"
          value={`$${pnl?.net_revenue ?? "0.00"}`}
          subtext={`Gross Margin: ${pnl?.gross_margin_pct ?? "0.00"}%`}
          tone="teal"
        />
        <KpiCard
          label="Net Operating Income"
          value={`$${pnl?.net_operating_income ?? "0.00"}`}
          subtext={`OpEx: $${pnl?.operating_expenses ?? "0.00"}`}
        />
        <KpiCard
          label="Inventory Cost Value"
          value={`$${valuation?.total_cost_value ?? "0.00"}`}
          subtext={`${valuation?.total_units ?? 0} units across ${valuation?.total_skus ?? 0} SKUs`}
        />
        <KpiCard
          label="Active Stock Alerts"
          value={alerts.length}
          subtext="Low stock, overstock & expiry watches"
          tone={alerts.length > 0 ? "amber" : "default"}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-md border border-slate-200 bg-white p-4 lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Branch Net Revenue Comparison</h2>
            <span className="text-xs text-slate-500">{branches.length} branches</span>
          </div>
          {branchChartData.length === 0 ? (
            <div className="flex h-60 items-center justify-center text-sm text-slate-400">
              Record branch sales or snapshots to view branch revenue comparison.
            </div>
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={branchChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="branch" tick={{ fontSize: 12, fill: "#475569" }} />
                  <YAxis tick={{ fontSize: 12, fill: "#475569" }} />
                  <Tooltip />
                  <Bar dataKey="netRevenue" fill="#0f766e" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-md border border-slate-200 bg-white p-4">
          <h2 className="mb-3 text-sm font-semibold text-slate-900">P&amp;L Breakdown</h2>
          <dl className="space-y-2.5 text-sm">
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-500">Gross Sales</dt>
              <dd className="font-medium tabular-nums">${pnl?.gross_sales_revenue ?? "0.00"}</dd>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-500">Refunds &amp; Returns</dt>
              <dd className="font-medium text-rose-700 tabular-nums">
                -${pnl?.refunds_and_returns ?? "0.00"}
              </dd>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-500">Estimated COGS</dt>
              <dd className="font-medium tabular-nums">${pnl?.estimated_cogs ?? "0.00"}</dd>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <dt className="text-slate-500">Gross Profit</dt>
              <dd className="font-semibold text-teal-800 tabular-nums">
                ${pnl?.gross_profit ?? "0.00"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Net Tax Liability</dt>
              <dd className="font-medium tabular-nums">${pnl?.net_tax_liability ?? "0.00"}</dd>
            </div>
          </dl>
        </div>
      </div>

      <div>
        <h2 className="mb-2.5 text-sm font-semibold text-slate-900">
          Operational Inventory Alerts
        </h2>
        <DataTable
          rows={alerts.slice(0, 10)}
          rowKey={(a) => `${a.alert_type}-${a.warehouse_id}-${a.variant_id}-${a.detail}`}
          emptyMessage="All SKU stock levels and expiry windows are healthy."
          columns={[
            { key: "type", header: "Alert", render: (a) => <StatusBadge status={a.alert_type} /> },
            {
              key: "sku",
              header: "SKU",
              render: (a) => <span className="font-mono text-xs">{a.sku}</span>,
            },
            { key: "product", header: "Product", render: (a) => a.product_name },
            {
              key: "qty",
              header: "On Hand",
              align: "right",
              render: (a) => a.quantity_on_hand,
            },
            { key: "detail", header: "Detail", render: (a) => a.detail },
          ]}
        />
      </div>
    </div>
  );
}
