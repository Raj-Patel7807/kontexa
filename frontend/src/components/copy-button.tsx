"use client";

import * as React from "react";
import { Check, Copy } from "lucide-react";
import { IconButton } from "./ui/button";

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
    const [copied, setCopied] = React.useState(false);
    return (
        <IconButton
            label={copied ? "Copied" : label}
            onClick={() => {
                void navigator.clipboard.writeText(text).then(() => {
                    setCopied(true);
                    window.setTimeout(() => setCopied(false), 1500);
                });
            }}
        >
            {copied ? <Check size={15} /> : <Copy size={15} />}
        </IconButton>
    );
}
