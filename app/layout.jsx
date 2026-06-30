import "./globals.css";

export const metadata = {
  title: "Hanasui Insights",
  description: "Analisis sentimen ulasan produk Hanasui"
};

export default function RootLayout({ children }) {
  return (
    <html lang="id">
      <body>{children}</body>
    </html>
  );
}
