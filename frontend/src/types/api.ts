export interface User {
  id: string;
  organization_id: string;
  role_id: string | null;
  role_name: string | null;
  permissions: string[];
  email: string;
  full_name: string;
  is_active: boolean;
  is_superuser: boolean;
  mfa_enabled: boolean;
  default_branch_id: string | null;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: User;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface StoreBranch {
  id: string;
  region_id: string | null;
  code: string;
  name: string;
  store_type: string;
  city: string;
  state: string;
  country: string;
  tax_rate_pct: string;
  floor_area_sqft: number;
  is_active: boolean;
}

export interface BranchComparisonRow {
  branch_id: string;
  branch_code: string;
  branch_name: string;
  store_type: string;
  total_gross_revenue: string;
  total_net_revenue: string;
  total_transactions: number;
  avg_basket_value: string;
  conversion_rate_pct: string;
  revenue_per_sqft: string;
}

export interface ProductVariant {
  id: string;
  product_id: string;
  sku: string;
  name: string;
  option_values: Record<string, string>;
  cost_price: string;
  unit_price: string;
  reorder_point: number;
  reorder_quantity: number;
  is_available: boolean;
  barcodes: Array<{ id: string; code: string; symbology: string; is_primary: boolean }>;
}

export interface Product {
  id: string;
  category_id: string | null;
  sku_prefix: string;
  name: string;
  brand: string;
  lifecycle_status: string;
  is_perishable: boolean;
  track_expiry: boolean;
  is_bundle: boolean;
  base_tax_rate_pct: string;
  variants: ProductVariant[];
}

export interface Category {
  id: string;
  name: string;
  slug: string;
  tax_category: string;
}

export interface Warehouse {
  id: string;
  branch_id: string | null;
  code: string;
  name: string;
  warehouse_type: string;
  capacity_units: number;
}

export interface InventoryBalance {
  id: string;
  warehouse_id: string;
  variant_id: string;
  quantity_on_hand: number;
  quantity_reserved: number;
  quantity_available: number;
  overstock_threshold: number;
  avg_unit_cost: string;
}

export interface InventoryAlert {
  alert_type: "low_stock" | "overstock" | "expiring_soon";
  warehouse_id: string;
  variant_id: string;
  sku: string;
  product_name: string;
  quantity_on_hand: number;
  threshold_or_days: number;
  detail: string;
}

export interface InventoryValuation {
  total_skus: number;
  total_units: number;
  total_cost_value: string;
  total_retail_value: string;
  potential_gross_margin: string;
}

export interface CashRegister {
  id: string;
  branch_id: string;
  warehouse_id: string;
  code: string;
  name: string;
  is_active: boolean;
}

export interface RegisterSession {
  id: string;
  register_id: string;
  status: string;
  opening_float: string;
  total_cash_sales: string;
  total_card_sales: string;
  total_digital_sales: string;
  total_refunds: string;
  expected_cash: string;
  actual_counted_cash: string | null;
  variance: string | null;
  opened_at: string;
}

export interface POSOrder {
  id: string;
  order_number: string;
  receipt_number: string;
  status: string;
  subtotal: string;
  discount_total: string;
  tax_total: string;
  grand_total: string;
  amount_paid: string;
  change_due: string;
  created_at: string;
  items: Array<{
    id: string;
    variant_id: string;
    sku: string;
    product_name: string;
    quantity: number;
    unit_price: string;
    line_total: string;
  }>;
  payments: Array<{ id: string; method: string; amount: string; status: string }>;
}

export interface Customer {
  id: string;
  customer_code: string;
  full_name: string;
  email: string;
  phone: string;
  loyalty_tier: string;
  loyalty_points_balance: number;
  lifetime_spend: string;
  order_count: number;
  segment_tag: string;
}

export interface SupplierScorecard {
  supplier_id: string;
  supplier_code: string;
  supplier_name: string;
  total_orders: number;
  completed_orders: number;
  on_time_delivery_rate_pct: string;
  fulfillment_rate_pct: string;
  total_spend: string;
  outstanding_balance: string;
  performance_score: string;
}

export interface ProfitAndLossReport {
  gross_sales_revenue: string;
  refunds_and_returns: string;
  net_revenue: string;
  estimated_cogs: string;
  gross_profit: string;
  gross_margin_pct: string;
  operating_expenses: string;
  expenses_by_category: Record<string, string>;
  net_operating_income: string;
  tax_collected: string;
  tax_paid_on_expenses: string;
  net_tax_liability: string;
}
