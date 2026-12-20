/**
 * Incremental Server-Sent Events parser. Feed it decoded text as it arrives; it returns the
 * complete events found so far and keeps any partial event for the next call.
 */

export interface SseEvent {
    event: string;
    data: string;
}

export class SseParser {
    private buffer = "";
    private event = "";
    private data: string[] = [];

    push(chunk: string): SseEvent[] {
        this.buffer += chunk;
        const lines = this.buffer.split(/\r\n|\r|\n/);
        this.buffer = lines.pop() ?? "";
        const events: SseEvent[] = [];
        for (const line of lines) {
            if (line === "") {
                if (this.data.length > 0) {
                    events.push({ event: this.event || "message", data: this.data.join("\n") });
                }
                this.event = "";
                this.data = [];
            } else if (line.startsWith(":")) {
                continue;
            } else {
                const colon = line.indexOf(":");
                const field = colon === -1 ? line : line.slice(0, colon);
                let value = colon === -1 ? "" : line.slice(colon + 1);
                if (value.startsWith(" ")) value = value.slice(1);
                if (field === "event") this.event = value;
                else if (field === "data") this.data.push(value);
            }
        }
        return events;
    }
}
