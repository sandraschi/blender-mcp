import { ChevronLeft, ChevronRight, Eye, Loader2, Pause, Redo2, Save, SkipForward, Sparkles } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, type BuildLLM, type BuildModels, type BuildState, buildApi, projectsApi } from "../../api/projects";
import StepList from "./StepList";

interface Props {
  onNotify: (kind: "ok" | "error", text: string) => void;
  onSaved: () => void;
}

const EXAMPLES = ["a mid-century modern living room", "a Kyoto machiya style house", "a donkey"];
const MODEL_KEY = "blender-mcp.build.model"; // "" = automatic, else "lmstudio:<id>" / "ollama:<id>"
const BASE = { lmstudio: "http://127.0.0.1:1234", ollama: "http://127.0.0.1:11434" } as const;

function llmFor(choice: string, models: BuildModels | null): BuildLLM | null {
  const [src, ...rest] = choice.split(":");
  const id = rest.join(":");
  if ((src !== "lmstudio" && src !== "ollama") || !id) return null; // automatic: the backend picks
  const m = models?.[src].find((x) => x.id === id);
  return { base_url: BASE[src], model: id, vision: m?.vision ?? false };
}

const btn =
  "flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-secondary text-secondary-foreground hover:bg-secondary/80 disabled:opacity-50";

/** Build from a prompt: a language model plans real tool calls, stepped through in the open Blender window. */
export default function PromptBuild({ onNotify, onSaved }: Props) {
  const [state, setState] = useState<BuildState | null>(null);
  const [models, setModels] = useState<BuildModels | null>(null);
  const [choice, setChoice] = useState(() => localStorage.getItem(MODEL_KEY) ?? "");
  const [text, setText] = useState("");
  const [keepScene, setKeepScene] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const notifyRef = useRef(onNotify);
  notifyRef.current = onNotify;

  const load = useCallback(async () => {
    try {
      setState(await buildApi.get());
    } catch (e) {
      notifyRef.current("error", e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void load();
    buildApi
      .models()
      .then(setModels)
      .catch(() => setModels(null));
  }, [load]);

  useEffect(() => {
    if (!state?.running) return;
    const t = setInterval(() => void load(), 800);
    return () => clearInterval(t);
  }, [state?.running, load]);

  const pickModel = (v: string) => {
    setChoice(v);
    localStorage.setItem(MODEL_KEY, v);
  };

  const act = async (label: string, fn: () => Promise<BuildState>) => {
    setBusy(label);
    try {
      const next = await fn();
      setState(next);
      const last = next.results.at(-1);
      if (label !== "plan" && last && !last.ok) {
        onNotify("error", `Step ${last.index + 1} (${last.title}) failed: ${last.error}`);
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.message.includes("unsaved")) setConfirmDiscard(true);
      else onNotify("error", e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const plan = (force: boolean) =>
    act("plan", () => buildApi.plan({ prompt: text, keep_scene: keepScene, force, llm: llmFor(choice, models) }));

  const saveToDepot = async () => {
    if (!state) return;
    setBusy("save");
    try {
      const p = await projectsApi.create({
        title: state.title || state.prompt,
        description: `Built from the prompt "${state.prompt}" with ${state.model?.model ?? "a language model"}: each step was one MCP tool call in the Blender window.`,
        category: "prompt",
        from_session: true,
      });
      onNotify("ok", `Saved the scene to the depot as "${p.title}".`);
      onSaved();
    } catch (e) {
      onNotify("error", e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  if (!state) return null;
  const working = busy !== null || state.running || state.planning || state.reviewing;
  const hasPlan = state.prepared && state.steps.length > 0;
  const stuck = state.results.find((r) => r.index === state.next && !r.ok);
  const auto = models?.default;

  return (
    <section className="rounded-lg border border-primary/30 bg-primary/5 p-4 space-y-3" data-testid="prompt-build">
      <div>
        <h2 className="text-lg font-semibold flex items-center gap-2">
          <Sparkles className="w-5 h-5 text-primary" /> Build from a prompt
        </h2>
        <p className="text-sm text-muted-foreground max-w-3xl">
          A language model plans the scene as real MCP tool calls; you step through them in the Blender window like the
          tour (each call is one undo step). Rooms, houses and furniture work well. Animals and people need a text-to-3D
          backend; without one they come out stylised from primitives.
        </p>
      </div>

      <div className="flex flex-col gap-2">
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={2}
          placeholder="Describe what to build, e.g. a Kyoto machiya style house with a small garden"
          className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
          data-testid="prompt-text"
        />
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => setText(`make ${ex}`)}
              className="px-2 py-0.5 rounded-full border border-border/70 text-muted-foreground hover:text-foreground"
            >
              {ex}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <label className="flex items-center gap-2">
            Model
            <select
              value={choice}
              onChange={(e) => pickModel(e.target.value)}
              className="rounded-md border border-border bg-background px-2 py-1"
              data-testid="prompt-model"
            >
              <option value="">Automatic{auto ? ` (${auto.model})` : " (none found)"}</option>
              {models?.lmstudio.map((m) => (
                <option key={`l${m.id}`} value={`lmstudio:${m.id}`}>
                  LM Studio: {m.id}
                  {m.loaded ? " (loaded)" : ""}
                  {m.vision ? " - vision" : ""}
                </option>
              ))}
              {models?.ollama.map((m) => (
                <option key={`o${m.id}`} value={`ollama:${m.id}`}>
                  Ollama: {m.id}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2" title="Off: the build starts from an empty scene">
            <input type="checkbox" checked={keepScene} onChange={(e) => setKeepScene(e.target.checked)} />
            Add to the current scene
          </label>
          <button
            type="button"
            disabled={working || !text.trim()}
            onClick={() => void plan(false)}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-md bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
            data-testid="prompt-plan"
          >
            {busy === "plan" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
            {busy === "plan" ? "Planning (up to a minute)" : "Plan the build"}
          </button>
        </div>
      </div>

      {confirmDiscard && (
        <div className="flex flex-wrap items-center gap-3 px-3 py-2 rounded-md border border-amber-500/40 bg-amber-500/10 text-sm">
          <span>Blender has unsaved changes. The build starts from an empty scene.</span>
          <button
            type="button"
            onClick={() => {
              setConfirmDiscard(false);
              void plan(true);
            }}
            className="px-2 py-1 rounded bg-amber-500/80 text-black font-medium"
            data-testid="prompt-discard"
          >
            Discard them and plan
          </button>
          <button type="button" onClick={() => setConfirmDiscard(false)} className="px-2 py-1 rounded bg-secondary">
            Cancel
          </button>
        </div>
      )}

      {hasPlan && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-sm">
              <span className="font-medium">{state.title}</span>
              <span className="text-muted-foreground">
                {" "}
                - {state.next} of {state.steps.length} steps done
                {state.model ? `, planned by ${state.model.model}` : ""}
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={working || state.next === 0}
                onClick={() => void act("back", buildApi.back)}
                className={btn}
                title="Undo the last step in Blender"
                data-testid="prompt-back"
              >
                {busy === "back" ? <Loader2 className="w-4 h-4 animate-spin" /> : <ChevronLeft className="w-4 h-4" />}
                Back
              </button>
              <button
                type="button"
                disabled={working || state.done}
                onClick={() => void act("step", buildApi.step)}
                className={btn}
                data-testid="prompt-next"
              >
                {busy === "step" ? <Loader2 className="w-4 h-4 animate-spin" /> : <ChevronRight className="w-4 h-4" />}
                {stuck ? "Retry step" : "Next step"}
              </button>
              {stuck && (
                <button
                  type="button"
                  disabled={working}
                  onClick={() => void act("skip", buildApi.skip)}
                  className={btn}
                  title="Leave this step out and go on"
                  data-testid="prompt-skip"
                >
                  <Redo2 className="w-4 h-4" /> Skip it
                </button>
              )}
              {state.running ? (
                <button
                  type="button"
                  onClick={() => void act("pause", buildApi.pause)}
                  className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-amber-500/80 text-black hover:bg-amber-500"
                  title="Stop after the step in progress"
                  data-testid="prompt-pause"
                >
                  <Pause className="w-4 h-4" /> Pause
                </button>
              ) : (
                <button
                  type="button"
                  disabled={working || state.done}
                  onClick={() => void act("run", buildApi.run)}
                  className={btn}
                  title="Run the remaining steps with a short pause between them; stops at a failed step"
                  data-testid="prompt-run"
                >
                  <SkipForward className="w-4 h-4" /> Run the rest
                </button>
              )}
              <button
                type="button"
                disabled={working || state.next === 0}
                onClick={() => void act("review", () => buildApi.review(llmFor(choice, models)))}
                className={btn}
                title="Show the model the scene (a screenshot if it has vision) and let it add fix-up steps"
                data-testid="prompt-review"
              >
                {busy === "review" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Eye className="w-4 h-4" />}
                Review and fix
              </button>
              <button
                type="button"
                disabled={working || state.next === 0}
                onClick={() => void saveToDepot()}
                className={btn}
                data-testid="prompt-save"
              >
                {busy === "save" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                Save to depot
              </button>
            </div>
          </div>
          {state.notes.length > 0 && (
            <ul className="text-xs text-muted-foreground list-disc pl-5 space-y-0.5" data-testid="prompt-notes">
              {state.notes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          )}
          <StepList
            steps={state.steps}
            results={state.results}
            next={state.next}
            prepared={state.prepared}
            testid="prompt-step"
          />
        </>
      )}
    </section>
  );
}
