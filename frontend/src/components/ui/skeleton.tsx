import * as React from "react";

export function Skeleton({
    className = "",
    ...props
}: React.HTMLAttributes<HTMLDivElement>) {
    return (
        <div
            className={`skeleton rounded-md ${className}`}
            {...props}
        />
    );
}
