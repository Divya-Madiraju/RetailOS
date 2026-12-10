import { NavLink, Outlet } from "react-router-dom";
import {
  BarChart3,
  Boxes,
  Building2,
  ClipboardList,
  DollarSign,
  LayoutDashboard,
  LogOut,
  MonitorSmartphone,
  Package,
  Truck,
  Users,
  Workflow,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";

const NAV_GROUPS = [
  {
    label: "Operations",
    items: [
      { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
      { to: "/pos", label: "POS Terminal", icon: MonitorSmartphone },
      { to: "/catalog", label: "Product Catalog", icon: Package },
      { to: "/inventory", label: "Inventory", icon: Boxes },
      { to: "/sales", label: "Sales & Returns", icon: ClipboardList },
    ],
  },
  {
    label: "Enterprise",
    items: [
      { to: "/procurement", label: "Procurement", icon: Truck },
      { to: "/crm", label: "Customers & Loyalty", icon: Users },
      { to: "/workforce", label: "Stores & Workforce", icon: Building2 },
      { to: "/finance", label: "Financials & P&L", icon: DollarSign },
    ],
  },
  {
    label: "Intelligence",
    items: [
      { to: "/analytics", label: "BI & ML Studio", icon: BarChart3 },
      { to: "/automation", label: "Automation Center", icon: Workflow },
    ],
  },
];

export function AppShell() {
  const { user, logout } = useAuth();

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="flex w-60 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div className="flex h-14 items-center gap-2.5 border-b border-slate-200 px-4">
          <div className="flex h-7 w-7 items-center justify-center rounded bg-teal-700 text-xs font-bold text-white">
            RO
          </div>
          <div>
            <div className="text-sm font-semibold leading-none text-slate-900">RetailOS</div>
            <div className="mt-0.5 text-[11px] text-slate-500">Enterprise Operations</div>
          </div>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              <div className="mb-1.5 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                {group.label}
              </div>
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.end}
                      className={({ isActive }) =>
                        `flex items-center gap-2.5 rounded px-2.5 py-2 text-sm font-medium transition-colors ${
                          isActive
                            ? "bg-teal-50 text-teal-800"
                            : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                        }`
                      }
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      <span>{item.label}</span>
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-slate-200 p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="truncate text-xs font-medium text-slate-900">{user?.full_name}</div>
              <div className="truncate text-[11px] text-slate-500">
                {user?.role_name || "Staff"}
              </div>
            </div>
            <button
              type="button"
              onClick={() => void logout()}
              title="Sign out"
              className="rounded p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <main className="flex-1 p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
