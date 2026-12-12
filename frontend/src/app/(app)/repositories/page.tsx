import { redirect } from "next/navigation";

/** Merged into /connectors; kept so old links keep working. */
export default function Page() {
    redirect("/connectors");
}
