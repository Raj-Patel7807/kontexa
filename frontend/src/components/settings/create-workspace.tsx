"use client";

import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, errorMessage } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";

export function CreateWorkspace({ onCreated }: { onCreated?: (id: string) => void }) {
    const client = useQueryClient();
    const [name, setName] = React.useState("");
    const create = useMutation({
        mutationFn: () =>
            api<{ id: string }>("/workspaces", { method: "POST", body: { name: name.trim() } }),
        onSuccess: async (workspace) => {
            await client.invalidateQueries({ queryKey: ["me"] });
            onCreated?.(workspace.id);
        },
    });
    return (
        <form
            className="space-y-4"
            onSubmit={(event) => {
                event.preventDefault();
                create.mutate();
            }}
        >
            <Field
                label="Workspace name"
                error={create.error ? errorMessage(create.error) : null}
                hint="Repositories, tasks and members belong to a workspace."
            >
                {(props) => (
                    <Input
                        {...props}
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        minLength={2}
                        maxLength={100}
                        required
                    />
                )}
            </Field>
            <Button type="submit" variant="primary" busy={create.isPending}>
                Create workspace
            </Button>
        </form>
    );
}
