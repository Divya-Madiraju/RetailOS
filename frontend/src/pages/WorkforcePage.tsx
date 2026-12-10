import { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { DataTable } from "../components/ui/DataTable";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { BranchComparisonRow } from "../types/api";

interface EmployeeProfile {
  id: string;
  employee_code: string;
  job_title: string;
  department: string;
  employment_type: string;
  hourly_rate: string;
  status: string;
}

interface PayrollRecord {
  id: string;
  employee_id: string;
  period_start: string;
  period_end: string;
  regular_hours: string;
  overtime_hours: string;
  gross_pay: string;
  net_pay: string;
  status: string;
}

export function WorkforcePage() {
  const [branches, setBranches] = useState<BranchComparisonRow[]>([]);
  const [employees, setEmployees] = useState<EmployeeProfile[]>([]);
  const [payrolls, setPayrolls] = useState<PayrollRecord[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const [brRes, empRes, payRes] = await Promise.all([
          apiRequest<BranchComparisonRow[]>("/stores/branches/comparison").catch(() => []),
          apiRequest<EmployeeProfile[]>("/workforce/employees").catch(() => []),
          apiRequest<PayrollRecord[]>("/workforce/payroll").catch(() => []),
        ]);
        setBranches(brRes);
        setEmployees(empRes);
        setPayrolls(payRes);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load workforce data");
      }
    }
    void load();
  }, []);

  return (
    <div className="space-y-6">
      <div className="border-b border-slate-200 pb-4">
        <h1 className="text-xl font-semibold text-slate-900">
          Multi-Store Operations &amp; Workforce
        </h1>
        <p className="text-sm text-slate-500">
          Branch performance benchmarking, employee directory, and payroll statements.
        </p>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div>
        <h2 className="mb-2 text-sm font-semibold text-slate-900">Branch Performance Comparison</h2>
        <DataTable
          rows={branches}
          rowKey={(b) => b.branch_id}
          emptyMessage="No retail branches registered yet."
          columns={[
            {
              key: "code",
              header: "Code",
              render: (b) => <span className="font-mono text-xs">{b.branch_code}</span>,
            },
            { key: "name", header: "Branch Name", render: (b) => b.branch_name },
            { key: "type", header: "Format", render: (b) => b.store_type },
            {
              key: "rev",
              header: "Net Revenue",
              align: "right",
              render: (b) => `$${b.total_net_revenue}`,
            },
            {
              key: "basket",
              header: "Avg Basket",
              align: "right",
              render: (b) => `$${b.avg_basket_value}`,
            },
            {
              key: "conv",
              header: "Conversion",
              align: "right",
              render: (b) => `${b.conversion_rate_pct}%`,
            },
            {
              key: "sqft",
              header: "Rev / SqFt",
              align: "right",
              render: (b) => `$${b.revenue_per_sqft}`,
            },
          ]}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div>
          <h2 className="mb-2 text-sm font-semibold text-slate-900">Employee Roster</h2>
          <DataTable
            rows={employees}
            rowKey={(e) => e.id}
            emptyMessage="No employee profiles created yet."
            columns={[
              {
                key: "code",
                header: "Emp ID",
                render: (e) => <span className="font-mono text-xs">{e.employee_code}</span>,
              },
              { key: "title", header: "Title", render: (e) => e.job_title },
              { key: "dept", header: "Dept", render: (e) => e.department },
              { key: "rate", header: "Hourly", align: "right", render: (e) => `$${e.hourly_rate}` },
              { key: "status", header: "Status", render: (e) => <StatusBadge status={e.status} /> },
            ]}
          />
        </div>

        <div>
          <h2 className="mb-2 text-sm font-semibold text-slate-900">Payroll Runs</h2>
          <DataTable
            rows={payrolls}
            rowKey={(p) => p.id}
            emptyMessage="No payroll records generated yet."
            columns={[
              {
                key: "period",
                header: "Pay Period",
                render: (p) => `${p.period_start} → ${p.period_end}`,
              },
              {
                key: "hrs",
                header: "Hours (Reg/OT)",
                align: "right",
                render: (p) => `${p.regular_hours} / ${p.overtime_hours}`,
              },
              { key: "gross", header: "Gross", align: "right", render: (p) => `$${p.gross_pay}` },
              { key: "net", header: "Net Pay", align: "right", render: (p) => `$${p.net_pay}` },
              { key: "status", header: "Status", render: (p) => <StatusBadge status={p.status} /> },
            ]}
          />
        </div>
      </div>
    </div>
  );
}
