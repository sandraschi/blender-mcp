import { CheckCircle2, Circle, XCircle } from "lucide-react";
import type { TourResult, TourStep } from "../../api/projects";

interface Props {
  steps: TourStep[];
  results: TourResult[];
  next: number;
  prepared: boolean;
  testid: string;
}

/** Steps of the tour or a prompt build: status, tool call, and the arguments of the next one. */
export default function StepList({ steps, results, next, prepared, testid }: Props) {
  const resultFor = (i: number) => results.find((r) => r.index === i);
  return (
    <ol className="grid gap-1.5 xl:grid-cols-2">
      {steps.map((s, i) => {
        const r = resultFor(i);
        const current = prepared && i === next && next < steps.length;
        return (
          <li
            key={i}
            className={`rounded-md border px-3 py-2 text-sm ${current ? "border-primary bg-background" : "border-border/60"}`}
            data-testid={`${testid}-${i}`}
          >
            <div className="flex items-center gap-2">
              {r?.ok ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
              ) : r && !r.ok ? (
                <XCircle className="w-4 h-4 text-red-400 shrink-0" />
              ) : (
                <Circle className="w-4 h-4 text-muted-foreground shrink-0" />
              )}
              <span className="font-medium">
                {i + 1}. {s.title}
              </span>
              <code className="ml-auto text-xs text-muted-foreground">
                {s.tool}
                {typeof s.args.operation === "string" ? `.${s.args.operation}` : ""}
              </code>
              {r && <span className="text-xs text-muted-foreground">{r.ms} ms</span>}
            </div>
            {s.say && <p className="text-muted-foreground mt-0.5">{s.say}</p>}
            {r && !r.ok && <p className="text-red-400 mt-1 break-words">{r.error}</p>}
            {current && (
              <pre className="mt-1 text-xs bg-muted/40 rounded p-2 overflow-x-auto">{JSON.stringify(s.args)}</pre>
            )}
          </li>
        );
      })}
    </ol>
  );
}
