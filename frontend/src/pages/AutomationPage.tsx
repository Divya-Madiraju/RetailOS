import React, { useCallback, useEffect, useState } from "react";
import { Check, Play, Plus, X } from "lucide-react";
import { apiRequest } from "../api/client";
import { DataTable } from "../components/ui/DataTable";
import { StatusBadge } from "../components/ui/StatusBadge";

interface AutomationRule {
  id: string;
  name: string;
  trigger_type: string;
  action_type: string;
  requires_approval: boolean;
  is_active: boolean;
}

interface ApprovalTask {
  id: string;
  action_type: string;
  title: string;
  status: string;
}

interface NotificationItem {
  id: string;
  severity: string;
  category: string;
  title: string;
  message: string;
  is_read: boolean;
}

export function AutomationPage() {
  const [rules, setRules] = useState<AutomationRule[]>([]);
  const [approvals, setApprovals] = useState<ApprovalTask[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [showNew, setShowNew] = useState(false);
  const [name, setName] = useState("");
  const [triggerType, setTriggerType] = useState("low_stock");
  const [actionType, setActionType] = useState("notify");
  const [requiresApproval, setRequiresApproval] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    const [rRes, aRes, nRes] = await Promise.all([
      apiRequest<AutomationRule[]>("/automation/rules").catch(() => []),
      apiRequest<ApprovalTask[]>("/automation/approvals").catch(() => []),
      apiRequest<NotificationItem[]>("/automation/notifications").catch(() => []),
    ]);
    setRules(rRes);
    setApprovals(aRes);
    setNotifications(nRes);
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest("/automation/rules", {
      method: "POST",
      body: JSON.stringify({
        name,
        trigger_type: triggerType,
        action_type: actionType,
        requires_approval: requiresApproval,
      }),
    });
    setShowNew(false);
    setName("");
    await loadData();
  };

  const handleEvaluate = async () => {
    const res = await apiRequest<{
      rules_evaluated: number;
      notifications_created: number;
      approvals_created: number;
    }>("/automation/evaluate", { method: "POST" });
    setBanner(
      `Evaluated ${res.rules_evaluated} rules: ${res.notifications_created} notifications, ${res.approvals_created} approval requests generated.`
    );
    await loadData();
  };

  const handleApproval = async (taskId: string, approve: boolean) => {
    await apiRequest(`/automation/approvals/${taskId}/decision?approve=${approve}`, {
      method: "POST",
    });
    await loadData();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            Retail Automation &amp; Approval Center
          </h1>
          <p className="text-sm text-slate-500">
            Configure operational triggers, human-in-the-loop approvals, and store notifications.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => void handleEvaluate()}
            className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Play className="h-3.5 w-3.5" />
            Evaluate Rules Now
          </button>
          <button
            type="button"
            onClick={() => setShowNew(true)}
            className="inline-flex items-center gap-1.5 rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800"
          >
            <Plus className="h-3.5 w-3.5" />
            New Automation Rule
          </button>
        </div>
      </div>

      {banner && (
        <div className="rounded border border-teal-200 bg-teal-50 px-4 py-2 text-xs text-teal-800">
          {banner}
        </div>
      )}

      <div>
        <h2 className="mb-2 text-sm font-semibold text-slate-900">Configured Rules</h2>
        <DataTable
          rows={rules}
          rowKey={(r) => r.id}
          emptyMessage="No automation rules created yet."
          columns={[
            { key: "name", header: "Rule Name", render: (r) => r.name },
            { key: "trig", header: "Trigger", render: (r) => r.trigger_type.replace(/_/g, " ") },
            { key: "act", header: "Action", render: (r) => r.action_type.replace(/_/g, " ") },
            {
              key: "gate",
              header: "Approval Gate",
              render: (r) => (r.requires_approval ? "Required" : "Auto-execute"),
            },
            {
              key: "status",
              header: "State",
              render: (r) => <StatusBadge status={r.is_active ? "active" : "closed"} />,
            },
          ]}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div>
          <h2 className="mb-2 text-sm font-semibold text-slate-900">Approval Inbox</h2>
          <DataTable
            rows={approvals}
            rowKey={(a) => a.id}
            emptyMessage="No pending approval tasks."
            columns={[
              { key: "title", header: "Request", render: (a) => a.title },
              { key: "status", header: "Status", render: (a) => <StatusBadge status={a.status} /> },
              {
                key: "act",
                header: "Decision",
                render: (a) =>
                  a.status === "pending" ? (
                    <div className="flex gap-1.5">
                      <button
                        type="button"
                        onClick={() => void handleApproval(a.id, true)}
                        className="inline-flex items-center gap-1 rounded bg-teal-700 px-2 py-1 text-xs text-white"
                      >
                        <Check className="h-3 w-3" /> Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleApproval(a.id, false)}
                        className="inline-flex items-center gap-1 rounded border border-rose-300 px-2 py-1 text-xs text-rose-700"
                      >
                        <X className="h-3 w-3" /> Reject
                      </button>
                    </div>
                  ) : (
                    <span className="text-xs text-slate-400">Decided</span>
                  ),
              },
            ]}
          />
        </div>

        <div>
          <h2 className="mb-2 text-sm font-semibold text-slate-900">Notification Center</h2>
          <DataTable
            rows={notifications}
            rowKey={(n) => n.id}
            emptyMessage="No notifications generated yet."
            columns={[
              { key: "sev", header: "Severity", render: (n) => <StatusBadge status={n.severity} /> },
              { key: "title", header: "Title", render: (n) => n.title },
              { key: "msg", header: "Message", render: (n) => n.message },
            ]}
          />
        </div>
      </div>

      {showNew && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleCreateRule}
            className="w-full max-w-md rounded-md border border-slate-200 bg-white p-5 shadow-lg"
          >
            <h2 className="text-base font-semibold text-slate-900">Create Automation Rule</h2>
            <div className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700">Rule Name</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Low Stock Replenishment Alert"
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Trigger</label>
                <select
                  value={triggerType}
                  onChange={(e) => setTriggerType(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                >
                  <option value="low_stock">Low Stock Threshold</option>
                  <option value="expiring_batch">Expiring Batch</option>
                  <option value="po_overdue">PO Overdue</option>
                  <option value="high_value_refund">High Value Refund</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Action</label>
                <select
                  value={actionType}
                  onChange={(e) => setActionType(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                >
                  <option value="notify">Send Notification</option>
                  <option value="create_approval">Require Manager Approval</option>
                  <option value="auto_draft_po">Draft Purchase Order</option>
                </select>
              </div>
              <label className="flex items-center gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={requiresApproval}
                  onChange={(e) => setRequiresApproval(e.target.checked)}
                />
                Require authorized manager approval before execution
              </label>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowNew(false)}
                className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white"
              >
                Save Rule
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
