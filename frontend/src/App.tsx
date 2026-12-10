import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { LoginPage } from "./pages/LoginPage";
import { ModulePlaceholderPage } from "./pages/ModulePlaceholderPage";
import { OverviewPage } from "./pages/OverviewPage";

function ProtectedRoutes() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Loading RetailOS workspace...
      </div>
    );
  }
  if (!user) {
    return <LoginPage />;
  }
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/" element={<OverviewPage />} />
        <Route
          path="/pos"
          element={
            <ModulePlaceholderPage
              title="POS Terminal"
              description="Cashier register & checkout workspace loading in PR #14."
            />
          }
        />
        <Route
          path="/catalog"
          element={
            <ModulePlaceholderPage
              title="Product Catalog"
              description="Catalog, variants, barcodes, and CSV import/export workspace."
            />
          }
        />
        <Route
          path="/inventory"
          element={
            <ModulePlaceholderPage
              title="Inventory & Warehouses"
              description="Multi-warehouse stock balances, transfers, and cycle counts."
            />
          }
        />
        <Route
          path="/sales"
          element={
            <ModulePlaceholderPage
              title="Sales & Returns"
              description="Omnichannel orders and return approvals."
            />
          }
        />
        <Route
          path="/procurement"
          element={
            <ModulePlaceholderPage
              title="Procurement & Suppliers"
              description="Supplier scorecards, POs, and goods receiving."
            />
          }
        />
        <Route
          path="/crm"
          element={
            <ModulePlaceholderPage
              title="Customers & Loyalty"
              description="CRM profiles, reward points, and feedback."
            />
          }
        />
        <Route
          path="/workforce"
          element={
            <ModulePlaceholderPage
              title="Stores & Workforce"
              description="Multi-branch management, shifts, attendance, and payroll."
            />
          }
        />
        <Route
          path="/finance"
          element={
            <ModulePlaceholderPage
              title="Financials & P&L"
              description="Invoices, expenses, settlements, and profit & loss."
            />
          }
        />
        <Route
          path="/analytics"
          element={
            <ModulePlaceholderPage
              title="BI & ML Studio"
              description="Demand forecasting, customer churn, pricing, and fraud intelligence."
            />
          }
        />
        <Route
          path="/automation"
          element={
            <ModulePlaceholderPage
              title="Automation Center"
              description="Event-driven retail rules, alerts, and approval workflows."
            />
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <ProtectedRoutes />
      </BrowserRouter>
    </AuthProvider>
  );
}
