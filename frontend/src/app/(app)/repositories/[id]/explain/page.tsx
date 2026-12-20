import { Suspense } from "react";
import { AnalysisTool } from "@/components/analysis/analysis-tool";

export default function Page() {
    return (
        <Suspense>
            <AnalysisTool kind="explain" />
        </Suspense>
    );
}
