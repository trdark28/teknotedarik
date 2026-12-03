# TeknoTedarik – Supabase, Vercel, Yedekleme ve Sorun Giderme Kılavuzu

## 1. Supabase Yapılandırması ve Veritabanı Migrasyonları

1. [Supabase](https://supabase.com) üzerinden yeni bir proje oluşturun (`Europe West` veya Türkiye'ye yakın bir bölge önerilir).
2. **Database → SQL Editor** bölümünden migrasyon dosyalarını sırasıyla çalıştırın:
   - `supabase/migrations/00001_core_schema.sql` (27 tablo, indeksler, kısıtlar)
   - `supabase/migrations/00002_rls_and_security.sql` (Row Level Security ve güvenli katalog görünümü)
   - `supabase/migrations/00003_transactional_rpcs.sql` (Atomik B2B sipariş oluşturma prosedürü)
3. **Storage** bölümünde aşağıdaki bucket'ları oluşturun:
   - `product-images` (Herkese açık okuma, yalnızca yetkili personel yükleme)
   - `accounting-attachments` (Tamamen gizli / private bucket)
   - `company-assets` (Logo ve kurumsal belgeler)
4. **Authentication → URL Configuration** kısmında site adresinizi ve şifre sıfırlama yönlendirme adresini tanımlayın.
5. **Project Settings → API** bölümünden `URL`, `anon key` ve `service_role key` değerlerini `.env.local` dosyanıza aktarın. (`service_role key` yalnızca sunucu tarafında tutulmalıdır.)

---

## 2. Vercel ile Üretim Ortamına Yayınlama

1. Projeyi özel (private) bir Git deposuna gönderin.
2. Vercel panelinden **Add New Project** diyerek depoyu seçin.
3. **Environment Variables** alanına `.env.example` içindeki tüm değişkenleri (özellikle `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SESSION_SECRET`) ekleyin.
4. Geliştirme ve üretim ortamları için iki ayrı Supabase projesi (Staging ve Production) kullanın. **Asla** üretim veritabanı üzerinde test amaçlı sıfırlama komutu çalıştırmayın.

### Özel Alan Adı (Custom Domain) Bağlantısı
1. Vercel → **Settings → Domains** üzerinden alan adınızı (örn. `b2b.teknotedarik.com.tr`) ekleyin.
2. Alan adı DNS sağlayıcınızda Vercel'in verdiği `A` (76.76.21.21) veya `CNAME` (`cname.vercel-dns.com`) kaydını tanımlayın.
3. SSL sertifikası otomatik olarak sağlanacaktır. Ardından `NEXT_PUBLIC_APP_URL` değerini yeni alan adınızla güncelleyin.

---

## 3. Push Bildirim Kurulumu

- Tarayıcı push bildirimleri HTTPS (veya yerel `localhost` / `127.0.0.1`) üzerinde Service Worker (`frontend/sw.js`) aracılığıyla çalışır.
- Üretim ortamında Web Push (VAPID) kullanmak için anahtar çifti üretip `.env` dosyasına ekleyin:
  - `NEXT_PUBLIC_VAPID_PUBLIC_KEY`
  - `VAPID_PRIVATE_KEY`
  - `VAPID_SUBJECT=mailto:bildirim@teknotedarik.com.tr`
- Yönetici panelindeki **Bildirimler → Tarayıcı Bildirimlerini Aç** butonuna tıklayarak bildirim izni verin.

---

## 4. Yedekleme ve Olağanüstü Durum Kurtarma (Backup & Disaster Recovery)

### Veritabanı Yedekleme
- **Yerel SQLite:** Yönetici Paneli → **Ayarlar → Anlık Veritabanı Yedeği Al** butonunu kullanarak `data/backups/` klasörüne tam JSON yedeği alabilirsiniz. Ayrıca `data/teknotedarik.db` dosyasını günlük olarak harici şifreli bir bulut/NAS diskine kopyalayın.
- **Supabase PostgreSQL:** Supabase Pro planında günlük otomatik yedekler ve Point-in-Time Recovery (PITR) aktiftir. Ücretsiz planda haftalık `pg_dump` almanız önerilir:
  ```bash
  pg_dump "$SUPABASE_DB_URL" --format=custom --file=teknotedarik_$(date +%F).dump
  ```

### Dosya Depolama Yedekleme
- Yerel yüklemeler `data/uploads/` klasöründe tutulur; veritabanı yedeği ile birlikte aynı sıklıkta yedeklenmelidir.
- Supabase Storage nesneleri periyodik olarak S3 uyumlu ikincil bir arşive senkronize edilmelidir.

### Kurtarma Adımları
1. Sunucuyu durdurun.
2. Bozulmuş veritabanı dosyasının yedeğini başka bir adla saklayın.
3. En son sağlıklı `teknotedarik.db` veya `.dump` dosyasını geri yükleyin (`pg_restore`).
4. Uygulamayı başlatıp `/api/v1/health` ve **Güvenlik ve İşlem Geçmişi** ekranından son kayıtları doğrulayın.

---

## 5. Sorun Giderme (Troubleshooting)

- **Kurulum Anahtarı Hatası:** İlk yönetici kurulumunda anahtar reddediliyorsa `data/.admin_setup_token` dosyasının içeriğini veya `.env` içindeki `ADMIN_SETUP_TOKEN` değerini kontrol edin.
- **Port Çakışması:** `8090` portu başka bir uygulama tarafından kullanılıyorsa `.env` içinden `TEKNOTEDARIK_PORT=8095` olarak değiştirin veya `--port 8095` parametresiyle çalıştırın.
- **Sipariş Veremiyorum Hatası:** Müşteri hesabı kayıt sonrasında `pending` (Onay Bekliyor) durumunda açılır. Yönetici panelindeki **Dükkânlar** sekmesinden ilgili dükkânı **Onayla** durumuna getirmeniz gerekir.
- **Negatif Stok Engeli:** Ürün stokta yoksa veya rezerve edilmişse sipariş oluşturulamaz. Stok girişi için **Ürün Alımları** veya **Stok Yönetimi** modülünü kullanın.
