import { Sidebar } from "@/components/shell/sidebar";
import { DemoBanner } from "@/components/shell/demo-banner";

export default function MainLayout({ children }: { children: React.ReactNode }) {
    return (
        <div className="flex h-full flex-col md:flex-row">
            <Sidebar />
            <div className="flex min-w-0 flex-1 flex-col overflow-y-auto">
                <DemoBanner />
                <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-8 sm:py-9">
                    {children}
                </main>
            </div>
        </div>
    );
}
