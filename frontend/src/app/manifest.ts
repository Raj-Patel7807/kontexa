import type { MetadataRoute } from "next";
import { BRAND } from "@/lib/brand";

export default function manifest(): MetadataRoute.Manifest {
    return {
        name: "Kontexa",
        short_name: "Kontexa",
        description: "Repository intelligence and agent tasks you approve.",
        start_url: "/dashboard",
        display: "standalone",
        background_color: BRAND.canvas,
        theme_color: BRAND.canvas,
        icons: [{ src: "/icon.svg", type: "image/svg+xml", sizes: "any" }],
    };
}
