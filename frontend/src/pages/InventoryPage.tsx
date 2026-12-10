import React, { useCallback, useEffect, useState } from "react";
import { ArrowLeftRight, Plus } from "lucide-react";
import { apiRequest } from "../api/client";
import { DataTable } from "../components/ui/DataTable";
import { KpiCard } from "../components/ui/KpiCard";
import { StatusBadge } from "../components/ui/StatusBadge";
import type {
  InventoryAlert,
  InventoryBalance,
  InventoryValuation,
  PaginatedResponse,
  Product,
  Warehouse,
} from "../types/api";

export function InventoryPage() {
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [selectedWhId, setSelectedWhId] = useState("");
  const [balances, setBalances] = useState<InventoryBalance[]>([]);
  const [alerts, setAlerts] = useState<InventoryAlert[]>([]);
  const [valuation, setValuation] = useState<InventoryValuation | null>(null);
  const [products, setProducts] = useState<Product[]>([]);
  const [tab, setTab] = useState<"balances" | "alerts">("balances");

  const [showAdjust, setShowAdjust] = useState(false);
  const [adjVariantId, setAdjVariantId] = useState("");
  const [adjDelta, setAdjDelta] = useState("10");
  const [adjType, setAdjType] = useState<"receive" | "adjustment" | "damage">("receive");
  const [adjNotes, setAdjNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const whParam = selectedWhId ? `?warehouse_id=${selectedWhId}` : "";
      const [whRes, balRes, alertRes, valRes, prodRes] = await Promise.all([
        apiRequest<Warehouse[]>("/inventory/warehouses"),
        apiRequest<PaginatedResponse<InventoryBalance>>(
          `/inventory/balances${whParam ? `${whParam}&page_size=50` : "?page_size=50"}`
        ),
        apiRequest<InventoryAlert[]>("/inventory/alerts"),
        apiRequest<InventoryValuation>(`/inventory/valuation${whParam}`),
        apiRequest<PaginatedResponse<Product>>("/catalog/products?page_size=100"),
      ]);
      setWarehouses(whRes);
      setBalances(balRes.items);
      setAlerts(alertRes);
      setValuation(valRes);
      setProducts(prodRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load inventory");
    }
  }, [selectedWhId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const variantMap = new Map<string, { sku: string; name: string }>();
  for (const p of products) {
    for (const v of p.variants) {
      variantMap.set(v.id, { sku: v.sku, name: `${p.name} — ${v.name}` });
    }
  }

  const handleAdjust = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const targetWh = selectedWhId || warehouses[0]?.id;
      if (!targetWh) throw new Error("Create a warehouse first.");
      await apiRequest("/inventory/adjust", {
        method: "POST",
        body: JSON.stringify({
          warehouse_id: targetWh,
          variant_id: adjVariantId,
          quantity_delta: Number(adjDelta),
          movement_type: adjType,
          notes: adjNotes,
        }),
      });
      setShowAdjust(false);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Adjustment failed");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            Inventory &amp; Multi-Warehouse Control
          </h1>
          <p className="text-sm text-slate-500">
            Real-time stock balances, weighted-average costing, expiry watches, and adjustments.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={selectedWhId}
            onChange={(e) => setSelectedWhId(e.target.value)}
            className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All Warehouses</option>
            {warehouses.map((w) => (
              <option key={w.id} value={w.id}>
                {w.code} — {w.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => setShowAdjust(true)}
            className="inline-flex items-center gap-1.5 rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800"
          >
            <Plus className="h-3.5 w-3.5" />
            Receive / Adjust Stock
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <KpiCard label="Active SKUs" value={valuation?.total_skus ?? 0} />
        <KpiCard label="Total Units" value={valuation?.total_units ?? 0} />
        <KpiCard label="Cost Valuation" value={`$${valuation?.total_cost_value ?? "0.00"}`} />
        <KpiCard
          label="Retail Valuation"
          value={`$${valuation?.total_retail_value ?? "0.00"}`}
          subtext={`Margin: $${valuation?.potential_gross_margin ?? "0.00"}`}
          tone="teal"
        />
      </div>

      <div className="flex gap-2 border-b border-slate-200">
        <button
          type="button"
          onClick={() => setTab("balances")}
          className={`border-b-2 px-3 py-2 text-sm font-medium ${
            tab === "balances"
              ? "border-teal-700 text-teal-800"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          Stock Balances ({balances.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("alerts")}
          className={`border-b-2 px-3 py-2 text-sm font-medium ${
            tab === "alerts"
              ? "border-teal-700 text-teal-800"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          Low Stock &amp; Expiry Alerts ({alerts.length})
        </button>
      </div>

      {tab === "balances" ? (
        <DataTable
          rows={balances}
          rowKey={(b) => b.id}
          emptyMessage="No stock balances recorded yet."
          columns={[
            {
              key: "sku",
              header: "SKU",
              render: (b) => (
                <span className="font-mono text-xs">{variantMap.get(b.variant_id)?.sku || b.variant_id}</span>
              ),
            },
            {
              key: "name",
              header: "Item",
              render: (b) => variantMap.get(b.variant_id)?.name || "Variant",
            },
            {
              key: "wh",
              header: "Warehouse",
              render: (b) =>
                warehouses.find((w) => w.id === b.warehouse_id)?.code || b.warehouse_id,
            },
            {
              key: "on_hand",
              header: "On Hand",
              align: "right",
              render: (b) => b.quantity_on_hand,
            },
            {
              key: "avail",
              header: "Available",
              align: "right",
              render: (b) => b.quantity_available,
            },
            {
              key: "cost",
              header: "Avg Cost",
              align: "right",
              render: (b) => `$${Number(b.avg_unit_cost).toFixed(2)}`,
            },
          ]}
        />
      ) : (
        <DataTable
          rows={alerts}
          rowKey={(a) => `${a.alert_type}-${a.warehouse_id}-${a.variant_id}-${a.detail}`}
          emptyMessage="No active low-stock, overstock, or expiry alerts."
          columns={[
            { key: "type", header: "Alert", render: (a) => <StatusBadge status={a.alert_type} /> },
            { key: "sku", header: "SKU", render: (a) => <span className="font-mono text-xs">{a.sku}</span> },
            { key: "product", header: "Product", render: (a) => a.product_name },
            { key: "qty", header: "Qty", align: "right", render: (a) => a.quantity_on_hand },
            { key: "detail", header: "Detail", render: (a) => a.detail },
          ]}
        />
      )}

      {showAdjust && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleAdjust}
            className="w-full max-w-md rounded-md border border-slate-200 bg-white p-5 shadow-lg"
          >
            <div className="flex items-center gap-2 text-base font-semibold text-slate-900">
              <ArrowLeftRight className="h-4 w-4 text-teal-700" />
              <span>Receive or Adjust Inventory</span>
            </div>
            <div className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700">SKU Variant</label>
                <select
                  required
                  value={adjVariantId}
                  onChange={(e) => setAdjVariantId(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                >
                  <option value="">Select SKU...</option>
                  {Array.from(variantMap.entries()).map(([id, info]) => (
                    <option key={id} value={id}>
                      {info.sku} — {info.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700">Movement Type</label>
                  <select
                    value={adjType}
                    onChange={(e) =>
                      setAdjType(e.target.value as "receive" | "adjustment" | "damage")
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                  >
                    <option value="receive">Receive Stock</option>
                    <option value="adjustment">Adjustment</option>
                    <option value="damage">Damage / Shrinkage</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">Quantity Delta</label>
                  <input
                    type="number"
                    required
                    value={adjDelta}
                    onChange={(e) => setAdjDelta(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm tabular-nums"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Notes</label>
                <input
                  value={adjNotes}
                  onChange={(e) => setAdjNotes(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowAdjust(false)}
                className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white"
              >
                Apply Movement
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
