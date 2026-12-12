import { ImageResponse } from "next/og";
import { BRAND, logoSvg } from "@/components/brand/logo";

export const size = { width: 180, height: 180 };
export const contentType = "image/png";

/** Home-screen icon: the mark on the app's canvas colour. */
export default function AppleIcon() {
    return new ImageResponse(
        (
            <div
                style={{
                    width: "100%",
                    height: "100%",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    background: BRAND.canvas,
                }}
            >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                    alt=""
                    width={140}
                    height={140}
                    src={`data:image/svg+xml;utf8,${encodeURIComponent(logoSvg(140))}`}
                />
            </div>
        ),
        size,
    );
}
