import React, { useState } from "react";
import { useAuth } from "../context/AuthContext";

export function LoginPage() {
  const { login, registerOrg } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [orgSlug, setOrgSlug] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [orgName, setOrgName] = useState("");
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password, orgSlug, mfaCode);
      } else {
        await registerOrg({
          organization_name: orgName,
          organization_slug: orgSlug,
          admin_email: email,
          admin_full_name: fullName,
          admin_password: password,
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen bg-slate-100">
      <div className="hidden w-5/12 flex-col justify-between bg-slate-900 p-10 text-slate-100 lg:flex">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded bg-teal-600 text-xs font-bold text-white">
              RO
            </div>
            <span className="text-lg font-semibold tracking-tight">RetailOS</span>
          </div>
          <h1 className="mt-12 text-3xl font-semibold leading-snug text-white">
            Unified store operations, inventory control, and retail intelligence.
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-400">
            Built for multi-branch retailers requiring real-time POS checkout, weighted-average
            inventory valuation, automated procurement, and explainable ML demand forecasting.
          </p>
        </div>
        <div className="border-t border-slate-800 pt-6 text-xs text-slate-400">
          Multi-tenant RBAC · TOTP Multi-Factor Authentication · Immutable Audit Ledger
        </div>
      </div>

      <div className="flex flex-1 items-center justify-center p-6">
        <div className="w-full max-w-md rounded-md border border-slate-200 bg-white p-7 shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-200 pb-4">
            <h2 className="text-lg font-semibold text-slate-900">
              {mode === "login" ? "Sign in to RetailOS" : "Create Organization Workspace"}
            </h2>
            <button
              type="button"
              onClick={() => {
                setMode(mode === "login" ? "register" : "login");
                setError(null);
              }}
              className="text-xs font-medium text-teal-700 hover:underline"
            >
              {mode === "login" ? "New organization?" : "Back to sign in"}
            </button>
          </div>

          {error && (
            <div className="mt-4 rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
            {mode === "register" && (
              <>
                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Organization Name
                  </label>
                  <input
                    required
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    placeholder="Northstar Retail Group"
                    className="mt-1 w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Admin Full Name
                  </label>
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Jordan Lee"
                    className="mt-1 w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                  />
                </div>
              </>
            )}

            <div>
              <label className="block text-xs font-medium text-slate-700">
                Organization Slug {mode === "login" ? "(optional)" : ""}
              </label>
              <input
                required={mode === "register"}
                value={orgSlug}
                onChange={(e) => setOrgSlug(e.target.value.toLowerCase())}
                placeholder="northstar-retail"
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700">Work Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="ops@company.com"
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700">Password</label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
              />
            </div>

            {mode === "login" && (
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  MFA Code (if enabled)
                </label>
                <input
                  value={mfaCode}
                  onChange={(e) => setMfaCode(e.target.value)}
                  placeholder="6-digit code"
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="mt-2 w-full rounded bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-50"
            >
              {submitting
                ? "Processing..."
                : mode === "login"
                  ? "Sign In"
                  : "Create Organization & Sign In"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
