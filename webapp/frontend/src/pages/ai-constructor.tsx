import { CheckCircle2, X, XCircle } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import PromptBuild from "../components/projects/PromptBuild";

interface Notice {
  id: number;
  kind: "ok" | "error";
  text: string;
}

/** AI Constructor: the prompt builder on a page of its own (it is also on the Projects page). */
export default function AIConstructor() {
  const [notices, setNotices] = useState<Notice[]>([]);
  const notify = (kind: Notice["kind"], text: string) =>
    setNotices((prev) => [...prev.slice(-3), { id: Date.now() + Math.random(), kind, text }]);

  return (
    <div className="p-6 space-y-4 max-w-6xl">
      <div>
        <h1 className="text-2xl font-bold">AI Constructor</h1>
        <p className="text-sm text-muted-foreground">
          Describe a scene; a language model plans it as tool calls and Blender builds it step by step. Saved builds
          appear on the{" "}
          <Link to="/projects" className="text-primary hover:underline">
            Projects
          </Link>{" "}
          page.
        </p>
      </div>
      {notices.map((n) => (
        <div
          key={n.id}
          className={`flex items-start gap-2 px-3 py-2 rounded-md text-sm border ${
            n.kind === "ok" ? "border-emerald-500/40 bg-emerald-500/10" : "border-red-500/40 bg-red-500/10"
          }`}
        >
          {n.kind === "ok" ? <CheckCircle2 className="w-4 h-4 mt-0.5" /> : <XCircle className="w-4 h-4 mt-0.5" />}
          <span className="flex-1 break-words">{n.text}</span>
          <button
            type="button"
            onClick={() => setNotices((prev) => prev.filter((x) => x.id !== n.id))}
            aria-label="Dismiss"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      ))}
      <PromptBuild onNotify={notify} onSaved={() => notify("ok", "Open the Projects page to see it.")} />
    </div>
  );
}
