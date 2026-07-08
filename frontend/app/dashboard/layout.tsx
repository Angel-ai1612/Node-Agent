import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Node-Agent Dashboard",
};

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-gray-50">
      <nav className="border-b bg-white px-6 py-4">
        <span className="text-lg font-semibold text-gray-900">Node-Agent</span>
      </nav>
      <main className="mx-auto max-w-4xl px-6 py-8">{children}</main>
    </div>
  );
}
