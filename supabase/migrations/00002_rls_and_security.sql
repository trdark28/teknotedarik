-- ============================================================================
-- TEKNOTEDARIK - Migration 00002: Row Level Security (RLS) & Safe Views
-- Enforces strict tenant isolation and financial data privacy at DB level.
-- ============================================================================

-- Helper functions executed as SECURITY DEFINER to resolve current user's role & permissions
CREATE OR REPLACE FUNCTION public.current_profile_id()
RETURNS UUID
LANGUAGE SQL
STABLE
SECURITY DEFINER
AS $$
  SELECT id FROM public.profiles WHERE auth_user_id = auth.uid() AND is_active = TRUE LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.is_staff_user()
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
SECURITY DEFINER
AS $$
  SELECT COALESCE((SELECT is_staff FROM public.profiles WHERE auth_user_id = auth.uid() AND is_active = TRUE LIMIT 1), FALSE);
$$;

CREATE OR REPLACE FUNCTION public.has_permission(perm_code TEXT)
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
SECURITY DEFINER
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.profiles p
    JOIN public.roles r ON r.id = p.role_id
    LEFT JOIN public.role_permissions rp ON rp.role_id = r.id
    LEFT JOIN public.permissions perm ON perm.id = rp.permission_id
    WHERE p.auth_user_id = auth.uid()
      AND p.is_active = TRUE
      AND p.is_staff = TRUE
      AND (r.is_super_admin = TRUE OR perm.code = perm_code)
  );
$$;

-- Safe Public / Customer Product View (NEVER exposes purchase_cost)
CREATE OR REPLACE VIEW public.public_catalog_products AS
SELECT
  p.id,
  p.category_id,
  p.name,
  p.slug,
  p.sku,
  p.barcode,
  p.brand,
  p.description,
  p.main_image_url,
  p.wholesale_price,
  p.currency,
  p.min_order_qty,
  p.max_order_qty,
  p.low_stock_threshold,
  p.status,
  p.is_featured,
  COALESCE(SUM(inv.available_stock), 0)::INTEGER AS available_stock,
  p.created_at,
  p.updated_at
FROM public.products p
LEFT JOIN public.inventory inv ON inv.product_id = p.id
WHERE p.status = 'active'
GROUP BY p.id;

-- Enable RLS across all tables
ALTER TABLE public.roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.permissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.role_permissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.businesses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.customer_notes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.product_variants ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.product_images ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.warehouses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.inventory ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.stock_movements ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.private_suppliers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.inventory_purchases ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.purchase_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.deliveries ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.customer_payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.expense_categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.expenses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.accounting_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.company_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.website_content ENABLE ROW LEVEL SECURITY;

-- Public Read Policies (Safe non-sensitive catalog & CMS)
CREATE POLICY "Public read active categories" ON public.categories
  FOR SELECT USING (is_active = TRUE OR public.is_staff_user());

CREATE POLICY "Public read website content" ON public.website_content
  FOR SELECT USING (is_published = TRUE OR public.has_permission('cms.manage'));

CREATE POLICY "Public read product variants of active products" ON public.product_variants
  FOR SELECT USING (is_active = TRUE OR public.is_staff_user());

CREATE POLICY "Public read product images" ON public.product_images
  FOR SELECT USING (TRUE);

-- Strict Staff-Only Policies for Products Table (customers read via public_catalog_products view or safe API)
CREATE POLICY "Staff read products" ON public.products
  FOR SELECT USING (public.is_staff_user());
CREATE POLICY "Staff manage products" ON public.products
  FOR ALL USING (public.has_permission('products.manage'));

-- Profiles & Businesses Isolation
CREATE POLICY "Users read own profile" ON public.profiles
  FOR SELECT USING (auth_user_id = auth.uid() OR public.has_permission('customers.view') OR public.has_permission('staff.manage'));

CREATE POLICY "Users update own basic profile" ON public.profiles
  FOR UPDATE USING (auth_user_id = auth.uid())
  WITH CHECK (auth_user_id = auth.uid() AND is_staff = FALSE);

CREATE POLICY "Customers read own business" ON public.businesses
  FOR SELECT USING (owner_profile_id = public.current_profile_id() OR public.has_permission('customers.view'));

CREATE POLICY "Customers update own business non-status fields" ON public.businesses
  FOR UPDATE USING (owner_profile_id = public.current_profile_id())
  WITH CHECK (owner_profile_id = public.current_profile_id());

CREATE POLICY "Staff manage businesses" ON public.businesses
  FOR ALL USING (public.has_permission('customers.manage'));

-- Orders & Deliveries Tenant Isolation
CREATE POLICY "Customers read own orders" ON public.orders
  FOR SELECT USING (
    business_id IN (SELECT id FROM public.businesses WHERE owner_profile_id = public.current_profile_id())
    OR public.has_permission('orders.view')
  );

CREATE POLICY "Staff manage orders" ON public.orders
  FOR ALL USING (public.has_permission('orders.manage'));

CREATE POLICY "Customers read own order items" ON public.order_items
  FOR SELECT USING (
    order_id IN (
      SELECT o.id FROM public.orders o
      JOIN public.businesses b ON b.id = o.business_id
      WHERE b.owner_profile_id = public.current_profile_id()
    )
    OR public.has_permission('orders.view')
  );

CREATE POLICY "Customers read own deliveries" ON public.deliveries
  FOR SELECT USING (
    order_id IN (
      SELECT o.id FROM public.orders o
      JOIN public.businesses b ON b.id = o.business_id
      WHERE b.owner_profile_id = public.current_profile_id()
    )
    OR public.has_permission('orders.view')
  );

-- Private Accounting, Purchasing, Notes & Audit Logs (ZERO customer access)
CREATE POLICY "Staff view inventory" ON public.inventory
  FOR SELECT USING (public.has_permission('inventory.view') OR public.is_staff_user());
CREATE POLICY "Staff manage inventory" ON public.inventory
  FOR ALL USING (public.has_permission('inventory.manage'));

CREATE POLICY "Staff view stock movements" ON public.stock_movements
  FOR SELECT USING (public.has_permission('inventory.view'));

CREATE POLICY "Staff manage private suppliers" ON public.private_suppliers
  FOR ALL USING (public.has_permission('purchasing.manage'));

CREATE POLICY "Staff manage purchases" ON public.inventory_purchases
  FOR ALL USING (public.has_permission('purchasing.manage'));

CREATE POLICY "Staff view accounting transactions" ON public.accounting_transactions
  FOR SELECT USING (public.has_permission('accounting.view'));

CREATE POLICY "Staff manage expenses" ON public.expenses
  FOR ALL USING (public.has_permission('accounting.manage'));

CREATE POLICY "Staff manage customer payments" ON public.customer_payments
  FOR ALL USING (public.has_permission('accounting.manage'));

CREATE POLICY "Staff manage customer notes" ON public.customer_notes
  FOR ALL USING (public.has_permission('customers.manage'));

CREATE POLICY "Users manage own notifications" ON public.notifications
  FOR ALL USING (recipient_profile_id = public.current_profile_id() OR public.is_staff_user());

CREATE POLICY "Authorized staff view audit logs" ON public.audit_logs
  FOR SELECT USING (public.has_permission('audit.view'));
