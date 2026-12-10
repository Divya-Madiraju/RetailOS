import React, { useCallback, useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { apiRequest } from "../api/client";
import { DataTable } from "../components/ui/DataTable";
import { KpiCard } from "../components/ui/KpiCard";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { Customer, PaginatedResponse } from "../types/api";

interface CrmSummary {
  total_customers: number;
  repeat_customers: number;
  repeat_purchase_rate_pct: string;
  average_lifetime_value: string;
}

export function CRMPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [summary, setSummary] = useState<CrmSummary | null>(null);
  const [search, setSearch] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const qs = new URLSearchParams({ page_size: "40" });
      if (search.trim()) qs.set("search", search.trim());
      const [custRes, sumRes] = await Promise.all([
        apiRequest<PaginatedResponse<Customer>>(`/crm/customers?${qs.toString()}`),
        apiRequest<CrmSummary>("/crm/customers/summary"),
      ]);
      setCustomers(custRes.items);
      setSummary(sumRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load CRM data");
    }
  }, [search]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/crm/customers", {
        method: "POST",
        body: JSON.stringify({ full_name: fullName, email, phone }),
      });
      setShowCreate(false);
      setFullName("");
      setEmail("");
      setPhone("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to register customer");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            Customers, Loyalty &amp; Retention
          </h1>
          <p className="text-sm text-slate-500">
            Customer profiles, reward point balances, loyalty tiers, and lifetime value.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-1.5 rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800"
        >
          <Plus className="h-3.5 w-3.5" />
          New Customer
        </button>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <KpiCard label="Total Customers" value={summary?.total_customers ?? 0} />
        <KpiCard label="Repeat Buyers" value={summary?.repeat_customers ?? 0} />
        <KpiCard
          label="Repeat Purchase Rate"
          value={`${summary?.repeat_purchase_rate_pct ?? "0.00"}%`}
        />
        <KpiCard
          label="Avg Lifetime Value"
          value={`$${summary?.average_lifetime_value ?? "0.00"}`}
          tone="teal"
        />
      </div>

      <input
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        placeholder="Search by name, email, phone, or code..."
        className="w-80 rounded border border-slate-300 bg-white px-3 py-1.5 text-sm focus:border-teal-600 focus:outline-none"
      />

      <DataTable
        rows={customers}
        rowKey={(c) => c.id}
        emptyMessage="No customers registered yet."
        columns={[
          {
            key: "code",
            header: "Code",
            render: (c) => <span className="font-mono text-xs">{c.customer_code}</span>,
          },
          { key: "name", header: "Customer", render: (c) => c.full_name },
          { key: "contact", header: "Email / Phone", render: (c) => c.email || c.phone || "—" },
          { key: "tier", header: "Tier", render: (c) => <StatusBadge status={c.loyalty_tier} /> },
          {
            key: "pts",
            header: "Points",
            align: "right",
            render: (c) => c.loyalty_points_balance,
          },
          {
            key: "clv",
            header: "Lifetime Spend",
            align: "right",
            render: (c) => `$${c.lifetime_spend}`,
          },
          { key: "orders", header: "Orders", align: "right", render: (c) => c.order_count },
        ]}
      />

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleCreate}
            className="w-full max-w-md rounded-md border border-slate-200 bg-white p-5 shadow-lg"
          >
            <h2 className="text-base font-semibold text-slate-900">Register Customer</h2>
            <div className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700">Full Name</label>
                <input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Email</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Phone</label>
                <input
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowCreate(false)}
                className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white"
              >
                Save Customer
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
