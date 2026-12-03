import { z } from "zod";

export const CustomerRegisterSchema = z.object({
  first_name: z.string().min(2, "Ad en az 2 karakter olmalıdır."),
  last_name: z.string().min(2, "Soyad en az 2 karakter olmalıdır."),
  email: z.string().email("Geçerli bir e-posta adresi giriniz."),
  password: z.string().min(8, "Şifre en az 8 karakter olmalıdır."),
  phone: z.string().min(10, "Geçerli bir telefon numarası giriniz."),
  shop_name: z.string().min(2, "Dükkân adı gereklidir."),
  shop_address: z.string().min(5, "Dükkân adresi gereklidir."),
  city: z.string().min(2, "İl bilgisi gereklidir."),
  district: z.string().min(2, "İlçe bilgisi gereklidir."),
  tax_office: z.string().optional().default(""),
  tax_number: z.string().optional().default(""),
  business_description: z.string().optional().default(""),
});

export const ProductUpsertSchema = z.object({
  category_id: z.string().uuid("Geçersiz kategori."),
  name: z.string().min(2, "Ürün adı gereklidir."),
  sku: z.string().min(2, "SKU gereklidir."),
  barcode: z.string().optional().default(""),
  brand: z.string().min(1, "Marka gereklidir."),
  description: z.string().optional().default(""),
  purchase_cost: z.coerce.number().min(0, "Alış maliyeti negatif olamaz."),
  wholesale_price: z.coerce.number().min(0, "Toptan satış fiyatı negatif olamaz."),
  min_order_qty: z.coerce.number().int().min(1).default(1),
  max_order_qty: z.coerce.number().int().min(1).default(1000),
  low_stock_threshold: z.coerce.number().int().min(0).default(10),
  status: z.enum(["active", "draft", "archived"]).default("active"),
  is_featured: z.boolean().default(false),
});

export const OrderSubmitSchema = z.object({
  warehouse_id: z.string().uuid().optional(),
  customer_note: z.string().max(1000).optional().default(""),
  items: z
    .array(
      z.object({
        product_id: z.string().uuid(),
        variant_id: z.string().uuid().optional().nullable(),
        quantity: z.coerce.number().int().min(1),
      })
    )
    .min(1, "Sepet boş olamaz."),
});

export const PaymentRecordSchema = z.object({
  business_id: z.string().uuid(),
  order_id: z.string().uuid().optional().nullable(),
  amount: z.coerce.number().positive("Ödeme tutarı sıfırdan büyük olmalıdır."),
  payment_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  payment_method: z.enum(["cash", "bank_transfer", "other"]),
  reference_no: z.string().optional().default(""),
  notes: z.string().optional().default(""),
});

export const ExpenseCreateSchema = z.object({
  expense_category_id: z.string().uuid(),
  title: z.string().min(2, "Gider başlığı gereklidir."),
  amount: z.coerce.number().positive("Gider tutarı sıfırdan büyük olmalıdır."),
  expense_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  description: z.string().optional().default(""),
});
