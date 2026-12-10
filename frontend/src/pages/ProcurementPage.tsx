import React, { useCallback, useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { apiRequest } from "../api/client";
import { DataTable } from "../components/ui/DataTable";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { PaginatedResponse, SupplierScorecard } from "../types/api";

interface PurchaseOrder {
  id: string;
  po_number: string;
  supplier_id: string;
  status: string;
  total_amount: string;
  expected_delivery_date: string | null;
}

export function ProcurementPage() {
  const [scorecards, setScorecards] = useState<SupplierScorecard[]>([]);
  const [orders, setOrders] = useState<PurchaseOrder[]>([]);
  const [showNewSupplier, setShowNewSupplier] = useState(false);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [leadDays, setLeadDays] = useState("7");
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [scRes, poRes] = await Promise.all([
        apiRequest<SupplierScorecard[]>("/procurement/suppliers/scorecards"),
        apiRequest<PaginatedResponse<PurchaseOrder>>("/procurement/purchase-orders?page_size=30"),
      ]);
      setScorecards(scRes);
      setOrders(poRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load procurement");
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreateSupplier = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/procurement/suppliers", {
        method: "POST",
        body: JSON.stringify({
          code,
          name,
          email,
          lead_time_days: Number(leadDays || 7),
        }),
      });
      setShowNewSupplier(false);
      setCode("");
      setName("");
      setEmail("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to register supplier");
    }
  };

  const handleApprovePO = async (poId: string) => {
    await apiRequest(`/procurement/purchase-orders/${poId}/approve`, { method: "POST" });
    await loadData();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            Suppliers &amp; Procurement Pipeline
          </h1>
          <p className="text-sm text-slate-500">
            Vendor scorecards, on-time delivery tracking, and purchase order approvals.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowNewSupplier(true)}
          className="inline-flex items-center gap-1.5 rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800"
        >
          <Plus className="h-3.5 w-3.5" />
          Register Supplier
        </button>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div>
        <h2 className="mb-2 text-sm font-semibold text-slate-900">Supplier Performance Scorecards</h2>
        <DataTable
          rows={scorecards}
          rowKey={(s) => s.supplier_id}
          emptyMessage="No suppliers registered yet."
          columns={[
            {
              key: "code",
              header: "Code",
              render: (s) => <span className="font-mono text-xs">{s.supplier_code}</span>,
            },
            { key: "name", header: "Supplier", render: (s) => s.supplier_name },
            { key: "orders", header: "Orders", align: "right", render: (s) => s.total_orders },
            {
              key: "otd",
              header: "On-Time %",
              align: "right",
              render: (s) => `${s.on_time_delivery_rate_pct}%`,
            },
            {
              key: "fulfill",
              header: "Fulfillment %",
              align: "right",
              render: (s) => `${s.fulfillment_rate_pct}%`,
            },
            {
              key: "balance",
              header: "Outstanding",
              align: "right",
              render: (s) => `$${s.outstanding_balance}`,
            },
            {
              key: "score",
              header: "Score",
              align: "right",
              render: (s) => <span className="font-semibold text-teal-800">{s.performance_score}</span>,
            },
          ]}
        />
      </div>

      <div>
        <h2 className="mb-2 text-sm font-semibold text-slate-900">Purchase Orders</h2>
        <DataTable
          rows={orders}
          rowKey={(p) => p.id}
          emptyMessage="No purchase orders created yet."
          columns={[
            {
              key: "num",
              header: "PO #",
              render: (p) => <span className="font-mono text-xs">{p.po_number}</span>,
            },
            { key: "status", header: "Status", render: (p) => <StatusBadge status={p.status} /> },
            {
              key: "eta",
              header: "Expected Delivery",
              render: (p) => p.expected_delivery_date || "—",
            },
            {
              key: "amt",
              header: "Total",
              align: "right",
              render: (p) => `$${p.total_amount}`,
            },
            {
              key: "act",
              header: "Action",
              render: (p) =>
                p.status === "draft" ? (
                  <button
                    type="button"
                    onClick={() => void handleApprovePO(p.id)}
                    className="rounded bg-slate-900 px-2.5 py-1 text-xs text-white"
                  >
                    Approve &amp; Order
                  </button>
                ) : (
                  <span className="text-xs text-slate-400">—</span>
                ),
            },
          ]}
        />
      </div>

      {showNewSupplier && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleCreateSupplier}
            className="w-full max-w-md rounded-md border border-slate-200 bg-white p-5 shadow-lg"
          >
            <h2 className="text-base font-semibold text-slate-900">Register Supplier</h2>
            <div className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700">Supplier Code</label>
                <input
                  required
                  value={code}
                  onChange={(e) => setCode(e.target.value.toUpperCase())}
                  placeholder="SUP-001"
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Company Name</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Order Email</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Lead Time (Days)</label>
                <input
                  type="number"
                  value={leadDays}
                  onChange={(e) => setLeadDays(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowNewSupplier(false)}
                className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white"
              >
                Save Supplier
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
