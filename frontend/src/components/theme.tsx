"use client";

import * as React from "react";
import { Moon, Sun } from "lucide-react";
import { IconButton } from "./ui/button";

type Theme = "light" | "dark";
const CHANGED = "kontexa:theme";

const read = (): Theme => (document.documentElement.dataset.theme === "dark" ? "dark" : "light");

function subscribe(notify: () => void) {
    window.addEventListener(CHANGED, notify);
    return () => window.removeEventListener(CHANGED, notify);
}

/** Current theme and a function that switches it and remembers the choice. */
export function useTheme(): [Theme, () => void] {
    const theme = React.useSyncExternalStore<Theme>(subscribe, read, () => "light");
    const toggle = React.useCallback(() => {
        const next = read() === "dark" ? "light" : "dark";
        document.documentElement.dataset.theme = next;
        localStorage.setItem(CHANGED, next);
        window.dispatchEvent(new Event(CHANGED));
    }, []);
    return [theme, toggle];
}

export function ThemeButton() {
    const [theme, toggle] = useTheme();
    return (
        <IconButton label={theme === "dark" ? "Use light theme" : "Use dark theme"} onClick={toggle}>
            {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
        </IconButton>
    );
}
