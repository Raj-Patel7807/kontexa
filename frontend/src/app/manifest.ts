import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
    return {
        name: "Kontexa",
        short_name: "Kontexa",
        description: "Repository intelligence and agent tasks you approve.",
        start_url: "/dashboard",
        display: "standalone",
        background_color: "#0e1012",
        theme_color: "#0e1012",
        icons: [{ src: "/icon.svg", type: "image/svg+xml", sizes: "any" }],
    };
}
