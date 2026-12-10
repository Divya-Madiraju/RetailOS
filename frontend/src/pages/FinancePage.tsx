import React, { useCallback, useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { apiRequest } from "../api/client";
import { DataTable } from "../components/ui/DataTable";
import { KpiCard } from "../components/ui/KpiCard";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { ProfitAndLossReport } from "../types/api";

interface Expense {
  id: string;
  category: string;
  vendor_name: string;
  amount: string;
  tax_amount: string;
  expense_date: string;
  description: string;
}

interface Invoice {
  id: string;
  invoice_number: string;
  status: string;
  grand_total: string;
  amount_paid: string;
  due_date: string | null;
}

export function FinancePage() {
  const [pnl, setPnl] = useState<ProfitAndLossReport | null>(null);
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [showExpenseModal, setShowExpenseModal] = useState(false);
  const [category, setCategory] = useState("rent");
  const [vendor, setVendor] = useState("");
  const [amount, setAmount] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [pnlRes, expRes, invRes] = await Promise.all([
        apiRequest<ProfitAndLossReport>("/finance/pnl"),
        apiRequest<Expense[]>("/finance/expenses"),
        apiRequest<Invoice[]>("/finance/invoices"),
      ]);
      setPnl(pnlRes);
      setExpenses(expRes);
      setInvoices(invRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load financial records");
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleAddExpense = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/finance/expenses", {
        method: "POST",
        body: JSON.stringify({
          category,
          vendor_name: vendor,
          amount,
          description,
        }),
      });
      setShowExpenseModal(false);
      setVendor("");
      setAmount("");
      setDescription("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record expense");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            Financial Operations &amp; P&amp;L Ledger
          </h1>
          <p className="text-sm text-slate-500">
            Live profit &amp; loss statement, tax summary, expense ledger, and customer invoices.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowExpenseModal(true)}
          className="inline-flex items-center gap-1.5 rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800"
        >
          <Plus className="h-3.5 w-3.5" />
          Record Expense
        </button>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <KpiCard label="Net Revenue" value={`$${pnl?.net_revenue ?? "0.00"}`} tone="teal" />
        <KpiCard label="Gross Profit" value={`$${pnl?.gross_profit ?? "0.00"}`} />
        <KpiCard label="Operating Expenses" value={`$${pnl?.operating_expenses ?? "0.00"}`} />
        <KpiCard
          label="Net Operating Income"
          value={`$${pnl?.net_operating_income ?? "0.00"}`}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div>
          <h2 className="mb-2 text-sm font-semibold text-slate-900">Expense Ledger</h2>
          <DataTable
            rows={expenses}
            rowKey={(e) => e.id}
            emptyMessage="No expenses recorded."
            columns={[
              { key: "date", header: "Date", render: (e) => e.expense_date },
              { key: "cat", header: "Category", render: (e) => <StatusBadge status={e.category} /> },
              { key: "vendor", header: "Vendor", render: (e) => e.vendor_name || "—" },
              { key: "amt", header: "Amount", align: "right", render: (e) => `$${e.amount}` },
            ]}
          />
        </div>

        <div>
          <h2 className="mb-2 text-sm font-semibold text-slate-900">Billing Invoices</h2>
          <DataTable
            rows={invoices}
            rowKey={(i) => i.id}
            emptyMessage="No invoices issued yet."
            columns={[
              {
                key: "num",
                header: "Invoice #",
                render: (i) => <span className="font-mono text-xs">{i.invoice_number}</span>,
              },
              { key: "status", header: "Status", render: (i) => <StatusBadge status={i.status} /> },
              {
                key: "total",
                header: "Total",
                align: "right",
                render: (i) => `$${i.grand_total}`,
              },
              {
                key: "paid",
                header: "Paid",
                align: "right",
                render: (i) => `$${i.amount_paid}`,
              },
            ]}
          />
        </div>
      </div>

      {showExpenseModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleAddExpense}
            className="w-full max-w-md rounded-md border border-slate-200 bg-white p-5 shadow-lg"
          >
            <h2 className="text-base font-semibold text-slate-900">Record Store Expense</h2>
            <div className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700">Category</label>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                >
                  <option value="rent">Rent</option>
                  <option value="utilities">Utilities</option>
                  <option value="payroll">Payroll</option>
                  <option value="marketing">Marketing</option>
                  <option value="logistics">Logistics</option>
                  <option value="shrinkage">Shrinkage</option>
                  <option value="misc">Misc</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Vendor Name</label>
                <input
                  value={vendor}
                  onChange={(e) => setVendor(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Amount ($)</label>
                <input
                  type="number"
                  step="0.01"
                  required
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm tabular-nums"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Description</label>
                <input
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowExpenseModal(false)}
                className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white"
              >
                Save Expense
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
