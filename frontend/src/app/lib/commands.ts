"use client";

import * as React from "react";

/**
 * App-wide commands raised by the command menu. A page that is already open handles a command
 * at once; a page opened by the command reads it as pending when it mounts.
 */
export type AppCommand = "new-chat" | "upload-document";

let pending: AppCommand | null = null;
const listeners = new Set<(command: AppCommand) => void>();

export function issueCommand(command: AppCommand): void {
    pending = command;
    listeners.forEach((listener) => listener(command));
}

/** True while `command` waits for its page; read it in a state initializer. */
export function isCommandPending(command: AppCommand): boolean {
    return pending === command;
}

/** Handle `command` while mounted, and mark a pending one as handled. */
export function useCommand(command: AppCommand, handler: () => void): void {
    const handlerRef = React.useRef(handler);
    React.useEffect(() => {
        handlerRef.current = handler;
    });
    React.useEffect(() => {
        if (pending === command) pending = null;
        const listener = (issued: AppCommand) => {
            if (issued !== command) return;
            pending = null;
            handlerRef.current();
        };
        listeners.add(listener);
        return () => {
            listeners.delete(listener);
        };
    }, [command]);
}
