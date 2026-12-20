import {
    BookOpenText,
    Bug,
    FlaskConical,
    FolderTree,
    GitPullRequest,
    ListChecks,
    MessagesSquare,
    SlidersHorizontal,
} from "lucide-react";

/** Everything that can be done inside one repository; `slug` is the URL segment. */
export const STUDIO_TOOLS = [
    { slug: "", label: "Explorer", icon: FolderTree },
    { slug: "chat", label: "Chat", icon: MessagesSquare },
    { slug: "explain", label: "Explain", icon: BookOpenText },
    { slug: "bugs", label: "Bug hunter", icon: Bug },
    { slug: "tests", label: "Test studio", icon: FlaskConical },
    { slug: "review", label: "Code review", icon: GitPullRequest },
    { slug: "tasks", label: "Tasks", icon: ListChecks },
    { slug: "settings", label: "Repository settings", icon: SlidersHorizontal },
];
