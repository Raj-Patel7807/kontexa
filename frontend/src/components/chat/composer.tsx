"use client";

import * as React from "react";
import { ArrowUpIcon, StopIcon } from "@/components/ui";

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
            <div className="flex items-end gap-2 rounded-2xl border border-white/10 bg-zinc-900/80 p-2 shadow-card transition-[border-color,box-shadow] focus-within:border-indigo-500/50 focus-within:shadow-[0_0_0_4px_rgb(99_102_241/0.12)]">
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
                    className="max-h-[200px] min-h-[2.25rem] flex-1 resize-none bg-transparent px-2 py-1.5 text-[15px] leading-6 text-zinc-100 placeholder:text-zinc-500 focus:outline-none focus-visible:outline-none disabled:cursor-not-allowed"
                />
                {streaming ? (
                    <button
                        type="button"
                        onClick={onStop}
                        aria-label="Stop"
                        title="Stop generating"
                        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-zinc-800 text-zinc-100 transition-colors hover:bg-zinc-700"
                    >
                        <StopIcon className="h-3.5 w-3.5 fill-current" />
                    </button>
                ) : (
                    <button
                        type="submit"
                        aria-label="Send"
                        title="Send (Enter)"
                        disabled={disabled || !value.trim()}
                        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-b from-indigo-500 to-indigo-600 text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.18)] transition-[opacity,transform,box-shadow] hover:shadow-glow active:scale-95 disabled:pointer-events-none disabled:opacity-30"
                    >
                        <ArrowUpIcon className="h-4 w-4" />
                    </button>
                )}
            </div>
            <p className="mt-2 px-1 text-center text-[11px] text-zinc-500">
                Enter to send · Shift+Enter for a new line. Replies can be wrong; check important details.
            </p>
        </form>
    );
}
