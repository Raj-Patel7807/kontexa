"use client";

import * as React from "react";
import { Moon, Sun } from "lucide-react";
import { DEFAULT_THEME, THEME_KEY, resolveTheme, type Theme } from "@/lib/theme";
import { IconButton } from "./ui/button";

const read = (): Theme => resolveTheme(document.documentElement.dataset.theme);

function subscribe(notify: () => void) {
    window.addEventListener(THEME_KEY, notify);
    return () => window.removeEventListener(THEME_KEY, notify);
}

/** Current theme and a function that switches it and remembers the choice. */
export function useTheme(): [Theme, () => void] {
    const theme = React.useSyncExternalStore<Theme>(subscribe, read, () => DEFAULT_THEME);
    const toggle = React.useCallback(() => {
        const next = read() === "dark" ? "light" : "dark";
        document.documentElement.dataset.theme = next;
        localStorage.setItem(THEME_KEY, next);
        window.dispatchEvent(new Event(THEME_KEY));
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
