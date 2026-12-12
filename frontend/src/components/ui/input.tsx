import * as React from "react";

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
    label?: string;
    error?: string;
    helperText?: string;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
    ({ className = "", label, error, helperText, id, ...props }, ref) => {
        const inputId =
            id ||
            (label ? label.toLowerCase().replace(/\s+/g, "-") : undefined);

        return (
            <div className="w-full flex flex-col gap-1.5 text-left">
                {label && (
                    <label
                        htmlFor={inputId}
                        className="text-[13px] font-medium text-zinc-300 select-none"
                    >
                        {label}
                    </label>
                )}
                <input
                    id={inputId}
                    ref={ref}
                    aria-invalid={!!error}
                    aria-describedby={error ? `${inputId}-error` : undefined}
                    className={`w-full h-10 rounded-lg bg-zinc-900/70 border px-3 text-sm text-zinc-100 placeholder:text-zinc-500 shadow-card focus:outline-none focus:ring-4 transition-[border-color,box-shadow] ${
                        error
                            ? "border-rose-500/70 focus:ring-rose-500/20 text-rose-100"
                            : "border-white/[0.08] hover:border-white/15 focus:border-indigo-500/80 focus:ring-indigo-500/20"
                    } ${className}`}
                    {...props}
                />
                {error && (
                    <span
                        id={`${inputId}-error`}
                        className="text-xs text-rose-400 font-medium"
                    >
                        {error}
                    </span>
                )}
                {!error && helperText && (
                    <span className="text-xs text-zinc-400">{helperText}</span>
                )}
            </div>
        );
    },
);

Input.displayName = "Input";
