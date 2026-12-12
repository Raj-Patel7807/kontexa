import { ImageResponse } from "next/og";
import { BRAND, logoSvg } from "@/components/brand/logo";

export const alt = "Kontexa: answers from your code and docs, with sources";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const POINTS = ["Cited answers", "Code search", "Human-approved changes"];

/** Social preview card shown when a Kontexa link is shared. */
export default function OpenGraphImage() {
    return new ImageResponse(
        (
            <div
                style={{
                    width: "100%",
                    height: "100%",
                    display: "flex",
                    flexDirection: "column",
                    justifyContent: "space-between",
                    padding: 80,
                    background: `radial-gradient(circle at 50% -20%, rgba(99,102,241,0.45), ${BRAND.canvas} 60%)`,
                    color: "#fafafa",
                    fontFamily: "sans-serif",
                }}
            >
                <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                        alt=""
                        width={72}
                        height={72}
                        src={`data:image/svg+xml;utf8,${encodeURIComponent(logoSvg(72))}`}
                    />
                    <span style={{ fontSize: 44, fontWeight: 700, letterSpacing: -1 }}>{BRAND.name}</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
                    <span style={{ fontSize: 68, fontWeight: 700, letterSpacing: -2, lineHeight: 1.1 }}>
                        One workspace for your code, docs and decisions
                    </span>
                    <span style={{ fontSize: 30, color: "#a1a1aa" }}>{BRAND.tagline}</span>
                </div>
                <div style={{ display: "flex", gap: 16 }}>
                    {POINTS.map((point) => (
                        <span
                            key={point}
                            style={{
                                display: "flex",
                                padding: "10px 22px",
                                borderRadius: 999,
                                border: "1px solid rgba(255,255,255,0.14)",
                                background: "rgba(255,255,255,0.05)",
                                fontSize: 24,
                                color: "#d4d4d8",
                            }}
                        >
                            {point}
                        </span>
                    ))}
                </div>
            </div>
        ),
        size,
    );
}
