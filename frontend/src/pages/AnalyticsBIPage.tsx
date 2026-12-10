import { useCallback, useEffect, useState } from "react";
import { Download, Play, ShieldAlert } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiRequest, getStoredToken } from "../api/client";
import { DataTable } from "../components/ui/DataTable";
import { KpiCard } from "../components/ui/KpiCard";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { PaginatedResponse, Product } from "../types/api";

interface ForecastResponse {
  model_name: string;
  horizon_days: number;
  mae: number;
  rmse: number;
  mape_pct: number;
  history_points: Array<{ date: string; actual: number }>;
  forecast_points: Array<{
    date: string;
    predicted: number;
    lower_bound: number;
    upper_bound: number;
  }>;
}

interface ProductPerfRow {
  variant_id: string;
  sku: string;
  product_name: string;
  units_sold: number;
  revenue: number;
  gross_profit: number;
  gross_margin_pct: number;
  abc_class: string;
}

interface InventoryOptRow {
  variant_id: string;
  sku: string;
  on_hand: number;
  avg_daily_demand: number;
  safety_stock: number;
  suggested_reorder_point: number;
  economic_order_qty: number;
  days_of_supply: number;
  reorder_recommended: boolean;
}

interface FraudCase {
  id: string;
  entity_type: string;
  entity_id: string;
  risk_score: number;
  severity: string;
  status: string;
  explanation_factors: string[];
}

export function AnalyticsBIPage() {
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [horizon, setHorizon] = useState(14);
  const [perf, setPerf] = useState<ProductPerfRow[]>([]);
  const [optRows, setOptRows] = useState<InventoryOptRow[]>([]);
  const [fraudCases, setFraudCases] = useState<FraudCase[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [simVariantId, setSimVariantId] = useState("");
  const [simResult, setSimResult] = useState<{
    recommended_price: number;
    max_projected_profit: number;
    scenarios: Array<{
      price_change_pct: number;
      simulated_price: number;
      projected_revenue: number;
      projected_profit: number;
    }>;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadBI = useCallback(async () => {
    try {
      const [fcRes, perfRes, optRes, prodRes] = await Promise.all([
        apiRequest<ForecastResponse>(`/intelligence/forecast/demand?horizon_days=${horizon}`, {
          method: "POST",
        }),
        apiRequest<ProductPerfRow[]>("/intelligence/products/performance"),
        apiRequest<InventoryOptRow[]>("/intelligence/inventory/optimization"),
        apiRequest<PaginatedResponse<Product>>("/catalog/products?page_size=50"),
      ]);
      setForecast(fcRes);
      setPerf(perfRes);
      setOptRows(optRes);
      setProducts(prodRes.items);
      if (!simVariantId && prodRes.items[0]?.variants[0]) {
        setSimVariantId(prodRes.items[0].variants[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load BI insights");
    }
  }, [horizon, simVariantId]);

  useEffect(() => {
    void loadBI();
  }, [loadBI]);

  const runFraudScan = async () => {
    const res = await apiRequest<FraudCase[]>("/intelligence/fraud/scan", { method: "POST" });
    setFraudCases(res);
  };

  const runPricingSim = async () => {
    if (!simVariantId) return;
    const res = await apiRequest<typeof simResult>("/intelligence/pricing/simulate", {
      method: "POST",
      body: JSON.stringify({ variant_id: simVariantId, baseline_units: 100, elasticity: -1.35 }),
    });
    setSimResult(res);
  };

  const handleDownloadXlsx = async () => {
    const token = getStoredToken();
    const res = await fetch("/api/v1/intelligence/reports/product-performance.xlsx", {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "retailos_product_performance.xlsx";
    a.click();
    URL.revokeObjectURL(url);
  };

  const chartData = [
    ...(forecast?.history_points.slice(-14).map((h) => ({
      date: h.date.slice(5),
      actual: h.actual,
      predicted: null as number | null,
    })) || []),
    ...(forecast?.forecast_points.map((f) => ({
      date: f.date.slice(5),
      actual: null as number | null,
      predicted: f.predicted,
    })) || []),
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            Business Intelligence &amp; Machine Learning Studio
          </h1>
          <p className="text-sm text-slate-500">
            Demand forecasting, ABC product profitability, EOQ optimization, pricing elasticity, and
            explainable fraud detection.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={horizon}
            onChange={(e) => setHorizon(Number(e.target.value))}
            className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
          >
            <option value={7}>7-Day Horizon</option>
            <option value={14}>14-Day Horizon</option>
            <option value={30}>30-Day Horizon</option>
          </select>
          <button
            type="button"
            onClick={() => void handleDownloadXlsx()}
            className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export Excel (.xlsx)
          </button>
          <button
            type="button"
            onClick={() => void runFraudScan()}
            className="inline-flex items-center gap-1.5 rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            Run Fraud Scan
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <KpiCard
          label="Forecast Model"
          value={forecast?.model_name.replace(/_/g, " ") ?? "—"}
          subtext={`MAE: ${forecast?.mae ?? 0} · MAPE: ${forecast?.mape_pct ?? 0}%`}
          tone="teal"
        />
        <KpiCard label="Tracked SKUs (ABC)" value={perf.length} />
        <KpiCard
          label="Reorder Alerts"
          value={optRows.filter((r) => r.reorder_recommended).length}
          tone="amber"
        />
        <KpiCard
          label="Fraud Investigations"
          value={fraudCases.length}
          tone={fraudCases.length > 0 ? "rose" : "default"}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-md border border-slate-200 bg-white p-4 lg:col-span-2">
          <h2 className="mb-3 text-sm font-semibold text-slate-900">
            Daily Demand Forecast (Actual vs Predicted Units)
          </h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#475569" }} />
                <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="actual" stroke="#0f172a" strokeWidth={2} dot={false} />
                <Line
                  type="monotone"
                  dataKey="predicted"
                  stroke="#0f766e"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-md border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Smart Pricing Simulator</h2>
            <button
              type="button"
              onClick={() => void runPricingSim()}
              className="inline-flex items-center gap-1 rounded bg-teal-700 px-2.5 py-1 text-xs text-white"
            >
              <Play className="h-3 w-3" /> Simulate
            </button>
          </div>
          <select
            value={simVariantId}
            onChange={(e) => setSimVariantId(e.target.value)}
            className="mt-3 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value="">Select SKU...</option>
            {products.flatMap((p) =>
              p.variants.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.sku} — {p.name} (${v.unit_price})
                </option>
              ))
            )}
          </select>
          {simResult ? (
            <div className="mt-3 space-y-2 text-xs">
              <div className="rounded bg-teal-50 p-2.5 text-teal-900 tabular-nums">
                Optimal Price: <strong>${simResult.recommended_price}</strong> · Max Projected
                Profit: <strong>${simResult.max_projected_profit}</strong>
              </div>
              <div className="max-h-40 overflow-y-auto divide-y divide-slate-100">
                {simResult.scenarios.map((s) => (
                  <div key={s.price_change_pct} className="flex justify-between py-1 tabular-nums">
                    <span>
                      {s.price_change_pct > 0 ? `+${s.price_change_pct}%` : `${s.price_change_pct}%`} ($
                      {s.simulated_price})
                    </span>
                    <span>Profit: ${s.projected_profit}</span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="mt-6 text-center text-xs text-slate-400">
              Select a SKU and run elasticity simulation.
            </p>
          )}
        </div>
      </div>

      <div>
        <h2 className="mb-2 text-sm font-semibold text-slate-900">
          Product ABC Performance &amp; Inventory EOQ Recommendations
        </h2>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <DataTable
            rows={perf}
            rowKey={(r) => r.variant_id}
            emptyMessage="No product performance records yet."
            columns={[
              { key: "abc", header: "ABC", render: (r) => <StatusBadge status={r.abc_class} /> },
              { key: "sku", header: "SKU", render: (r) => <span className="font-mono text-xs">{r.sku}</span> },
              { key: "units", header: "Sold", align: "right", render: (r) => r.units_sold },
              { key: "rev", header: "Revenue", align: "right", render: (r) => `$${r.revenue}` },
              { key: "margin", header: "Margin", align: "right", render: (r) => `${r.gross_margin_pct}%` },
            ]}
          />
          <DataTable
            rows={optRows}
            rowKey={(r) => `${r.variant_id}-${r.on_hand}`}
            emptyMessage="No warehouse inventory optimization items."
            columns={[
              { key: "sku", header: "SKU", render: (r) => <span className="font-mono text-xs">{r.sku}</span> },
              { key: "hand", header: "On Hand", align: "right", render: (r) => r.on_hand },
              { key: "rop", header: "Safety / ROP", align: "right", render: (r) => `${r.safety_stock} / ${r.suggested_reorder_point}` },
              { key: "eoq", header: "EOQ", align: "right", render: (r) => r.economic_order_qty },
              {
                key: "rec",
                header: "Reorder",
                render: (r) =>
                  r.reorder_recommended ? (
                    <StatusBadge status="low_stock" />
                  ) : (
                    <StatusBadge status="active" />
                  ),
              },
            ]}
          />
        </div>
      </div>

      {fraudCases.length > 0 && (
        <div>
          <h2 className="mb-2 text-sm font-semibold text-slate-900">
            Explainable Fraud Investigation Queue
          </h2>
          <DataTable
            rows={fraudCases}
            rowKey={(f) => f.id}
            columns={[
              { key: "sev", header: "Severity", render: (f) => <StatusBadge status={f.severity} /> },
              { key: "score", header: "Risk Score", align: "right", render: (f) => `${f.risk_score}/100` },
              { key: "type", header: "Entity", render: (f) => f.entity_type },
              {
                key: "factors",
                header: "Explainable Risk Factors",
                render: (f) => f.explanation_factors.join(" · "),
              },
              { key: "status", header: "Status", render: (f) => <StatusBadge status={f.status} /> },
            ]}
          />
        </div>
      )}
    </div>
  );
}
