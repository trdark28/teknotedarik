export type BusinessStatus = "pending" | "approved" | "rejected" | "suspended";

export type OrderStatus =
  | "new"
  | "confirmed"
  | "preparing"
  | "ready_for_pickup"
  | "meeting_scheduled"
  | "delivered"
  | "cancelled"
  | "return_requested"
  | "returned";

export type PaymentMethod = "cash" | "bank_transfer" | "other";

export type StockMovementType =
  | "purchase_received"
  | "customer_order"
  | "order_cancellation"
  | "customer_return"
  | "manual_increase"
  | "manual_decrease"
  | "damaged_stock"
  | "inventory_correction";

export interface PublicProductDTO {
  id: string;
  category_id: string;
  category_name?: string;
  name: string;
  slug: string;
  sku: string;
  barcode: string;
  brand: string;
  description: string;
  main_image_url: string;
  wholesale_price: string;
  currency: "TRY";
  min_order_qty: number;
  max_order_qty: number;
  low_stock_threshold: number;
  available_stock: number;
  is_featured: boolean;
  status: "active" | "draft" | "archived";
}

export interface AdminProductDTO extends PublicProductDTO {
  purchase_cost: string;
  unit_gross_profit: string;
  profit_margin_pct: string;
  weighted_avg_cost: string;
  inventory_purchase_value: string;
}

export interface OrderItemCustomerDTO {
  id: string;
  product_id: string;
  product_name_snapshot: string;
  sku_snapshot: string;
  variant_label_snapshot: string;
  quantity: number;
  unit_price_snapshot: string;
  line_total: string;
}

export interface OrderItemAdminDTO extends OrderItemCustomerDTO {
  unit_cost_snapshot: string;
  line_cost_snapshot: string;
  line_gross_profit_snapshot: string;
}

export interface FinancialSummaryDTO {
  total_delivered_sales: string;
  total_cogs: string;
  gross_profit: string;
  operating_expenses: string;
  net_profit: string;
  total_collected_payments: string;
  outstanding_customer_balances: string;
  inventory_purchase_value: string;
  potential_inventory_sales_value: string;
}
