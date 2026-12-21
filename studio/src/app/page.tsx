"use client";

import dynamic from "next/dynamic";

// The editor restores localStorage and probes video codecs at module load.
const Studio = dynamic(() => import("../Studio"), {
  ssr: false,
  loading: () => <main role="status" style={{ padding: 24 }}>Đang mở Studio…</main>,
});

export default function Home() {
  return <Studio />;
}
