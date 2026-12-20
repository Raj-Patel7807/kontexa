import { Suspense } from "react";
import { NewTask } from "@/components/tasks/new-task";

export default function Page() {
    return (
        <Suspense>
            <NewTask />
        </Suspense>
    );
}
