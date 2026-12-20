import * as React from "react";
import { cx } from "@/lib/format";

const CONTROL =
    "w-full rounded-md border border-line-strong bg-surface px-3 text-sm text-ink placeholder:text-faint focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent disabled:opacity-60";

/** Label, control and help text tied together for assistive technology. */
export function Field({
    label,
    hint,
    error,
    children,
}: {
    label: string;
    hint?: React.ReactNode;
    error?: string | null;
    children: (props: { id: string; "aria-describedby"?: string }) => React.ReactNode;
}) {
    const id = React.useId();
    const described = hint || error ? `${id}-help` : undefined;
    return (
        <div>
            <label htmlFor={id} className="mb-1.5 block text-[13px] font-medium">
                {label}
            </label>
            {children({ id, "aria-describedby": described })}
            {(error || hint) && (
                <p
                    id={described}
                    role={error ? "alert" : undefined}
                    className={cx("mt-1.5 text-[13px]", error ? "text-bad" : "text-muted")}
                >
                    {error || hint}
                </p>
            )}
        </div>
    );
}

export function Input({ className, ...props }: React.ComponentProps<"input">) {
    return <input className={cx(CONTROL, "h-9", className)} {...props} />;
}

export function Textarea({ className, ...props }: React.ComponentProps<"textarea">) {
    return <textarea className={cx(CONTROL, "py-2 leading-relaxed", className)} {...props} />;
}

export function Select({ className, ...props }: React.ComponentProps<"select">) {
    return <select className={cx(CONTROL, "h-9 pr-8", className)} {...props} />;
}
