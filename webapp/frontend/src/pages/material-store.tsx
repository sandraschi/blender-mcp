import { Check, Filter, Grid, List, Loader2, Paintbrush, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  type ApplyResult,
  loadPreviewSheet,
  materialsApi,
  PREVIEW_SHEET_URL,
  type PreviewSheet,
  type StoreMaterial,
} from "../api/materials";
import { sessionApi } from "../api/projects";

type Note = { ok: boolean; text: string };

/** One material's frame from the preview sprite sheet; a plain tile if it has none. */
function Preview({
  id,
  sheet,
  label,
  className,
}: {
  id: string;
  sheet: PreviewSheet | null;
  label: string;
  className: string;
}) {
  const i = sheet ? sheet.ids.indexOf(id) : -1;
  if (!sheet || i < 0) return <div className={`${className} bg-muted`} role="img" aria-label={label} />;
  const rows = Math.ceil(sheet.ids.length / sheet.cols);
  const col = i % sheet.cols;
  const row = Math.floor(i / sheet.cols);
  return (
    <div
      role="img"
      aria-label={label}
      className={className}
      style={{
        backgroundImage: `url(${PREVIEW_SHEET_URL})`,
        backgroundSize: `${sheet.cols * 100}% ${rows * 100}%`,
        backgroundPosition: `${sheet.cols > 1 ? (col / (sheet.cols - 1)) * 100 : 0}% ${rows > 1 ? (row / (rows - 1)) * 100 : 0}%`,
      }}
    />
  );
}

function describe(r: ApplyResult): string {
  const made = r.created ? `Created ${r.material}` : `${r.material} was already in the file`;
  if (r.assigned.length === 0) return `${made}. Nothing is selected in Blender: select objects and apply again.`;
  const who = r.assigned.length <= 3 ? r.assigned.join(", ") : `${r.assigned.length} objects`;
  return `${made}, applied to ${who}.`;
}

export default function MaterialStore() {
  const [view, setView] = useState<"grid" | "list">("grid");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("All");
  const [materials, setMaterials] = useState<StoreMaterial[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [bridge, setBridge] = useState<boolean | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  const [sheet, setSheet] = useState<PreviewSheet | null>(null);

  useEffect(() => {
    loadPreviewSheet().then(setSheet);
    materialsApi
      .list()
      .then((d) => setMaterials(d.materials))
      .catch((e) => setLoadError(e instanceof Error ? e.message : String(e)));
  }, []);

  useEffect(() => {
    let alive = true;
    const poll = () =>
      sessionApi
        .status()
        .then((s) => alive && setBridge(s.bridge))
        .catch(() => alive && setBridge(false));
    poll();
    const t = setInterval(poll, 5000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  const categories = useMemo(() => ["All", ...Array.from(new Set(materials.map((m) => m.category)))], [materials]);

  const shown = materials.filter((m) => {
    const q = search.toLowerCase();
    const hit = m.name.toLowerCase().includes(q) || m.category.toLowerCase().includes(q);
    return hit && (category === "All" || m.category === category);
  });

  const apply = async (m: StoreMaterial) => {
    setBusy(m.id);
    setNote(null);
    try {
      setNote({ ok: true, text: describe(await materialsApi.apply(m.id)) });
    } catch (e) {
      setNote({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(null);
    }
  };

  const applyButton = (m: StoreMaterial, compact: boolean) => (
    <button
      type="button"
      onClick={() => apply(m)}
      disabled={!bridge || busy !== null}
      title={bridge ? `Apply ${m.name} to the objects selected in Blender` : "Start Blender first (top bar)"}
      className={`bg-primary text-primary-foreground rounded-md text-sm font-medium flex items-center gap-2 disabled:opacity-40 disabled:cursor-not-allowed ${
        compact ? "px-3 py-1.5" : "px-4 py-2"
      }`}
    >
      {busy === m.id ? <Loader2 className="w-4 h-4 animate-spin" /> : <Paintbrush className="w-4 h-4" />} Apply
    </button>
  );

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between mb-6 gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight mb-1">Material Store</h1>
          <p className="text-muted-foreground">
            {materials.length || ""} procedural materials. Apply puts one on the objects selected in Blender.
          </p>
        </div>

        <div className="flex items-center space-x-4">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
            <input
              type="text"
              placeholder="Search materials..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 pr-4 py-2 bg-background border border-input rounded-md w-64 focus:outline-none focus:ring-2 focus:ring-ring"
            />
          </div>

          <div className="flex items-center border border-border rounded-md bg-card">
            <button
              type="button"
              aria-label="Grid view"
              onClick={() => setView("grid")}
              className={`p-2 ${view === "grid" ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:text-foreground"}`}
            >
              <Grid className="w-4 h-4" />
            </button>
            <button
              type="button"
              aria-label="List view"
              onClick={() => setView("list")}
              className={`p-2 ${view === "list" ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:text-foreground"}`}
            >
              <List className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {bridge === false && (
        <div className="mb-4 rounded-md border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-sm">
          No Blender window is connected. Start Blender from the top bar to apply materials; browsing works without it.
        </div>
      )}
      {note && (
        <div
          role="status"
          className={`mb-4 rounded-md border px-4 py-2 text-sm flex items-center gap-2 ${
            note.ok ? "border-emerald-500/40 bg-emerald-500/10" : "border-red-500/40 bg-red-500/10"
          }`}
        >
          {note.ok && <Check className="w-4 h-4 shrink-0" />}
          {note.text}
        </div>
      )}
      {loadError && (
        <div className="mb-4 rounded-md border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm">
          Could not load the catalogue: {loadError}
        </div>
      )}

      <div className="flex gap-6">
        <div className="w-48 hidden lg:block space-y-6">
          <div>
            <h3 className="font-semibold mb-3 flex items-center gap-2">
              <Filter className="w-4 h-4" /> Categories
            </h3>
            <div className="space-y-1">
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setCategory(cat)}
                  className={`w-full text-left px-2 py-1.5 text-sm rounded transition-colors ${
                    category === cat
                      ? "bg-accent text-accent-foreground font-medium"
                      : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
                  }`}
                >
                  {cat}
                  <span className="float-right text-xs opacity-60">
                    {cat === "All" ? materials.length : materials.filter((m) => m.category === cat).length}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="flex-1">
          {view === "grid" ? (
            <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-4">
              {shown.map((m) => (
                <div
                  key={m.id}
                  className="group border border-border rounded-lg bg-card overflow-hidden hover:ring-2 hover:ring-primary transition-all"
                >
                  <div className="aspect-square bg-muted relative">
                    <Preview id={m.id} sheet={sheet} label={`${m.name} preview`} className="w-full h-full" />
                    <div className="absolute inset-0 flex items-end justify-center pb-4 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity">
                      {applyButton(m, false)}
                    </div>
                  </div>
                  <div className="p-3">
                    <h3 className="font-medium truncate">{m.name}</h3>
                    <p className="text-xs text-muted-foreground">{m.category}</p>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="space-y-2">
              {shown.map((m) => (
                <div
                  key={m.id}
                  className="flex items-center p-3 border border-border rounded-lg bg-card hover:bg-accent/50 transition-colors"
                >
                  <Preview id={m.id} sheet={sheet} label={`${m.name} preview`} className="w-12 h-12 rounded-md mr-4" />
                  <div className="flex-1">
                    <h3 className="font-medium">{m.name}</h3>
                    <p className="text-xs text-muted-foreground">{m.category}</p>
                  </div>
                  {applyButton(m, true)}
                </div>
              ))}
            </div>
          )}
          {materials.length > 0 && shown.length === 0 && (
            <p className="text-sm text-muted-foreground">No material matches "{search}".</p>
          )}
        </div>
      </div>
    </div>
  );
}
