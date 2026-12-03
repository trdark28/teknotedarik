import Decimal from "decimal.js";

Decimal.set({ precision: 20, rounding: Decimal.ROUND_HALF_UP });

export function toMoney(value: Decimal.Value): Decimal {
  return new Decimal(value || 0).toDecimalPlaces(2, Decimal.ROUND_HALF_UP);
}

export function formatTRY(value: Decimal.Value): string {
  const dec = toMoney(value);
  const formatted = new Intl.NumberFormat("tr-TR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(dec.toNumber());
  return `${formatted} ₺`;
}

export function calculateUnitProfit(wholesalePrice: Decimal.Value, purchaseCost: Decimal.Value) {
  const price = toMoney(wholesalePrice);
  const cost = toMoney(purchaseCost);
  const unitProfit = price.minus(cost).toDecimalPlaces(2);
  const marginPct = price.gt(0)
    ? unitProfit.div(price).times(100).toDecimalPlaces(2)
    : new Decimal(0);
  return {
    unitProfit,
    marginPct,
  };
}

export function calculateNetProfit(
  deliveredRevenue: Decimal.Value,
  cogs: Decimal.Value,
  operatingExpenses: Decimal.Value
) {
  const rev = toMoney(deliveredRevenue);
  const cost = toMoney(cogs);
  const exp = toMoney(operatingExpenses);
  const grossProfit = rev.minus(cost).toDecimalPlaces(2);
  const netProfit = grossProfit.minus(exp).toDecimalPlaces(2);
  return { grossProfit, netProfit };
}
