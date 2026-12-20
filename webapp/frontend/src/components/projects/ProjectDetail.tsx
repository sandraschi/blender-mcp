import { FileCode, FolderOpen, Loader2, Save, X } from "lucide-react";
import { useEffect, useState } from "react";
import { type Project, projectsApi } from "../../api/projects";

function size(bytes: number) {
  if (!bytes) return "-";
  return bytes > 1e6 ? `${(bytes / 1e6).toFixed(1)} MB` : `${Math.round(bytes / 1e3)} KB`;
}

/** Right-hand drawer: metadata (editable), files, last build log and the build script. */
export default function ProjectDetail({
  slug,
  version,
  onClose,
  onSaved,
}: {
  slug: string;
  version: number;
  onClose: () => void;
  onSaved: (p: Project) => void;
}) {
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState({ title: "", description: "", category: "" });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let alive = true;
    projectsApi
      .get(slug)
      .then((p) => {
        if (!alive) return;
        setProject(p);
        setDraft({ title: p.title, description: p.description, category: p.category });
      })
      .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)));
    return () => {
      alive = false;
    };
  }, [slug, version]);

  const dirty =
    project &&
    (draft.title !== project.title || draft.description !== project.description || draft.category !== project.category);

  const save = async () => {
    setSaving(true);
    try {
      const p = await projectsApi.update(slug, draft);
      setProject({ ...project, ...p });
      onSaved(p);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const thumb = project ? projectsApi.thumbnailSrc(project) : null;

  return (
    <aside
      className="fixed right-0 top-0 bottom-0 z-40 w-full max-w-xl bg-card border-l border-border shadow-2xl flex flex-col"
      data-testid="project-detail"
    >
      <div className="flex items-center justify-between px-5 py-4 border-b border-border">
        <h3 className="font-semibold text-lg truncate">{project?.title ?? slug}</h3>
        <button type="button" onClick={onClose} className="p-1 rounded hover:bg-accent/50" aria-label="Close details">
          <X className="w-5 h-5" />
        </button>
      </div>
      <div className="flex-1 overflow-y-auto p-5 space-y-5">
        {error && <p className="text-sm text-red-400">{error}</p>}
        {!project && !error && <Loader2 className="w-6 h-6 animate-spin text-muted-foreground" />}
        {project && (
          <>
            {thumb ? (
              <img src={thumb} alt={project.title} className="w-full rounded-lg border border-border" />
            ) : (
              <div className="aspect-video rounded-lg border border-dashed border-border flex items-center justify-center text-muted-foreground text-sm">
                No thumbnail yet - rebuild the project
              </div>
            )}

            <section className="space-y-3">
              <input
                value={draft.title}
                onChange={(e) => setDraft({ ...draft, title: e.target.value })}
                className="w-full px-3 py-2 rounded-md bg-background border border-border font-medium"
                aria-label="Title"
              />
              <textarea
                value={draft.description}
                onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                rows={4}
                className="w-full px-3 py-2 rounded-md bg-background border border-border text-sm"
                aria-label="Description"
              />
              <div className="flex gap-2">
                <input
                  value={draft.category}
                  onChange={(e) => setDraft({ ...draft, category: e.target.value })}
                  className="flex-1 px-3 py-2 rounded-md bg-background border border-border text-sm"
                  aria-label="Category"
                />
                <button
                  type="button"
                  onClick={() => void save()}
                  disabled={!dirty || saving}
                  className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-primary text-primary-foreground disabled:opacity-50"
                >
                  {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                  Save
                </button>
              </div>
            </section>

            <section className="text-sm space-y-1">
              <h4 className="font-semibold mb-2 flex items-center gap-2">
                <FolderOpen className="w-4 h-4" /> Files
              </h4>
              <div className="font-mono text-xs break-all text-muted-foreground">{project.folder}</div>
              <div>
                scene.blend: {project.has_blend ? size(project.blend_bytes) : "not built yet"}
                {project.min_blender && (
                  <span className="text-muted-foreground"> - needs Blender {project.min_blender}+</span>
                )}
              </div>
              {project.exports.length > 0 && <div>exports/: {project.exports.join(", ")}</div>}
              {project.tags.length > 0 && (
                <div className="flex flex-wrap gap-1 pt-1">
                  {project.tags.map((t) => (
                    <span key={t} className="px-2 py-0.5 rounded bg-muted text-xs">
                      {t}
                    </span>
                  ))}
                </div>
              )}
            </section>

            {project.last_build && (
              <section className="text-sm">
                <h4 className="font-semibold mb-2">
                  Last {project.last_build.kind}:{" "}
                  <span className={project.last_build.ok ? "text-emerald-400" : "text-red-400"}>
                    {project.last_build.ok ? "ok" : "failed"}
                  </span>{" "}
                  <span className="text-muted-foreground font-normal">
                    {new Date(project.last_build.at).toLocaleString()} - {project.last_build.seconds}s - Blender{" "}
                    {project.last_build.blender_version ?? "?"}
                  </span>
                </h4>
                {project.last_build.error && <p className="text-red-400 mb-2">{project.last_build.error}</p>}
                <pre className="text-xs bg-background border border-border rounded-md p-3 max-h-56 overflow-auto whitespace-pre-wrap">
                  {project.last_build.log_tail}
                </pre>
              </section>
            )}

            <section className="text-sm">
              <h4 className="font-semibold mb-2 flex items-center gap-2">
                <FileCode className="w-4 h-4" /> build.py
              </h4>
              {project.build_source ? (
                <pre className="text-xs bg-background border border-border rounded-md p-3 max-h-96 overflow-auto">
                  {project.build_source}
                </pre>
              ) : (
                <p className="text-muted-foreground">
                  No build script: this project was saved from Blender. It can be opened and re-rendered, not rebuilt.
                </p>
              )}
            </section>
          </>
        )}
      </div>
    </aside>
  );
}
