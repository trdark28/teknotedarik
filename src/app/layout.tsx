import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TeknoTedarik | B2B Toptan Elektronik Tedarik Platformu",
  description: "Elektronik Ürünlerde Güvenilir Toptan Tedarikçiniz.",
  manifest: "/manifest.json",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="tr">
      <body className="bg-slate-50 text-slate-900 antialiased">{children}</body>
    </html>
  );
}
