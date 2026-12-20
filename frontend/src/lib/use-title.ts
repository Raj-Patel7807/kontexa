import { useEffect } from "react";

/** Name the browser tab after the open page. */
export function useTitle(title: string): void {
    useEffect(() => {
        document.title = `${title} – Kontexa`;
    }, [title]);
}
