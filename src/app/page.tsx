import Link from "next/link";
import { ProductService } from "@/services/product.service";
import { formatTRY } from "@/lib/decimal";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  let products: Awaited<ReturnType<typeof ProductService.listPublicProducts>>["items"] = [];
  try {
    const res = await ProductService.listPublicProducts({ page: 1, pageSize: 12 });
    products = res.items;
  } catch {
    products = [];
  }

  return (
    <main className="min-h-screen bg-slate-50">
      <header className="bg-navy-900 text-white py-5 px-6">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <span className="text-xl font-bold tracking-tight">TEKNOTEDARİK</span>
          <nav className="flex gap-6 text-sm">
            <Link href="/urunler" className="hover:text-electric-400">Ürünler</Link>
            <Link href="/panel" className="hover:text-electric-400">Bayi Paneli</Link>
          </nav>
        </div>
      </header>
      <section className="bg-navy-900 text-white py-16 px-6">
        <div className="max-w-7xl mx-auto">
          <h1 className="text-3xl md:text-5xl font-extrabold max-w-3xl">
            Elektronik Ürünlerde Güvenilir Toptan Tedarikçiniz.
          </h1>
          <p className="mt-4 text-slate-300 max-w-2xl">
            Perakende mağazalar ve cep telefonu bayileri için doğrudan stoktan hızlı teslimat ve şeffaf toptan fiyatlandırma.
          </p>
        </div>
      </section>
      <section className="max-w-7xl mx-auto py-12 px-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
        {products.map((p) => (
          <div key={p.id} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <p className="text-xs font-semibold text-electric-600">{p.brand}</p>
            <h3 className="font-bold text-navy-900 mt-1">{p.name}</h3>
            <p className="text-lg font-extrabold text-navy-900 mt-3">{formatTRY(p.wholesale_price)}</p>
          </div>
        ))}
      </section>
    </main>
  );
}
