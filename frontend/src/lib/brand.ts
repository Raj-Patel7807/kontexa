/**
 * The Kontexa mark: a K drawn as a code gutter (the stem) and a symbol node (the accent hub). The
 * upper arm is a reference that ends in another symbol; the lower arm is the plain leg of the letter. One geometry serves the UI component, the favicon and the README
 * image; `tests/brand.test.ts` keeps the static files in step with it.
 */

export const MARK = {
    viewBox: 32,
    stem: { x: 5.5, y: 5, width: 4.75, height: 22, rx: 1.5 },
    hub: { cx: 16, cy: 16, r: 3.5 },
    node: { cx: 25, cy: 7.5, r: 2.75 },
    leg: { x: 24.75, y: 25 },
    edgeWidth: 2.5,
    legWidth: 4.25,
    tile: { rx: 7, fill: "#16191d" },
} as const;

/** Brand colours for places that cannot read the theme, such as the favicon. */
export const BRAND = { ink: "#e6e9ed", accent: "#86aefc", canvas: "#101215" } as const;

/** The mark as a standalone SVG document, on the dark tile when `tile` is set. */
export function markSvg({ tile = true }: { tile?: boolean } = {}): string {
    const { viewBox: v, stem, hub, node, leg, edgeWidth, legWidth, tile: t } = MARK;
    return [
        `<svg xmlns="http://www.w3.org/2000/svg" width="${v}" height="${v}" viewBox="0 0 ${v} ${v}">`,
        tile ? `<rect width="${v}" height="${v}" rx="${t.rx}" fill="${t.fill}"/>` : "",
        `<rect x="${stem.x}" y="${stem.y}" width="${stem.width}" height="${stem.height}" rx="${stem.rx}" fill="${BRAND.ink}"/>`,
        `<path d="M${hub.cx} ${hub.cy}L${node.cx} ${node.cy}" stroke="${BRAND.ink}" stroke-width="${edgeWidth}" stroke-linecap="round"/>`,
        `<path d="M${hub.cx} ${hub.cy}L${leg.x} ${leg.y}" stroke="${BRAND.ink}" stroke-width="${legWidth}" stroke-linecap="round"/>`,
        `<circle cx="${node.cx}" cy="${node.cy}" r="${node.r}" fill="${BRAND.ink}"/>`,
        `<circle cx="${hub.cx}" cy="${hub.cy}" r="${hub.r}" fill="${BRAND.accent}"/>`,
        "</svg>",
    ].join("");
}
