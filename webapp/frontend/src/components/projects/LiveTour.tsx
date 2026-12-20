import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Circle,
  Loader2,
  Pause,
  Play,
  Save,
  SkipForward,
  XCircle,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, projectsApi, type TourState, tourApi } from "../../api/projects";

interface Props {
  onNotify: (kind: "ok" | "error", text: string) => void;
  onSaved: () => void;
}

/** Hands-on tour: each step is a real MCP tool call, run in the open Blender window. */
export default function LiveTour({ onNotify, onSaved }: Props) {
  const [tour, setTour] = useState<TourState | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const [stepsOpen, setShowSteps] = useState(false);
  const notifyRef = useRef(onNotify);
  notifyRef.current = onNotify;

  const load = useCallback(async () => {
    try {
      setTour(await tourApi.get());
    } catch (e) {
      notifyRef.current("error", e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // follow a background "run all"
  useEffect(() => {
    if (!tour?.running) return;
    const t = setInterval(() => void load(), 800);
    return () => clearInterval(t);
  }, [tour?.running, load]);

  const act = async (label: string, fn: () => Promise<TourState>) => {
    setBusy(label);
    try {
      const next = await fn();
      setTour(next);
      const last = next.results.at(-1);
      if (last && !last.ok) onNotify("error", `Step ${last.index + 1} (${last.title}) failed: ${last.error}`);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.message.includes("unsaved")) {
        setConfirmDiscard(true);
      } else {
        onNotify("error", e instanceof Error ? e.message : String(e));
      }
    } finally {
      setBusy(null);
    }
  };

  const saveToDepot = async () => {
    setBusy("save");
    try {
      const p = await projectsApi.create({
        title: "MCP Tour",
        description: "Built step by step by the hands-on tour: each step was one MCP tool call in the Blender window.",
        category: "tour",
        from_session: true,
      });
      onNotify("ok", `Saved the tour scene to the depot as "${p.title}".`);
      onSaved();
    } catch (e) {
      onNotify("error", e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  if (!tour) return null;
  const showSteps = stepsOpen || tour.prepared;
  const resultFor = (i: number) => tour.results.find((r) => r.index === i);
  const working = busy !== null || tour.running;

  return (
    <section className="rounded-lg border border-primary/30 bg-primary/5 p-4 space-y-3" data-testid="live-tour">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Hands-on tour</h2>
          <p className="text-sm text-muted-foreground max-w-2xl">
            Watch the Blender window: every step below is one real MCP tool call, the same one an agent makes. Each call
            is one undo step there (Ctrl+Z). Starting opens Blender if needed and gives the tour an empty scene.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={working}
            onClick={() => void act("prepare", () => tourApi.prepare(false))}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-md bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
            data-testid="tour-start"
          >
            {busy === "prepare" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            {tour.prepared ? "Restart" : "Start tour"}
          </button>
          <button
            type="button"
            disabled={working || !tour.prepared || tour.next === 0}
            onClick={() => void act("back", tourApi.back)}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-secondary text-secondary-foreground hover:bg-secondary/80 disabled:opacity-50"
            title="Undo the last step in Blender"
            data-testid="tour-back"
          >
            {busy === "back" ? <Loader2 className="w-4 h-4 animate-spin" /> : <ChevronLeft className="w-4 h-4" />}
            Back
          </button>
          <button
            type="button"
            disabled={working || !tour.prepared || tour.done}
            onClick={() => void act("step", tourApi.step)}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-secondary text-secondary-foreground hover:bg-secondary/80 disabled:opacity-50"
            data-testid="tour-next"
          >
            {busy === "step" ? <Loader2 className="w-4 h-4 animate-spin" /> : <ChevronRight className="w-4 h-4" />}
            Next step
          </button>
          {tour.running ? (
            <button
              type="button"
              onClick={() => void act("pause", tourApi.pause)}
              className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-amber-500/80 text-black hover:bg-amber-500"
              title="Stop after the step in progress"
              data-testid="tour-pause"
            >
              <Pause className="w-4 h-4" /> Pause
            </button>
          ) : (
            <button
              type="button"
              disabled={working || !tour.prepared || tour.done}
              onClick={() => void act("run", tourApi.run)}
              className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-secondary text-secondary-foreground hover:bg-secondary/80 disabled:opacity-50"
              title="Run the remaining steps with a short pause between them"
              data-testid="tour-run"
            >
              <SkipForward className="w-4 h-4" /> Run the rest
            </button>
          )}
          <button
            type="button"
            disabled={working || !tour.done}
            onClick={() => void saveToDepot()}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-secondary text-secondary-foreground hover:bg-secondary/80 disabled:opacity-50"
            data-testid="tour-save"
          >
            {busy === "save" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
            Save to depot
          </button>
        </div>
      </div>

      {confirmDiscard && (
        <div className="flex flex-wrap items-center gap-3 px-3 py-2 rounded-md border border-amber-500/40 bg-amber-500/10 text-sm">
          <span>Blender has unsaved changes. The tour replaces the scene with an empty one.</span>
          <button
            type="button"
            onClick={() => {
              setConfirmDiscard(false);
              void act("prepare", () => tourApi.prepare(true));
            }}
            className="px-2 py-1 rounded bg-amber-500/80 text-black font-medium"
            data-testid="tour-discard"
          >
            Discard them and start
          </button>
          <button type="button" onClick={() => setConfirmDiscard(false)} className="px-2 py-1 rounded bg-secondary">
            Cancel
          </button>
        </div>
      )}

      {!showSteps ? (
        <button
          type="button"
          onClick={() => setShowSteps(true)}
          className="text-sm text-primary hover:underline"
          data-testid="tour-show-steps"
        >
          Show the {tour.steps.length} steps
        </button>
      ) : (
        <ol className="grid gap-1.5 xl:grid-cols-2">
          {tour.steps.map((s, i) => {
            const r = resultFor(i);
            const current = tour.prepared && i === tour.next && !tour.done;
            return (
              <li
                key={s.title}
                className={`rounded-md border px-3 py-2 text-sm ${current ? "border-primary bg-background" : "border-border/60"}`}
                data-testid={`tour-step-${i}`}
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
                <p className="text-muted-foreground mt-0.5">{s.say}</p>
                {r && !r.ok && <p className="text-red-400 mt-1 break-words">{r.error}</p>}
                {current && (
                  <pre className="mt-1 text-xs bg-muted/40 rounded p-2 overflow-x-auto">{JSON.stringify(s.args)}</pre>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
