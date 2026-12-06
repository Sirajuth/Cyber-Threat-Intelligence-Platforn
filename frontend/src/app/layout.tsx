import type { Metadata } from "next";
import "./globals.css";
import { Sidebar } from "@/components/Sidebar";
import { Header } from "@/components/Header";
import { AdminAccessProvider } from "@/components/AdminAccessProvider";
import { ToastProvider } from "@/components/Toast";

export const metadata: Metadata = {
  title: "CTI Platform",
  description: "Automated Cyber Threat Intelligence Research & Reporting Platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen">
        <AdminAccessProvider>
          <ToastProvider>
            <div className="flex min-h-screen">
              <Sidebar />
              <div className="flex flex-1 flex-col lg:pl-64">
                <Header />
                <main className="flex-1 p-6">{children}</main>
              </div>
            </div>
          </ToastProvider>
        </AdminAccessProvider>
      </body>
    </html>
  );
}
