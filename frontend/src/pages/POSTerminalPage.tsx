import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Barcode, Minus, PauseCircle, Plus, Printer, Receipt, Trash2 } from "lucide-react";
import { apiRequest } from "../api/client";
import { StatusBadge } from "../components/ui/StatusBadge";
import type {
  CashRegister,
  Customer,
  POSOrder,
  PaginatedResponse,
  Product,
  ProductVariant,
  RegisterSession,
} from "../types/api";

interface CartLine {
  variant: ProductVariant;
  productName: string;
  taxRatePct: number;
  quantity: number;
  discountAmount: number;
}

interface TenderLine {
  method: "cash" | "card" | "upi" | "gift_card" | "store_credit";
  amount: string;
  reference_code: string;
}

export function POSTerminalPage() {
  const [registers, setRegisters] = useState<CashRegister[]>([]);
  const [sessions, setSessions] = useState<RegisterSession[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [heldOrders, setHeldOrders] = useState<POSOrder[]>([]);
  const [recentOrders, setRecentOrders] = useState<POSOrder[]>([]);

  const [selectedRegisterId, setSelectedRegisterId] = useState("");
  const [openingFloat, setOpeningFloat] = useState("200.00");
  const [closingCash, setClosingCash] = useState("");
  const [closingNotes, setClosingNotes] = useState("");
  const [showCloseModal, setShowCloseModal] = useState(false);

  const [barcodeInput, setBarcodeInput] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCustomerId, setSelectedCustomerId] = useState("");
  const [orderDiscount, setOrderDiscount] = useState("0");
  const [cart, setCart] = useState<CartLine[]>([]);
  const [tenders, setTenders] = useState<TenderLine[]>([
    { method: "cash", amount: "", reference_code: "" },
  ]);

  const [lastReceipt, setLastReceipt] = useState<POSOrder | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadWorkspace = useCallback(async () => {
    try {
      const [regRes, sessRes, prodRes, custRes, heldRes, recRes] = await Promise.all([
        apiRequest<CashRegister[]>("/pos/registers"),
        apiRequest<RegisterSession[]>("/pos/sessions?status=open"),
        apiRequest<PaginatedResponse<Product>>("/catalog/products?page_size=100"),
        apiRequest<PaginatedResponse<Customer>>("/crm/customers?page_size=100"),
        apiRequest<PaginatedResponse<POSOrder>>("/pos/orders?status=held&page_size=20"),
        apiRequest<PaginatedResponse<POSOrder>>("/pos/orders?page_size=15"),
      ]);
      setRegisters(regRes);
      setSessions(sessRes);
      setProducts(prodRes.items);
      setCustomers(custRes.items);
      setHeldOrders(heldRes.items);
      setRecentOrders(recRes.items);
      if (regRes.length > 0 && !selectedRegisterId) {
        setSelectedRegisterId(regRes[0].id);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load POS workspace");
    }
  }, [selectedRegisterId]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const activeSession = useMemo(
    () => sessions.find((s) => s.register_id === selectedRegisterId) || null,
    [sessions, selectedRegisterId]
  );

  const skuItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list: Array<{ variant: ProductVariant; product: Product }> = [];
    for (const p of products) {
      for (const v of p.variants) {
        if (
          !q ||
          p.name.toLowerCase().includes(q) ||
          v.sku.toLowerCase().includes(q) ||
          v.name.toLowerCase().includes(q)
        ) {
          list.push({ variant: v, product: p });
        }
      }
    }
    return list;
  }, [products, searchQuery]);

  const addVariantToCart = (variant: ProductVariant, product: Product) => {
    setCart((prev) => {
      const existing = prev.find((l) => l.variant.id === variant.id);
      if (existing) {
        return prev.map((l) =>
          l.variant.id === variant.id ? { ...l, quantity: l.quantity + 1 } : l
        );
      }
      return [
        ...prev,
        {
          variant,
          productName: `${product.name} — ${variant.name}`,
          taxRatePct: Number(product.base_tax_rate_pct || 0),
          quantity: 1,
          discountAmount: 0,
        },
      ];
    });
  };

  const handleBarcodeScan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!barcodeInput.trim()) return;
    setErrorMsg(null);
    try {
      const variant = await apiRequest<ProductVariant>(
        `/catalog/variants/lookup?code=${encodeURIComponent(barcodeInput.trim())}`
      );
      const product = products.find((p) => p.id === variant.product_id) || {
        id: variant.product_id,
        category_id: null,
        sku_prefix: variant.sku,
        name: variant.name,
        brand: "",
        lifecycle_status: "active",
        is_perishable: false,
        track_expiry: false,
        is_bundle: false,
        base_tax_rate_pct: "0",
        variants: [variant],
      };
      addVariantToCart(variant, product);
      setBarcodeInput("");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Barcode not found");
    }
  };

  const totals = useMemo(() => {
    let subtotal = 0;
    let lineDisc = 0;
    let tax = 0;
    for (const line of cart) {
      const gross = Number(line.variant.unit_price) * line.quantity;
      const disc = Math.min(line.discountAmount, gross);
      const taxable = gross - disc;
      const lineTax = taxable * (line.taxRatePct / 100);
      subtotal += gross;
      lineDisc += disc;
      tax += lineTax;
    }
    const ordDisc = Math.min(Number(orderDiscount || 0), Math.max(0, subtotal - lineDisc));
    const totalDisc = lineDisc + ordDisc;
    const grandTotal = Math.max(0, subtotal - totalDisc + tax);
    const tendered = tenders.reduce((acc, t) => acc + Number(t.amount || 0), 0);
    const changeDue = Math.max(0, tendered - grandTotal);
    const balanceDue = Math.max(0, grandTotal - tendered);
    return { subtotal, totalDisc, tax, grandTotal, tendered, changeDue, balanceDue };
  }, [cart, orderDiscount, tenders]);

  const handleOpenShift = async () => {
    if (!selectedRegisterId) return;
    setErrorMsg(null);
    try {
      await apiRequest<RegisterSession>("/pos/sessions/open", {
        method: "POST",
        body: JSON.stringify({
          register_id: selectedRegisterId,
          opening_float: openingFloat || "0.00",
        }),
      });
      setStatusMsg("Register shift opened.");
      await loadWorkspace();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to open shift");
    }
  };

  const handleCloseShift = async () => {
    if (!activeSession) return;
    setErrorMsg(null);
    try {
      await apiRequest<RegisterSession>(`/pos/sessions/${activeSession.id}/close`, {
        method: "POST",
        body: JSON.stringify({
          actual_counted_cash: closingCash || activeSession.expected_cash,
          closing_notes: closingNotes,
        }),
      });
      setShowCloseModal(false);
      setClosingCash("");
      setClosingNotes("");
      setStatusMsg("Register shift closed and reconciled.");
      await loadWorkspace();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to close shift");
    }
  };

  const handleCheckout = async (holdOrder: boolean) => {
    if (!activeSession) {
      setErrorMsg("Open a register shift before processing transactions.");
      return;
    }
    if (cart.length === 0) return;
    setErrorMsg(null);
    setStatusMsg(null);
    setSubmitting(true);
    try {
      const payments = holdOrder
        ? []
        : tenders
            .filter((t) => Number(t.amount) > 0)
            .map((t) => ({
              method: t.method,
              amount: Number(t.amount).toFixed(2),
              reference_code: t.reference_code,
            }));
      const order = await apiRequest<POSOrder>("/pos/orders", {
        method: "POST",
        body: JSON.stringify({
          register_session_id: activeSession.id,
          customer_id: selectedCustomerId || null,
          items: cart.map((c) => ({
            variant_id: c.variant.id,
            quantity: c.quantity,
            discount_amount: c.discountAmount.toFixed(2),
          })),
          order_discount_amount: Number(orderDiscount || 0).toFixed(2),
          payments,
          hold_order: holdOrder,
        }),
      });
      setCart([]);
      setOrderDiscount("0");
      setTenders([{ method: "cash", amount: "", reference_code: "" }]);
      setLastReceipt(order);
      setStatusMsg(
        holdOrder
          ? `Order ${order.order_number} placed on hold.`
          : `Receipt ${order.receipt_number} completed ($${order.grand_total}).`
      );
      await loadWorkspace();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Checkout failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 bg-white px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <h1 className="text-base font-semibold text-slate-900">Point of Sale Terminal</h1>
            <p className="text-xs text-slate-500">
              Barcode checkout, multi-tender split payments &amp; register reconciliation
            </p>
          </div>
          <select
            value={selectedRegisterId}
            onChange={(e) => setSelectedRegisterId(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
          >
            {registers.length === 0 && <option value="">No registers configured</option>}
            {registers.map((r) => (
              <option key={r.id} value={r.id}>
                {r.code} — {r.name}
              </option>
            ))}
          </select>
          {activeSession ? (
            <div className="flex items-center gap-2 text-xs">
              <StatusBadge status="open" />
              <span className="text-slate-600 tabular-nums">
                Expected Cash: <strong>${activeSession.expected_cash}</strong>
              </span>
              <button
                type="button"
                onClick={() => {
                  setClosingCash(activeSession.expected_cash);
                  setShowCloseModal(true);
                }}
                className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Close Register
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <input
                type="number"
                step="0.01"
                value={openingFloat}
                onChange={(e) => setOpeningFloat(e.target.value)}
                placeholder="Opening float"
                className="w-28 rounded border border-slate-300 px-2 py-1 text-xs tabular-nums"
              />
              <button
                type="button"
                disabled={!selectedRegisterId}
                onClick={() => void handleOpenShift()}
                className="rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800 disabled:opacity-40"
              >
                Open Shift
              </button>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2 text-xs text-slate-600">
          <span className="rounded bg-slate-100 px-2 py-1">Held: {heldOrders.length}</span>
          <span className="rounded bg-slate-100 px-2 py-1">Recent: {recentOrders.length}</span>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div className="rounded border border-teal-200 bg-teal-50 px-4 py-2 text-xs text-teal-800">
          {statusMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-7">
          <div className="flex flex-wrap gap-2 rounded-md border border-slate-200 bg-white p-3">
            <form onSubmit={handleBarcodeScan} className="flex flex-1 gap-2">
              <div className="relative flex-1">
                <Barcode className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  value={barcodeInput}
                  onChange={(e) => setBarcodeInput(e.target.value)}
                  placeholder="Scan barcode or exact SKU and press Enter..."
                  className="w-full rounded border border-slate-300 py-1.5 pl-8 pr-3 text-sm focus:border-teal-600 focus:outline-none"
                />
              </div>
              <button
                type="submit"
                className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
              >
                Add SKU
              </button>
            </form>
            <input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter catalog..."
              className="w-48 rounded border border-slate-300 px-3 py-1.5 text-sm focus:border-teal-600 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
            {skuItems.slice(0, 18).map(({ variant, product }) => (
              <button
                key={variant.id}
                type="button"
                onClick={() => addVariantToCart(variant, product)}
                className="flex flex-col justify-between rounded-md border border-slate-200 bg-white p-3 text-left transition-colors hover:border-teal-600 hover:bg-teal-50/20"
              >
                <div>
                  <div className="font-mono text-[11px] text-slate-500">{variant.sku}</div>
                  <div className="mt-0.5 line-clamp-2 text-sm font-medium text-slate-900">
                    {product.name}
                  </div>
                  <div className="text-xs text-slate-500">{variant.name}</div>
                </div>
                <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2">
                  <span className="text-sm font-semibold text-slate-900 tabular-nums">
                    ${variant.unit_price}
                  </span>
                  <span className="text-[11px] font-medium text-teal-700">+ Add</span>
                </div>
              </button>
            ))}
            {skuItems.length === 0 && (
              <div className="col-span-full rounded-md border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
                No catalog variants match your search. Add products in Product Catalog first.
              </div>
            )}
          </div>

          {lastReceipt && (
            <div className="rounded-md border border-slate-200 bg-white p-4">
              <div className="flex items-center justify-between border-b border-slate-200 pb-2">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                  <Receipt className="h-4 w-4 text-teal-700" />
                  <span>
                    Receipt {lastReceipt.receipt_number} ({lastReceipt.order_number})
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Printer className="h-3.5 w-3.5" />
                  Print
                </button>
              </div>
              <div className="mt-2 space-y-1 text-xs text-slate-600">
                {lastReceipt.items.map((it) => (
                  <div key={it.id} className="flex justify-between tabular-nums">
                    <span>
                      {it.quantity}x {it.product_name}
                    </span>
                    <span>${it.line_total}</span>
                  </div>
                ))}
                <div className="flex justify-between border-t border-slate-100 pt-1.5 font-semibold text-slate-900 tabular-nums">
                  <span>Grand Total / Paid / Change</span>
                  <span>
                    ${lastReceipt.grand_total} / ${lastReceipt.amount_paid} / $
                    {lastReceipt.change_due}
                  </span>
                </div>
              </div>
            </div>
          )}
        </div>

        <div className="flex flex-col rounded-md border border-slate-200 bg-white lg:col-span-5">
          <div className="border-b border-slate-200 px-4 py-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Active Cart ({cart.length})</h2>
              <select
                value={selectedCustomerId}
                onChange={(e) => setSelectedCustomerId(e.target.value)}
                className="max-w-[200px] rounded border border-slate-300 px-2 py-1 text-xs"
              >
                <option value="">Walk-in Customer</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.full_name} ({c.loyalty_tier})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex-1 divide-y divide-slate-100 overflow-y-auto px-4">
            {cart.length === 0 ? (
              <div className="py-12 text-center text-sm text-slate-400">
                Scan a barcode or tap a product to start checkout.
              </div>
            ) : (
              cart.map((line) => (
                <div key={line.variant.id} className="flex items-center justify-between gap-2 py-3">
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium text-slate-900">
                      {line.productName}
                    </div>
                    <div className="text-xs text-slate-500 tabular-nums">
                      ${line.variant.unit_price} each · SKU {line.variant.sku}
                    </div>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() =>
                        setCart((prev) =>
                          prev
                            .map((c) =>
                              c.variant.id === line.variant.id
                                ? { ...c, quantity: c.quantity - 1 }
                                : c
                            )
                            .filter((c) => c.quantity > 0)
                        )
                      }
                      className="rounded border border-slate-300 p-1 hover:bg-slate-50"
                    >
                      <Minus className="h-3 w-3" />
                    </button>
                    <span className="w-7 text-center text-sm font-medium tabular-nums">
                      {line.quantity}
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setCart((prev) =>
                          prev.map((c) =>
                            c.variant.id === line.variant.id
                              ? { ...c, quantity: c.quantity + 1 }
                              : c
                          )
                        )
                      }
                      className="rounded border border-slate-300 p-1 hover:bg-slate-50"
                    >
                      <Plus className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setCart((prev) => prev.filter((c) => c.variant.id !== line.variant.id))
                      }
                      className="ml-1 rounded p-1 text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="space-y-3 border-t border-slate-200 bg-slate-50 p-4">
            <div className="space-y-1 text-xs">
              <div className="flex justify-between text-slate-600 tabular-nums">
                <span>Subtotal</span>
                <span>${totals.subtotal.toFixed(2)}</span>
              </div>
              <div className="flex items-center justify-between text-slate-600">
                <span>Order Discount ($)</span>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={orderDiscount}
                  onChange={(e) => setOrderDiscount(e.target.value)}
                  className="w-24 rounded border border-slate-300 bg-white px-2 py-0.5 text-right text-xs tabular-nums"
                />
              </div>
              <div className="flex justify-between text-slate-600 tabular-nums">
                <span>Tax</span>
                <span>${totals.tax.toFixed(2)}</span>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-1.5 text-base font-semibold text-slate-900 tabular-nums">
                <span>Grand Total</span>
                <span>${totals.grandTotal.toFixed(2)}</span>
              </div>
            </div>

            <div className="space-y-2 border-t border-slate-200 pt-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-700">Payment Tenders</span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      setTenders([{ method: "cash", amount: totals.grandTotal.toFixed(2), reference_code: "" }])
                    }
                    className="text-[11px] font-medium text-teal-700 hover:underline"
                  >
                    Exact Total
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setTenders((prev) => [
                        ...prev,
                        { method: "card", amount: totals.balanceDue.toFixed(2), reference_code: "" },
                      ])
                    }
                    className="text-[11px] font-medium text-slate-600 hover:underline"
                  >
                    + Split Tender
                  </button>
                </div>
              </div>
              {tenders.map((t, idx) => (
                <div key={idx} className="flex gap-2">
                  <select
                    value={t.method}
                    onChange={(e) =>
                      setTenders((prev) =>
                        prev.map((row, i) =>
                          i === idx
                            ? { ...row, method: e.target.value as TenderLine["method"] }
                            : row
                        )
                      )
                    }
                    className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                  >
                    <option value="cash">Cash</option>
                    <option value="card">Card</option>
                    <option value="upi">UPI</option>
                    <option value="gift_card">Gift Card</option>
                    <option value="store_credit">Store Credit</option>
                  </select>
                  <input
                    type="number"
                    step="0.01"
                    placeholder="Amount"
                    value={t.amount}
                    onChange={(e) =>
                      setTenders((prev) =>
                        prev.map((row, i) => (i === idx ? { ...row, amount: e.target.value } : row))
                      )
                    }
                    className="w-28 rounded border border-slate-300 bg-white px-2 py-1 text-right text-xs tabular-nums"
                  />
                  <input
                    placeholder="Ref #"
                    value={t.reference_code}
                    onChange={(e) =>
                      setTenders((prev) =>
                        prev.map((row, i) =>
                          i === idx ? { ...row, reference_code: e.target.value } : row
                        )
                      )
                    }
                    className="flex-1 rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                  />
                </div>
              ))}
              <div className="flex justify-between text-xs text-slate-600 tabular-nums">
                <span>Balance Due: ${totals.balanceDue.toFixed(2)}</span>
                <span>Change Due: ${totals.changeDue.toFixed(2)}</span>
              </div>
            </div>

            <div className="flex gap-2 pt-1">
              <button
                type="button"
                disabled={cart.length === 0 || submitting}
                onClick={() => void handleCheckout(true)}
                className="inline-flex items-center justify-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <PauseCircle className="h-4 w-4" />
                Hold
              </button>
              <button
                type="button"
                disabled={cart.length === 0 || totals.balanceDue > 0 || submitting}
                onClick={() => void handleCheckout(false)}
                className="flex-1 rounded bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-40"
              >
                {submitting ? "Processing..." : "Complete Sale & Print Receipt"}
              </button>
            </div>
          </div>
        </div>
      </div>

      {showCloseModal && activeSession && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-md rounded-md border border-slate-200 bg-white p-5 shadow-lg">
            <h3 className="text-base font-semibold text-slate-900">Close Cash Register Shift</h3>
            <p className="mt-1 text-xs text-slate-500">
              Expected drawer cash: ${activeSession.expected_cash} · Card: $
              {activeSession.total_card_sales} · Digital: ${activeSession.total_digital_sales}
            </p>
            <div className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Actual Counted Cash ($)
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={closingCash}
                  onChange={(e) => setClosingCash(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm tabular-nums"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Closing Notes</label>
                <input
                  value={closingNotes}
                  onChange={(e) => setClosingNotes(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowCloseModal(false)}
                className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void handleCloseShift()}
                className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white"
              >
                Confirm &amp; Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
