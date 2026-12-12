import { redirect } from "next/navigation";

/** Merged into /knowledge; kept so old links keep working. */
export default function Page() {
    redirect("/knowledge");
}
