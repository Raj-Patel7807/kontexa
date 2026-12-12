import { redirect } from "next/navigation";

/** Merged into /chat; kept so old links keep working. */
export default function Page() {
    redirect("/chat");
}
