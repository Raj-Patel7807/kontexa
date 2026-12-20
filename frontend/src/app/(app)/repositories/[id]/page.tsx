import { Suspense } from "react";
import { Explorer } from "@/components/studio/explorer";

export default function Page() {
    return (
        <Suspense>
            <Explorer />
        </Suspense>
    );
}
