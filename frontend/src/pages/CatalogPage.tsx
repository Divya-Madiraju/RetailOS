import React, { useCallback, useEffect, useState } from "react";
import { Download, Plus, Upload } from "lucide-react";
import { apiRequest, getStoredToken } from "../api/client";
import { DataTable } from "../components/ui/DataTable";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { Category, PaginatedResponse, Product } from "../types/api";

export function CatalogPage() {
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState("");
  const [showCreate, setShowCreate] = useState(false);

  const [skuPrefix, setSkuPrefix] = useState("");
  const [name, setName] = useState("");
  const [brand, setBrand] = useState("");
  const [variantSku, setVariantSku] = useState("");
  const [variantName, setVariantName] = useState("Standard");
  const [costPrice, setCostPrice] = useState("10.00");
  const [unitPrice, setUnitPrice] = useState("25.00");
  const [barcode, setBarcode] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadCatalog = useCallback(async () => {
    try {
      const qs = new URLSearchParams({ page: String(page), page_size: "20" });
      if (search.trim()) qs.set("search", search.trim());
      const [prodRes, catRes] = await Promise.all([
        apiRequest<PaginatedResponse<Product>>(`/catalog/products?${qs.toString()}`),
        apiRequest<Category[]>("/catalog/categories"),
      ]);
      setProducts(prodRes.items);
      setTotalPages(prodRes.total_pages);
      setCategories(catRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load catalog");
    }
  }, [page, search]);

  useEffect(() => {
    void loadCatalog();
  }, [loadCatalog]);

  const handleCreateProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest<Product>("/catalog/products", {
        method: "POST",
        body: JSON.stringify({
          sku_prefix: skuPrefix,
          name,
          brand,
          variants: [
            {
              sku: variantSku || `${skuPrefix}-01`,
              name: variantName,
              cost_price: costPrice,
              unit_price: unitPrice,
              barcodes: barcode ? [{ code: barcode, symbology: "EAN13", is_primary: true }] : [],
            },
          ],
        }),
      });
      setShowCreate(false);
      setSkuPrefix("");
      setName("");
      setBrand("");
      setVariantSku("");
      setBarcode("");
      setMessage("Product and initial SKU variant registered.");
      await loadCatalog();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create product");
    }
  };

  const handleExportCsv = async () => {
    const token = getStoredToken();
    const res = await fetch("/api/v1/catalog/export", {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const text = await res.text();
    const blob = new Blob([text], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "retailos_catalog.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportCsv = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const csvText = await file.text();
    const res = await apiRequest<{
      created_products: number;
      created_variants: number;
      errors: string[];
    }>("/catalog/import", {
      method: "POST",
      body: JSON.stringify({ csv_text: csvText }),
    });
    setMessage(
      `Imported ${res.created_products} products and ${res.created_variants} variants (${res.errors.length} errors).`
    );
    await loadCatalog();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Product &amp; SKU Catalog</h1>
          <p className="text-sm text-slate-500">
            Manage master products, SKU variants, barcodes, pricing, and bulk CSV feeds.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50">
            <Upload className="h-3.5 w-3.5" />
            Import CSV
            <input type="file" accept=".csv" className="hidden" onChange={handleImportCsv} />
          </label>
          <button
            type="button"
            onClick={() => void handleExportCsv()}
            className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
          <button
            type="button"
            onClick={() => setShowCreate(true)}
            className="inline-flex items-center gap-1.5 rounded bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800"
          >
            <Plus className="h-3.5 w-3.5" />
            New Product
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded border border-teal-200 bg-teal-50 px-4 py-2 text-xs text-teal-800">
          {message}
        </div>
      )}

      <div className="flex items-center justify-between gap-3">
        <input
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Search products by name or SKU prefix..."
          className="w-80 rounded border border-slate-300 bg-white px-3 py-1.5 text-sm focus:border-teal-600 focus:outline-none"
        />
        <span className="text-xs text-slate-500">{categories.length} categories configured</span>
      </div>

      <DataTable
        rows={products}
        rowKey={(p) => p.id}
        page={page}
        totalPages={totalPages}
        onPageChange={setPage}
        emptyMessage="No products in catalog yet."
        columns={[
          {
            key: "sku",
            header: "Prefix",
            render: (p) => <span className="font-mono text-xs font-medium">{p.sku_prefix}</span>,
          },
          { key: "name", header: "Product", render: (p) => p.name },
          { key: "brand", header: "Brand", render: (p) => p.brand || "—" },
          {
            key: "variants",
            header: "Variants",
            render: (p) => (
              <div className="space-y-0.5">
                {p.variants.map((v) => (
                  <div key={v.id} className="text-xs tabular-nums">
                    <span className="font-mono text-slate-600">{v.sku}</span> · ${v.unit_price}
                  </div>
                ))}
              </div>
            ),
          },
          {
            key: "status",
            header: "Lifecycle",
            render: (p) => <StatusBadge status={p.lifecycle_status} />,
          },
        ]}
      />

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleCreateProduct}
            className="w-full max-w-lg rounded-md border border-slate-200 bg-white p-5 shadow-lg"
          >
            <h2 className="text-base font-semibold text-slate-900">Register New Product</h2>
            <div className="mt-4 grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-700">SKU Prefix</label>
                <input
                  required
                  value={skuPrefix}
                  onChange={(e) => setSkuPrefix(e.target.value.toUpperCase())}
                  placeholder="COF-ETH"
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Brand</label>
                <input
                  value={brand}
                  onChange={(e) => setBrand(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div className="col-span-2">
                <label className="block text-xs font-medium text-slate-700">Product Name</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Variant SKU</label>
                <input
                  value={variantSku}
                  onChange={(e) => setVariantSku(e.target.value.toUpperCase())}
                  placeholder="COF-ETH-250G"
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Variant Label</label>
                <input
                  value={variantName}
                  onChange={(e) => setVariantName(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Cost Price ($)</label>
                <input
                  type="number"
                  step="0.01"
                  required
                  value={costPrice}
                  onChange={(e) => setCostPrice(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm tabular-nums"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Unit Price ($)</label>
                <input
                  type="number"
                  step="0.01"
                  required
                  value={unitPrice}
                  onChange={(e) => setUnitPrice(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm tabular-nums"
                />
              </div>
              <div className="col-span-2">
                <label className="block text-xs font-medium text-slate-700">
                  Primary Barcode (optional)
                </label>
                <input
                  value={barcode}
                  onChange={(e) => setBarcode(e.target.value)}
                  placeholder="8901001000011"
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
                Save Product
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
