import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Check, X } from "lucide-react";
import { apiRequest } from "../api/client";
import { DataTable } from "../components/ui/DataTable";
import { KpiCard } from "../components/ui/KpiCard";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { PaginatedResponse } from "../types/api";

interface SalesOrder {
  id: string;
  order_number: string;
  channel: string;
  status: string;
  grand_total: string;
  ordered_at: string;
}

interface ReturnRequest {
  id: string;
  return_number: string;
  reason_category: string;
  resolution_type: string;
  status: string;
  refund_amount: string;
  is_suspicious: boolean;
  suspicious_reason: string;
}

interface ReturnAnalytics {
  total_returns: number;
  approved_or_completed: number;
  suspicious_count: number;
  total_refund_value: string;
}

export function SalesReturnsPage() {
  const [tab, setTab] = useState<"orders" | "returns">("orders");
  const [orders, setOrders] = useState<SalesOrder[]>([]);
  const [returns, setReturns] = useState<ReturnRequest[]>([]);
  const [retStats, setRetStats] = useState<ReturnAnalytics | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [ordRes, retRes, statRes] = await Promise.all([
        apiRequest<PaginatedResponse<SalesOrder>>("/sales/orders?page_size=30"),
        apiRequest<PaginatedResponse<ReturnRequest>>("/sales/returns?page_size=30"),
        apiRequest<ReturnAnalytics>("/sales/returns/analytics"),
      ]);
      setOrders(ordRes.items);
      setReturns(retRes.items);
      setRetStats(statRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sales & returns");
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleStatusChange = async (orderId: string, nextStatus: string) => {
    try {
      await apiRequest(`/sales/orders/${orderId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status");
    }
  };

  const handleReturnDecision = async (returnId: string, approve: boolean) => {
    try {
      await apiRequest(`/sales/returns/${returnId}/decision?approve=${approve}`, {
        method: "POST",
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to process return decision");
    }
  };

  return (
    <div className="space-y-5">
      <div className="border-b border-slate-200 pb-4">
        <h1 className="text-xl font-semibold text-slate-900">
          Omnichannel Sales &amp; Returns Queue
        </h1>
        <p className="text-sm text-slate-500">
          Track order fulfillment status, inspect customer returns, and review anomaly-flagged
          refund requests.
        </p>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <KpiCard label="Sales Orders" value={orders.length} />
        <KpiCard label="Total Returns" value={retStats?.total_returns ?? 0} />
        <KpiCard
          label="Suspicious Flagged"
          value={retStats?.suspicious_count ?? 0}
          tone={(retStats?.suspicious_count ?? 0) > 0 ? "rose" : "default"}
        />
        <KpiCard
          label="Completed Refunds"
          value={`$${retStats?.total_refund_value ?? "0.00"}`}
        />
      </div>

      <div className="flex gap-2 border-b border-slate-200">
        <button
          type="button"
          onClick={() => setTab("orders")}
          className={`border-b-2 px-3 py-2 text-sm font-medium ${
            tab === "orders"
              ? "border-teal-700 text-teal-800"
              : "border-transparent text-slate-500"
          }`}
        >
          Sales Orders ({orders.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("returns")}
          className={`border-b-2 px-3 py-2 text-sm font-medium ${
            tab === "returns"
              ? "border-teal-700 text-teal-800"
              : "border-transparent text-slate-500"
          }`}
        >
          Returns &amp; Approvals ({returns.length})
        </button>
      </div>

      {tab === "orders" ? (
        <DataTable
          rows={orders}
          rowKey={(o) => o.id}
          emptyMessage="No sales orders recorded yet."
          columns={[
            {
              key: "num",
              header: "Order #",
              render: (o) => <span className="font-mono text-xs">{o.order_number}</span>,
            },
            { key: "channel", header: "Channel", render: (o) => o.channel.toUpperCase() },
            {
              key: "total",
              header: "Grand Total",
              align: "right",
              render: (o) => `$${o.grand_total}`,
            },
            { key: "status", header: "Status", render: (o) => <StatusBadge status={o.status} /> },
            {
              key: "action",
              header: "Update Stage",
              render: (o) => (
                <select
                  value={o.status}
                  disabled={o.status === "cancelled"}
                  onChange={(e) => void handleStatusChange(o.id, e.target.value)}
                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                >
                  <option value="pending">pending</option>
                  <option value="confirmed">confirmed</option>
                  <option value="packed">packed</option>
                  <option value="shipped">shipped</option>
                  <option value="delivered">delivered</option>
                  <option value="cancelled">cancelled</option>
                </select>
              ),
            },
          ]}
        />
      ) : (
        <DataTable
          rows={returns}
          rowKey={(r) => r.id}
          emptyMessage="No return requests submitted."
          columns={[
            {
              key: "num",
              header: "Return #",
              render: (r) => <span className="font-mono text-xs">{r.return_number}</span>,
            },
            {
              key: "reason",
              header: "Reason",
              render: (r) => r.reason_category.replace(/_/g, " "),
            },
            {
              key: "amt",
              header: "Refund",
              align: "right",
              render: (r) => `$${r.refund_amount}`,
            },
            {
              key: "risk",
              header: "Risk Screening",
              render: (r) =>
                r.is_suspicious ? (
                  <span className="inline-flex items-center gap-1 rounded border border-rose-200 bg-rose-50 px-2 py-0.5 text-xs text-rose-700">
                    <AlertTriangle className="h-3 w-3" />
                    {r.suspicious_reason || "Flagged"}
                  </span>
                ) : (
                  <span className="text-xs text-slate-500">Clear</span>
                ),
            },
            { key: "status", header: "Status", render: (r) => <StatusBadge status={r.status} /> },
            {
              key: "actions",
              header: "Decision",
              render: (r) =>
                r.status === "requested" ? (
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={() => void handleReturnDecision(r.id, true)}
                      className="inline-flex items-center gap-1 rounded bg-teal-700 px-2 py-1 text-xs text-white"
                    >
                      <Check className="h-3 w-3" /> Approve
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleReturnDecision(r.id, false)}
                      className="inline-flex items-center gap-1 rounded border border-rose-300 px-2 py-1 text-xs text-rose-700"
                    >
                      <X className="h-3 w-3" /> Reject
                    </button>
                  </div>
                ) : (
                  <span className="text-xs text-slate-400">Processed</span>
                ),
            },
          ]}
        />
      )}
    </div>
  );
}
