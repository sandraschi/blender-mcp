import {
  Copy,
  ExternalLink,
  Hammer,
  ImageIcon,
  Info,
  LayoutGrid,
  List,
  Loader2,
  Plus,
  RefreshCw,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ApiError, type Project, projectsApi } from "../api/projects";
import LiveTour from "../components/projects/LiveTour";
import NewProjectDialog from "../components/projects/NewProjectDialog";
import ProjectDetail from "../components/projects/ProjectDetail";
import PromptBuild from "../components/projects/PromptBuild";
import { useBlenderSession } from "../store/session";

const PAGE_SIZE = 20;
const VIEW_KEY = "blender-projects-view";
type Sort = "name" | "updated" | "size";
type Notice = { id: number; kind: "ok" | "error"; text: string };

function loadView(): "grid" | "list" {
  try {
    return localStorage.getItem(VIEW_KEY) === "list" ? "list" : "grid";
  } catch {
    return "grid";
  }
}

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [root, setRoot] = useState("");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState<Record<string, string>>({});
  const [notices, setNotices] = useState<Notice[]>([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("all");
  const [sort, setSort] = useState<Sort>("name");
  const [page, setPage] = useState(1);
  const [view, setView] = useState<"grid" | "list">(loadView);
  const [detail, setDetail] = useState<string | null>(null);
  const [detailVersion, setDetailVersion] = useState(0);
  const [creating, setCreating] = useState(false);
  const setSession = useBlenderSession((s) => s.set);
  const refreshSession = useBlenderSession((s) => s.refresh);

  const notify = (kind: Notice["kind"], text: string) =>
    setNotices((n) => [...n.slice(-3), { id: Date.now() + Math.random(), kind, text }]);

  const load = useCallback(async () => {
    try {
      const data = await projectsApi.list();
      setProjects(data.projects);
      setRoot(data.root);
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    try {
      localStorage.setItem(VIEW_KEY, view);
    } catch {
      // per-viewer convenience only
    }
  }, [view]);

  // reset to page 1 whenever the visible set changes
  useEffect(() => setPage(1), [search, category, sort]);

  const categories = useMemo(() => Array.from(new Set((projects ?? []).map((p) => p.category))).sort(), [projects]);

  const visible = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = (projects ?? []).filter(
      (p) =>
        (category === "all" || p.category === category) &&
        (!q || `${p.title} ${p.description} ${p.tags.join(" ")} ${p.slug}`.toLowerCase().includes(q)),
    );
    const byName = (a: Project, b: Project) => a.title.localeCompare(b.title);
    if (sort === "name") return list.sort(byName);
    if (sort === "updated")
      return list.sort((a, b) => {
        if (!a.updated) return b.updated ? 1 : byName(a, b);
        if (!b.updated) return -1;
        return b.updated.localeCompare(a.updated);
      });
    return list.sort((a, b) => {
      if (!a.blend_bytes) return b.blend_bytes ? 1 : byName(a, b);
      if (!b.blend_bytes) return -1;
      return b.blend_bytes - a.blend_bytes;
    });
  }, [projects, search, category, sort]);

  const pages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  const shown = visible.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const replace = (p: Project) =>
    setProjects((list) => (list ?? []).map((x) => (x.slug === p.slug ? { ...x, ...p, building: false } : x)));

  const run = async (p: Project, label: string, fn: () => Promise<void>) => {
    setBusy((b) => ({ ...b, [p.slug]: label }));
    try {
      await fn();
    } catch (e) {
      notify("error", `${p.title}: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(({ [p.slug]: _done, ...rest }) => rest);
      setDetailVersion((v) => v + 1);
    }
  };

  const openInBlender = (p: Project) =>
    run(p, p.has_blend ? "Opening in Blender..." : "Building, then opening...", async () => {
      let res: Awaited<ReturnType<typeof projectsApi.open>>;
      try {
        res = await projectsApi.open(p.slug);
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 409)) throw e;
        if (!window.confirm(`${e.message}\n\nOpen "${p.title}" anyway and discard those changes?`)) return;
        res = await projectsApi.open(p.slug, true);
      }
      setSession(res.session);
      void refreshSession();
      const how =
        res.session.action === "opened_in_running"
          ? "opened in the running Blender"
          : res.session.action === "starting"
            ? "Blender is starting (first start can take a while)"
            : "opened in a new Blender window";
      notify("ok", `${p.title}: ${how}${res.built ? " (built first)" : ""}.`);
      void load();
    });

  const rebuild = (p: Project) =>
    run(p, "Rebuilding...", async () => {
      const r = await projectsApi.rebuild(p.slug);
      replace(r.project);
      if (r.ok) notify("ok", `${p.title}: rebuilt in ${r.build.seconds}s with Blender ${r.build.blender_version}.`);
      else notify("error", `${p.title}: build failed - ${r.build.error}`);
    });

  const rethumb = (p: Project) =>
    run(p, "Rendering thumbnail...", async () => {
      const r = await projectsApi.thumbnail(p.slug);
      replace(r.project);
      notify(r.ok ? "ok" : "error", r.ok ? `${p.title}: thumbnail rendered.` : `${p.title}: ${r.build.error}`);
    });

  const duplicate = (p: Project) =>
    run(p, "Duplicating...", async () => {
      const copy = await projectsApi.duplicate(p.slug);
      notify("ok", `Created "${copy.title}".`);
      await load();
    });

  const remove = (p: Project) => {
    if (
      !window.confirm(`Delete "${p.title}"? It is moved to the depot's .trash folder and can be restored from there.`)
    )
      return;
    void run(p, "Deleting...", async () => {
      const r = await projectsApi.remove(p.slug);
      setProjects((list) => (list ?? []).filter((x) => x.slug !== p.slug));
      if (detail === p.slug) setDetail(null);
      notify("ok", `"${p.title}" moved to ${r.trashed_to}.`);
    });
  };

  const restoreDemos = async () => {
    try {
      const r = await projectsApi.restoreDemos();
      notify("ok", r.restored.length ? `Restored: ${r.restored.join(", ")}.` : "All demo projects are already there.");
      await load();
    } catch (e) {
      notify("error", e instanceof Error ? e.message : String(e));
    }
  };

  const actionBtn =
    "p-2 rounded-md text-muted-foreground hover:bg-accent/60 hover:text-foreground disabled:opacity-40 transition-colors";

  const actions = (p: Project) => {
    const working = busy[p.slug] || p.building;
    return (
      <div className="flex flex-wrap items-center gap-1">
        <button
          type="button"
          onClick={() => void openInBlender(p)}
          disabled={!!working}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium whitespace-nowrap bg-primary text-primary-foreground rounded-md hover:bg-primary/90 disabled:opacity-60"
          data-testid={`open-${p.slug}`}
        >
          <ExternalLink className="w-4 h-4" /> Open in Blender
        </button>
        <button
          type="button"
          className={actionBtn}
          title="Rebuild from build.py"
          disabled={!!working || !p.has_build}
          onClick={() => void rebuild(p)}
          data-testid={`rebuild-${p.slug}`}
        >
          <Hammer className="w-4 h-4" />
        </button>
        <button
          type="button"
          className={actionBtn}
          title="Render thumbnail"
          disabled={!!working || !p.has_blend}
          onClick={() => void rethumb(p)}
        >
          <ImageIcon className="w-4 h-4" />
        </button>
        <button
          type="button"
          className={actionBtn}
          title="Duplicate"
          disabled={!!working}
          onClick={() => void duplicate(p)}
        >
          <Copy className="w-4 h-4" />
        </button>
        <button
          type="button"
          className={actionBtn}
          title="Details"
          onClick={() => setDetail(p.slug)}
          data-testid={`details-${p.slug}`}
        >
          <Info className="w-4 h-4" />
        </button>
        <button
          type="button"
          className={`${actionBtn} hover:text-red-400`}
          title="Delete"
          disabled={!!working}
          onClick={() => remove(p)}
        >
          <Trash2 className="w-4 h-4" />
        </button>
      </div>
    );
  };

  const thumb = (p: Project, cls: string) => {
    const src = projectsApi.thumbnailSrc(p);
    const working = busy[p.slug] || (p.building ? "Building..." : "");
    return (
      <div className={`relative bg-muted overflow-hidden ${cls}`}>
        {src ? (
          <img src={src} alt={p.title} className="w-full h-full object-cover" loading="lazy" />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-xs text-muted-foreground">
            Not built yet
          </div>
        )}
        {working && (
          <div className="absolute inset-0 bg-black/60 flex items-center justify-center gap-2 text-sm text-white">
            <Loader2 className="w-4 h-4 animate-spin" /> {working}
          </div>
        )}
      </div>
    );
  };

  const badges = (p: Project) => (
    <div className="flex flex-wrap items-center gap-1.5 text-xs">
      <span className="px-2 py-0.5 rounded bg-primary/15 text-primary">{p.category}</span>
      {p.source === "demo" && <span className="px-2 py-0.5 rounded bg-muted text-muted-foreground">demo</span>}
      {p.last_build && !p.last_build.ok && (
        <span className="px-2 py-0.5 rounded bg-red-500/15 text-red-400">last build failed</span>
      )}
      {!p.has_blend && <span className="px-2 py-0.5 rounded bg-amber-500/15 text-amber-400">not built</span>}
    </div>
  );

  return (
    <div className="p-6 space-y-5" data-testid="projects-page">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Projects</h1>
          <p className="text-sm text-muted-foreground">
            Folder per project: build script, scene.blend and thumbnail. Depot:{" "}
            <span className="font-mono text-xs">{root || "..."}</span>
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => void load()}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-secondary text-secondary-foreground hover:bg-secondary/80"
          >
            <RefreshCw className="w-4 h-4" /> Refresh
          </button>
          <button
            type="button"
            onClick={() => void restoreDemos()}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-secondary text-secondary-foreground hover:bg-secondary/80"
            data-testid="restore-demos"
          >
            <RotateCcw className="w-4 h-4" /> Restore demos
          </button>
          <button
            type="button"
            onClick={() => setCreating(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-md bg-primary text-primary-foreground hover:bg-primary/90"
            data-testid="new-project"
          >
            <Plus className="w-4 h-4" /> New project
          </button>
        </div>
      </div>

      {notices.length > 0 && (
        <div className="space-y-2">
          {notices.map((n) => (
            <div
              key={n.id}
              className={`flex items-start justify-between gap-3 px-4 py-2 rounded-md text-sm border ${n.kind === "ok" ? "border-emerald-500/30 bg-emerald-500/10" : "border-red-500/30 bg-red-500/10"}`}
            >
              <span>{n.text}</span>
              <button
                type="button"
                onClick={() => setNotices((all) => all.filter((x) => x.id !== n.id))}
                aria-label="Dismiss"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          ))}
        </div>
      )}

      <PromptBuild onNotify={notify} onSaved={() => void load()} />
      <LiveTour onNotify={notify} onSaved={() => void load()} />

      <div className="flex flex-wrap items-center gap-3">
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search projects"
          className="px-3 py-1.5 rounded-md bg-background border border-border text-sm w-64"
          data-testid="projects-search"
        />
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="px-3 py-1.5 rounded-md bg-background border border-border text-sm"
          data-testid="projects-category"
        >
          <option value="all">All categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <select
          value={sort}
          onChange={(e) => setSort(e.target.value as Sort)}
          className="px-3 py-1.5 rounded-md bg-background border border-border text-sm"
          data-testid="projects-sort"
        >
          <option value="name">Name</option>
          <option value="updated">Last built</option>
          <option value="size">File size</option>
        </select>
        <span className="text-sm text-muted-foreground" data-testid="projects-count">
          {visible.length} of {projects?.length ?? 0}
        </span>
        <div className="ml-auto flex rounded-md border border-border overflow-hidden">
          <button
            type="button"
            onClick={() => setView("grid")}
            className={`p-2 ${view === "grid" ? "bg-accent" : ""}`}
            aria-label="Grid view"
          >
            <LayoutGrid className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setView("list")}
            className={`p-2 ${view === "list" ? "bg-accent" : ""}`}
            aria-label="List view"
          >
            <List className="w-4 h-4" />
          </button>
        </div>
      </div>

      {loadError && <p className="text-red-400 text-sm">Could not load projects: {loadError}</p>}
      {projects === null && !loadError && <Loader2 className="w-6 h-6 animate-spin text-muted-foreground" />}
      {projects !== null && visible.length === 0 && (
        <p className="text-muted-foreground text-sm">
          {projects.length
            ? "No project matches the search or filter."
            : "The depot is empty. Create a project or restore the demos."}
        </p>
      )}

      {view === "grid" ? (
        <div className="grid gap-5 grid-cols-1 md:grid-cols-2 2xl:grid-cols-3">
          {shown.map((p) => (
            <div
              key={p.slug}
              className="bg-card border border-border rounded-xl overflow-hidden flex flex-col"
              data-testid={`project-${p.slug}`}
            >
              <button type="button" onClick={() => setDetail(p.slug)} className="block text-left">
                {thumb(p, "aspect-video")}
              </button>
              <div className="p-4 flex-1 flex flex-col gap-2">
                <h3 className="font-semibold">{p.title}</h3>
                {badges(p)}
                <p className="text-sm text-muted-foreground line-clamp-3 flex-1">{p.description}</p>
                {actions(p)}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="divide-y divide-border border border-border rounded-xl bg-card">
          {shown.map((p) => (
            <div key={p.slug} className="flex items-center gap-4 p-3" data-testid={`project-${p.slug}`}>
              <button type="button" onClick={() => setDetail(p.slug)} className="shrink-0">
                {thumb(p, "w-40 aspect-video rounded-md")}
              </button>
              <div className="flex-1 min-w-0 space-y-1">
                <h3 className="font-semibold truncate">{p.title}</h3>
                {badges(p)}
                <p className="text-sm text-muted-foreground truncate">{p.description}</p>
              </div>
              {actions(p)}
            </div>
          ))}
        </div>
      )}

      {pages > 1 && (
        <div className="flex items-center justify-center gap-2 text-sm">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage(page - 1)}
            className="px-3 py-1 rounded-md bg-secondary disabled:opacity-40"
          >
            Prev
          </button>
          <span>
            Page {page} of {pages}
          </span>
          <button
            type="button"
            disabled={page >= pages}
            onClick={() => setPage(page + 1)}
            className="px-3 py-1 rounded-md bg-secondary disabled:opacity-40"
          >
            Next
          </button>
        </div>
      )}

      {detail && (
        <ProjectDetail
          slug={detail}
          version={detailVersion}
          onClose={() => setDetail(null)}
          onSaved={(p) => replace(p)}
        />
      )}
      {creating && (
        <NewProjectDialog
          onClose={() => setCreating(false)}
          onCreated={(p) => {
            setCreating(false);
            notify("ok", `Created "${p.title}".${p.has_build ? " Rebuild it to make scene.blend." : ""}`);
            void load();
          }}
        />
      )}
    </div>
  );
}
