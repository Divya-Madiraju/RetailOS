import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { AnalyticsBIPage } from "./pages/AnalyticsBIPage";
import { AutomationPage } from "./pages/AutomationPage";
import { CRMPage } from "./pages/CRMPage";
import { CatalogPage } from "./pages/CatalogPage";
import { FinancePage } from "./pages/FinancePage";
import { InventoryPage } from "./pages/InventoryPage";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { POSTerminalPage } from "./pages/POSTerminalPage";
import { ProcurementPage } from "./pages/ProcurementPage";
import { SalesReturnsPage } from "./pages/SalesReturnsPage";
import { WorkforcePage } from "./pages/WorkforcePage";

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
        <Route path="/pos" element={<POSTerminalPage />} />
        <Route path="/catalog" element={<CatalogPage />} />
        <Route path="/inventory" element={<InventoryPage />} />
        <Route path="/sales" element={<SalesReturnsPage />} />
        <Route path="/procurement" element={<ProcurementPage />} />
        <Route path="/crm" element={<CRMPage />} />
        <Route path="/workforce" element={<WorkforcePage />} />
        <Route path="/finance" element={<FinancePage />} />
        <Route path="/analytics" element={<AnalyticsBIPage />} />
        <Route path="/automation" element={<AutomationPage />} />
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
