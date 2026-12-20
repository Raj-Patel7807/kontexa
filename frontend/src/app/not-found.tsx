import type { Metadata } from "next";
import { ButtonLink } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/states";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
    return (
        <main className="pt-[18vh]">
            <EmptyState
                title="This page does not exist"
                action={
                    <ButtonLink href="/dashboard" variant="primary">
                        Open the dashboard
                    </ButtonLink>
                }
            >
                The link may be wrong, or the item was deleted.
            </EmptyState>
        </main>
    );
}
