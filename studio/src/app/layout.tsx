import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@xyflow/react/dist/style.css";
import "../style.css";
import "../tryon.css";

export const metadata: Metadata = {
  title: "Fashion Video AI · Studio",
  description: "Thay trang phục trên video và thiết kế workflow trong Studio.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="vi">
      <body style={{ margin: 0 }}>{children}</body>
    </html>
  );
}
