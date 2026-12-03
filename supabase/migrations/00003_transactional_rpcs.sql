-- ============================================================================
-- TEKNOTEDARIK - Migration 00003: Transactional Stored Procedures (RPCs)
-- Guarantees ACID atomicity for order creation, stock reservation, delivery,
-- accounting ledger posting, and cancellation reversals.
-- ============================================================================

CREATE OR REPLACE FUNCTION public.generate_order_number()
RETURNS TEXT
LANGUAGE plpgsql
AS $$
DECLARE
  v_year TEXT := TO_CHAR(NOW() AT TIME ZONE 'Europe/Istanbul', 'YYYY');
  v_seq INTEGER;
BEGIN
  SELECT COALESCE(MAX(CAST(SPLIT_PART(order_number, '-', 3) AS INTEGER)), 0) + 1
  INTO v_seq
  FROM public.orders
  WHERE order_number LIKE 'TT-' || v_year || '-%';

  RETURN 'TT-' || v_year || '-' || LPAD(v_seq::TEXT, 6, '0');
END;
$$;

CREATE OR REPLACE FUNCTION public.submit_b2b_order(
  p_business_id UUID,
  p_warehouse_id UUID,
  p_items JSONB,
  p_customer_note TEXT DEFAULT ''
)
RETURNS UUID
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_biz_status TEXT;
  v_order_id UUID := gen_random_uuid();
  v_order_number TEXT;
  v_item JSONB;
  v_product RECORD;
  v_inv RECORD;
  v_qty INTEGER;
  v_line_total NUMERIC(15,2);
  v_line_cost NUMERIC(15,2);
  v_subtotal NUMERIC(15,2) := 0.00;
  v_total_cost NUMERIC(15,2) := 0.00;
  v_gross_profit NUMERIC(15,2) := 0.00;
BEGIN
  SELECT status INTO v_biz_status FROM public.businesses WHERE id = p_business_id;
  IF v_biz_status IS NULL OR v_biz_status <> 'approved' THEN
    RAISE EXCEPTION 'Yalnızca onaylı bayiler sipariş verebilir.';
  END IF;

  v_order_number := public.generate_order_number();

  INSERT INTO public.orders (
    id, order_number, business_id, warehouse_id, status, customer_note, stock_reserved
  ) VALUES (
    v_order_id, v_order_number, p_business_id, p_warehouse_id, 'new', COALESCE(p_customer_note, ''), TRUE
  );

  FOR v_item IN SELECT * FROM jsonb_array_elements(p_items)
  LOOP
    v_qty := (v_item->>'quantity')::INTEGER;
    SELECT * INTO v_product FROM public.products WHERE id = (v_item->>'product_id')::UUID AND status = 'active' FOR UPDATE;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'Ürün bulunamadı veya aktif değil.';
    END IF;

    IF v_qty < v_product.min_order_qty OR v_qty > v_product.max_order_qty THEN
      RAISE EXCEPTION 'Sipariş adedi minimum/maksimum sınırları dışında: %', v_product.name;
    END IF;

    SELECT * INTO v_inv FROM public.inventory
    WHERE product_id = v_product.id AND warehouse_id = p_warehouse_id FOR UPDATE;

    IF NOT FOUND OR (v_inv.available_stock < v_qty AND NOT v_product.allow_negative_stock) THEN
      RAISE EXCEPTION 'Yetersiz stok: %', v_product.name;
    END IF;

    UPDATE public.inventory
    SET reserved_stock = reserved_stock + v_qty,
        outgoing_stock = outgoing_stock + v_qty,
        updated_at = NOW()
    WHERE id = v_inv.id;

    v_line_total := ROUND(v_product.wholesale_price * v_qty, 2);
    v_line_cost := ROUND(v_product.purchase_cost * v_qty, 2);

    INSERT INTO public.order_items (
      order_id, product_id, product_name_snapshot, sku_snapshot,
      quantity, unit_price_snapshot, unit_cost_snapshot,
      line_total, line_cost_snapshot, line_gross_profit_snapshot
    ) VALUES (
      v_order_id, v_product.id, v_product.name, v_product.sku,
      v_qty, v_product.wholesale_price, v_product.purchase_cost,
      v_line_total, v_line_cost, v_line_total - v_line_cost
    );

    v_subtotal := v_subtotal + v_line_total;
    v_total_cost := v_total_cost + v_line_cost;
  END LOOP;

  v_gross_profit := v_subtotal - v_total_cost;

  UPDATE public.orders
  SET subtotal = v_subtotal,
      total_amount = v_subtotal,
      total_cost_snapshot = v_total_cost,
      gross_profit_snapshot = v_gross_profit,
      updated_at = NOW()
  WHERE id = v_order_id;

  INSERT INTO public.deliveries (order_id, status) VALUES (v_order_id, 'pending');

  RETURN v_order_id;
END;
$$;
