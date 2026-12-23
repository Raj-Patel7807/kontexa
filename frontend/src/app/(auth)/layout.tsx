import { CodeView } from "@/components/code-view";
import { Logo } from "@/components/logo";
import { ThemeButton } from "@/components/theme";

const SPECIMEN = `def accept(self, delivery: Delivery) -> bool:
    if not self.signature_valid(delivery):
        raise InvalidSignature(delivery.id)
    if self.seen.add_if_absent(delivery.id):
        self.queue.publish(delivery)
        return True
    return False`;

/** Sign-in pages: what the product does on one side, the form on the other. */
export default function AuthLayout({ children }: { children: React.ReactNode }) {
    return (
        <div className="grid min-h-full lg:grid-cols-[1.15fr_1fr]">
            <section className="hidden flex-col justify-between border-r bg-surface p-10 lg:flex xl:p-14">
                <Logo />
                <div className="max-w-xl">
                    <h1 className="text-[2.75rem] font-medium leading-[1.08] tracking-[-0.03em] text-balance">
                        Ask about the code. Check the lines behind the answer.
                    </h1>
                    <p className="mt-5 max-w-md text-[15px] leading-relaxed text-muted">
                        Kontexa reads your GitHub repository, explains it, reviews changes and
                        prepares pull requests from plans you approve.
                    </p>
                    <figure className="mt-10 overflow-hidden rounded-md border">
                        <figcaption className="border-b bg-canvas px-4 py-3 text-[15px]">
                            <span className="text-muted">Can a webhook run twice?</span>
                            <span className="mt-1 block">
                                No. A delivery is published only the first time its id is stored.
                                <span className="ml-1.5 whitespace-nowrap rounded-sm border-l-2 border-accent bg-accent-soft px-1.5 font-mono text-[12px] text-accent">
                                    webhooks.py:44–46
                                </span>
                            </span>
                        </figcaption>
                        <CodeView
                            code={SPECIMEN}
                            language="python"
                            firstLine={41}
                            marked={[44, 46]}
                        />
                    </figure>
                </div>
                <p className="text-[13px] text-faint">
                    Nothing is written to your repository until you approve it.
                </p>
            </section>
            <section className="flex flex-col p-6 sm:p-10">
                <div className="flex items-center justify-between lg:justify-end">
                    <span className="lg:hidden">
                        <Logo />
                    </span>
                    <ThemeButton />
                </div>
                <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">
                    {children}
                </div>
            </section>
        </div>
    );
}
