/** Remembers which workspace asked for GitHub access while the browser is on github.com. */

const KEY = "kontexa:connecting";

export function leaveToConnect(workspaceId: string, url: string): void {
    sessionStorage.setItem(KEY, workspaceId);
    window.location.assign(url);
}

export function takeConnectingWorkspace(): string | null {
    const id = sessionStorage.getItem(KEY);
    sessionStorage.removeItem(KEY);
    return id;
}
