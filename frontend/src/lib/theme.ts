export type Theme = "light" | "dark";

export const THEME_KEY = "kontexa:theme";
/** First-time visitors get the dark theme; an explicit choice is kept in localStorage. */
export const DEFAULT_THEME: Theme = "dark";

/** The theme to show for a stored value, which may be missing or stale. */
export function resolveTheme(saved: string | null | undefined): Theme {
    return saved === "light" || saved === "dark" ? saved : DEFAULT_THEME;
}

/**
 * Inline script for <head>. It runs before the first paint, so the page never flashes in the
 * other theme. It must stay self-contained: it is serialised as a string.
 */
export const themeScript = `try{var t=localStorage.getItem(${JSON.stringify(THEME_KEY)});document.documentElement.dataset.theme=t==="light"||t==="dark"?t:${JSON.stringify(DEFAULT_THEME)}}catch(e){}`;
