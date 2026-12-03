import { createSupabaseAdminClient } from "@/lib/supabase/server";
import { calculateNetProfit, toMoney } from "@/lib/decimal";
import type { FinancialSummaryDTO } from "@/types/database.types";

export class AccountingService {
  /**
   * Computes exact Decimal financial indicators strictly from historical
   * accounting_transactions, payments, expenses, and inventory valuation.
   */
  static async getFinancialSummary(startDate: string, endDate: string): Promise<FinancialSummaryDTO> {
    const adminDb = createSupabaseAdminClient();

    const [{ data: txs }, { data: payments }, { data: expenses }, { data: invRows }] = await Promise.all([
      adminDb
        .from("accounting_transactions")
        .select("transaction_type, amount")
        .gte("transaction_date", startDate)
        .lte("transaction_date", endDate),
      adminDb
        .from("customer_payments")
        .select("amount")
        .gte("payment_date", startDate)
        .lte("payment_date", endDate),
      adminDb
        .from("expenses")
        .select("amount")
        .gte("expense_date", startDate)
        .lte("expense_date", endDate),
      adminDb
        .from("inventory")
        .select("current_stock, weighted_avg_cost, products(wholesale_price, purchase_cost)"),
    ]);

    let sales = toMoney(0);
    let cogs = toMoney(0);
    for (const row of txs || []) {
      const amt = toMoney(row.amount);
      if (row.transaction_type === "sale_revenue") sales = sales.plus(amt);
      if (row.transaction_type === "sale_return_reversal") sales = sales.minus(amt);
      if (row.transaction_type === "sale_cogs") cogs = cogs.plus(amt);
      if (row.transaction_type === "cogs_return_reversal") cogs = cogs.minus(amt);
    }

    const totalExpenses = (expenses || []).reduce((acc, e) => acc.plus(toMoney(e.amount)), toMoney(0));
    const totalPayments = (payments || []).reduce((acc, p) => acc.plus(toMoney(p.amount)), toMoney(0));
    const { grossProfit, netProfit } = calculateNetProfit(sales, cogs, totalExpenses);

    let invPurchaseVal = toMoney(0);
    let invSalesVal = toMoney(0);
    for (const inv of invRows || []) {
      const qty = Math.max(0, Number(inv.current_stock || 0));
      const pObj = Array.isArray(inv.products) ? inv.products[0] : inv.products;
      const cost = toMoney(inv.weighted_avg_cost || pObj?.purchase_cost || 0);
      const price = toMoney(pObj?.wholesale_price || 0);
      invPurchaseVal = invPurchaseVal.plus(cost.times(qty));
      invSalesVal = invSalesVal.plus(price.times(qty));
    }

    const { data: orderBalRows } = await adminDb
      .from("orders")
      .select("total_amount, paid_amount")
      .eq("status", "delivered");
    const outstanding = (orderBalRows || []).reduce(
      (acc, o) => acc.plus(toMoney(o.total_amount).minus(toMoney(o.paid_amount))),
      toMoney(0)
    );

    return {
      total_delivered_sales: sales.toFixed(2),
      total_cogs: cogs.toFixed(2),
      gross_profit: grossProfit.toFixed(2),
      operating_expenses: totalExpenses.toFixed(2),
      net_profit: netProfit.toFixed(2),
      total_collected_payments: totalPayments.toFixed(2),
      outstanding_customer_balances: outstanding.toFixed(2),
      inventory_purchase_value: invPurchaseVal.toFixed(2),
      potential_inventory_sales_value: invSalesVal.toFixed(2),
    };
  }
}
