import type { MetadataRoute } from "next";
import { BRAND } from "@/components/brand/logo";

export default function manifest(): MetadataRoute.Manifest {
    return {
        name: BRAND.name,
        short_name: BRAND.name,
        description: BRAND.tagline,
        start_url: "/chat",
        display: "standalone",
        background_color: BRAND.canvas,
        theme_color: BRAND.canvas,
        icons: [
            { src: "/icon.svg", type: "image/svg+xml", sizes: "any" },
            { src: "/apple-icon", type: "image/png", sizes: "180x180" },
        ],
    };
}
