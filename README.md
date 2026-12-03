# TEKNOTEDARİK – Kurumsal B2B Toptan Elektronik Yönetim Platformu

**TeknoTedarik**, yalnızca kendi stoğundan perakende teknoloji mağazalarına toptan elektronik ve aksesuar satışı yapan tek satıcılı kurumsal bir B2B yönetim platformudur.

> **Önemli İş Kuralı:** Platformda çoklu satıcı (multi-vendor) veya herkese açık tedarikçi pazaryeri bulunmaz. Tek yetkili satıcı TeknoTedarik'tir; dış tedarikçiler yalnızca şirket içi satın alma ve muhasebe modülünde gizli olarak kaydedilir.

---

## 1. Mimari Yapı ve Teknoloji Yığını

Bu depo, hem doğrudan yerel sunucuda çalışan tam özellikli **Python + PWA** motorunu hem de **Next.js App Router + TypeScript + Supabase PostgreSQL** bulut dağıtım kod tabanını bir arada sunar:

- **Bulut / Üretim Katmanı (`src/`, `supabase/migrations/`):**
  - Next.js 14+ App Router, TypeScript, Tailwind CSS
  - Decimal-güvenli finansal hesaplamalar (`decimal.js` & PostgreSQL `NUMERIC(15,2)`)
  - 27 normalize tablo, Row Level Security (RLS) politikaları ve atomik PL/pgSQL RPC prosedürleri
- **Yerel Kurumsal Çalışma Motoru (`backend/`, `frontend/`, `run_teknotedarik.py`):**
  - Python 3.12 (`aiohttp`, `sqlite3` ACID `BEGIN IMMEDIATE`, `Decimal` parasal hesaplama)
  - Kurumsal Tasarım Sistemi (Lacivert `#0A1128`, Elektrik Mavisi `#0066FF`, Beyaz, Nötr Gri, Yeşil, Kırmızı)
  - Kurulabilir Progressive Web App (PWA) (`manifest.json`, `sw.js`)
  - Türkçe arayüz, `TRY (₺)` para birimi, `Europe/Istanbul` saat dilimi ve Türkçe sayı/tarih biçimi.

---

## 2. Hızlı Kurulum ve Yerel Çalıştırma

### Gereksinimler
- Python 3.11+ (`aiohttp` paketi kurulu olmalıdır)
- Bulut/Next.js dağıtımı için Node.js 20+ ve Supabase hesabı

### Adım 1: Ortam Değişkenlerini Hazırlayın
```bash
cp .env.example .env
```
`.env` dosyasındaki `SESSION_SECRET` ve `ADMIN_SETUP_TOKEN` alanlarını güçlü, rastgele anahtarlarla güncelleyin.

### Adım 2: Yerel Platformu Başlatın
Windows'ta tek tıkla başlatmak için `Launch_TeknoTedarik.bat` dosyasına çift tıklayın veya terminalde çalıştırın:
```bash
python run_teknotedarik.py
```
Varsayılan adres: `http://127.0.0.1:8090`

---

## 3. İlk Yönetici Hesabının Güvenli Kurulumu (Bootstrap)

Kaynak kodda **asla sabit yönetici şifresi bulunmaz** ve kamuya açık yönetici kayıt ekranı yoktur.

1. İlk başlatmada `data/.admin_setup_token` dosyasında (veya `.env` içindeki `ADMIN_SETUP_TOKEN` değerinde) güvenli bir kurulum anahtarı oluşturulur.
2. Web sitesinin en altındaki (footer) küçük **"Yönetici Girişi"** bağlantısına tıklayın.
3. Kurulum anahtarını, adınızı, e-posta adresinizi ve en az 8 karakterli güçlü şifrenizi girerek ilk **Kurucu / Süper Yönetici** hesabını oluşturun.
4. İlk yönetici oluşturulduktan sonra kurulum sihirbazı otomatik olarak kilitlenir ve bir daha kullanılamaz.

> İsteğe bağlı olarak `.env` dosyasında `TEKNO_INIT_ADMIN_EMAIL` ve `TEKNO_INIT_ADMIN_PASSWORD` değişkenlerini tanımlayarak sunucu başlangıcında otomatik kurulum yapabilirsiniz.

---

## 4. Temel Modüller

1. **Kamuya Açık Web Sitesi:** Herkese açık toptan fiyatlar, kategori/arama filtreleri, duyuru bandı, öne çıkanlar, sipariş süreci, hakkımızda, iletişim ve CMS yönetimi.
2. **Müşteri Bayi Portalı:** 12 alanlı bayi kayıt başvurusu, yönetici onayı olmadan sipariş engeli, hızlı toplu sipariş tablosu, sepet, yüz yüze teslimat randevu takibi, iptal/iade talebi ve favoriler.
3. **Yönetici ERP (17 Modül):**
   - Ürün Yönetimi (varyasyonlar, kopyalama, arşivleme, toplu fiyat güncelleme, CSV içe/dışa aktarım)
   - Dinamik Kategoriler
   - Depo Bazlı Stok Yönetimi (`warehouse_id` zorunlu, negatif stok koruması, düşük stok uyarıları, depolar arası transfer)
   - Özel Tedarikçi & Ürün Alım Modülü (Ağırlıklı Ortalama Maliyet & FIFO parti takibi)
   - Sipariş & Yüz Yüze Teslimat Yönetimi (`TT-YYYY-XXXXXX` numaralandırma, tekil stok düşümü)
   - Gizli Muhasebe & Finans (Teslim edilen satışlar, SMMM, brüt kâr, 10 gider kategorisi, net kâr, kısmi müşteri tahsilatları, dükkân cari hesap ekstresi, anlık Kâr Hesaplayıcı)
   - 15 Canlı İş Raporu & CSV / Excel / PDF Dışa Aktarım
   - Genişletilebilir Rol & İzin Matrisi (RBAC) + Güvenlik Denetim Kayıtları (Audit Logs)

---

## 5. Otomatik Testlerin Çalıştırılması

Tüm güvenlik, gizlilik, stok rezervasyonu, çift düşüm koruması, tarihsel maliyet koruması ve Decimal kâr hesaplamalarını test etmek için:
```bash
python tests/test_teknotedarik_enterprise.py
```

Detaylı Supabase, Vercel, Özel Alan Adı, Push Bildirim, Yedekleme ve Sorun Giderme adımları için [docs/KURULUM_VE_YEDEKLEME.md](docs/KURULUM_VE_YEDEKLEME.md) dosyasına bakın.
