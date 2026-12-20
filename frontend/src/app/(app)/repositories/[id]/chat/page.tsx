import { Suspense } from "react";
import { Chat } from "@/components/studio/chat";

export default function Page() {
    return (
        <Suspense>
            <Chat />
        </Suspense>
    );
}
