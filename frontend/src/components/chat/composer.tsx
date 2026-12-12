"use client";

import * as React from "react";
import { Button } from "@/components/ui";

export interface ComposerProps {
    value: string;
    onChange: (value: string) => void;
    onSend: (content: string) => void;
    onStop: () => void;
    streaming: boolean;
    disabled?: boolean;
    disabledReason?: string;
}

const MAX_HEIGHT = 200;

/** Multiline prompt box: Enter sends, Shift+Enter adds a line, Stop cancels a running reply. */
export function Composer({ value, onChange, onSend, onStop, streaming, disabled, disabledReason }: ComposerProps) {
    const ref = React.useRef<HTMLTextAreaElement>(null);

    React.useLayoutEffect(() => {
        const el = ref.current;
        if (!el) return;
        el.style.height = "auto";
        el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT)}px`;
    }, [value]);

    const submit = () => {
        const content = value.trim();
        if (!content || streaming || disabled) return;
        onSend(content);
        onChange("");
    };

    return (
        <form
            className="mx-auto w-full max-w-3xl px-4 pb-4"
            onSubmit={(e) => {
                e.preventDefault();
                submit();
            }}
        >
            <div className="flex items-end gap-2 rounded-xl border border-zinc-800 bg-zinc-900 p-2 focus-within:border-zinc-600">
                <label htmlFor="chat-input" className="sr-only">
                    Message
                </label>
                <textarea
                    id="chat-input"
                    ref={ref}
                    rows={1}
                    value={value}
                    maxLength={32000}
                    disabled={disabled}
                    placeholder={disabled ? disabledReason : "Ask about your code, documents or a task…"}
                    onChange={(e) => onChange(e.target.value)}
                    onKeyDown={(e) => {
                        if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                            e.preventDefault();
                            submit();
                        }
                    }}
                    className="max-h-[200px] min-h-[2.25rem] flex-1 resize-none bg-transparent px-2 py-1.5 text-sm text-zinc-100 placeholder:text-zinc-500 focus:outline-none disabled:cursor-not-allowed"
                />
                {streaming ? (
                    <Button type="button" variant="secondary" size="sm" onClick={onStop}>
                        Stop
                    </Button>
                ) : (
                    <Button type="submit" size="sm" disabled={disabled || !value.trim()}>
                        Send
                    </Button>
                )}
            </div>
            <p className="mt-1.5 px-1 text-xs text-zinc-500">
                Enter to send · Shift+Enter for a new line. Replies can be wrong; check important details.
            </p>
        </form>
    );
}
