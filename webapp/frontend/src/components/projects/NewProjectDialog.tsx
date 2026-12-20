import { Loader2, X } from "lucide-react";
import { useState } from "react";
import { type Project, projectsApi } from "../../api/projects";
import { useBlenderSession } from "../../store/session";

const CATEGORIES = [
  "general",
  "materials",
  "geometry-nodes",
  "animation",
  "physics",
  "grease-pencil",
  "video-editing",
  "architecture",
  "export",
];

export default function NewProjectDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (p: Project) => void;
}) {
  const live = useBlenderSession((s) => s.status?.bridge ?? false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("general");
  const [fromSession, setFromSession] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      onCreated(await projectsApi.create({ title, description, category, from_session: fromSession && live }));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4"
      data-testid="new-project-dialog"
    >
      <div className="w-full max-w-lg bg-card border border-border rounded-xl shadow-xl">
        <div className="flex items-center justify-between px-5 py-4 border-b border-border">
          <h3 className="font-semibold text-lg">New project</h3>
          <button type="button" onClick={onClose} className="p-1 rounded hover:bg-accent/50" aria-label="Close">
            <X className="w-5 h-5" />
          </button>
        </div>
        <div className="p-5 space-y-4">
          <label className="block text-sm">
            <span className="text-muted-foreground">Title</span>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="mt-1 w-full px-3 py-2 rounded-md bg-background border border-border"
              placeholder="Product shot, kitchen layout, ..."
              data-testid="new-project-title"
            />
          </label>
          <label className="block text-sm">
            <span className="text-muted-foreground">Description</span>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={3}
              className="mt-1 w-full px-3 py-2 rounded-md bg-background border border-border"
            />
          </label>
          <label className="block text-sm">
            <span className="text-muted-foreground">Category</span>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="mt-1 w-full px-3 py-2 rounded-md bg-background border border-border"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
          <label className={`flex items-start gap-2 text-sm ${live ? "" : "opacity-50"}`}>
            <input
              type="checkbox"
              checked={fromSession && live}
              disabled={!live}
              onChange={(e) => setFromSession(e.target.checked)}
              className="mt-1"
            />
            <span>
              Save the scene that is open in Blender into this project
              <span className="block text-muted-foreground">
                {live
                  ? "A copy is saved; your Blender file stays as it is."
                  : "Start Blender first. Without it the project gets a starter build.py."}
              </span>
            </span>
          </label>
          {error && <p className="text-sm text-red-400">{error}</p>}
        </div>
        <div className="flex justify-end gap-2 px-5 py-4 border-t border-border">
          <button type="button" onClick={onClose} className="px-3 py-1.5 text-sm rounded-md bg-secondary">
            Cancel
          </button>
          <button
            type="button"
            onClick={() => void submit()}
            disabled={busy || !title.trim()}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-md bg-primary text-primary-foreground disabled:opacity-60"
            data-testid="new-project-create"
          >
            {busy && <Loader2 className="w-4 h-4 animate-spin" />}
            Create
          </button>
        </div>
      </div>
    </div>
  );
}
