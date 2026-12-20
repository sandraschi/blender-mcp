import { Box, Download, ExternalLink, Globe, Loader2, Search } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { type AssetItem, type AssetSource, assetsApi, sketchfabToken } from "../api/assets";

const SOURCES: { id: AssetSource; label: string; note: string }[] = [
  { id: "polyhaven", label: "Poly Haven", note: "About 500 free CC0 models, no account needed." },
  {
    id: "sketchfab",
    label: "Sketchfab",
    note: "Downloadable models under Creative Commons licences. Search is open; downloading needs your Sketchfab API token. Credit the author as the licence says.",
  },
];

/** Search ready-made models, download them into the depot, import them into the open Blender window. */
export function ModelSearch() {
  const [source, setSource] = useState<AssetSource>("polyhaven");
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<AssetItem[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [total, setTotal] = useState<number | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<{ text: string; ok: boolean } | null>(null);

  const run = useCallback(async (src: AssetSource, q: string, cursor: string | null = null) => {
    if (src === "sketchfab" && !q.trim()) {
      setItems([]);
      setNext(null);
      setTotal(null);
      return;
    }
    setBusy("search");
    setMessage(null);
    try {
      const page = await assetsApi.search(src, q, cursor);
      setItems((prev) => (cursor ? [...prev, ...page.items] : page.items));
      setNext(page.next);
      setTotal(page.total);
    } catch (e) {
      setMessage({ text: e instanceof Error ? e.message : String(e), ok: false });
    } finally {
      setBusy(null);
    }
  }, []);

  useEffect(() => {
    void run(source, query);
    // run on source change only; typing searches on Enter or the button
  }, [source, run]);

  const fetchItem = async (item: AssetItem, andImport: boolean) => {
    setBusy(`${andImport ? "import" : "download"}:${item.id}`);
    setMessage(null);
    try {
      const r = await assetsApi.download(item, andImport);
      setItems((prev) => prev.map((i) => (i.id === item.id ? { ...i, downloaded: true } : i)));
      setMessage({
        text: andImport ? `Imported ${item.name} into the Blender window` : `Saved to ${r.path}`,
        ok: true,
      });
    } catch (e) {
      setMessage({ text: e instanceof Error ? e.message : String(e), ok: false });
    } finally {
      setBusy(null);
    }
  };

  const note = SOURCES.find((s) => s.id === source)?.note;
  const needsToken = source === "sketchfab" && !sketchfabToken.get();

  return (
    <section className="bg-card border border-border rounded-lg p-5 space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h2 className="font-semibold flex items-center gap-2">
          <Globe className="w-5 h-5 text-sky-400" /> Find models
        </h2>
        <div className="flex gap-1" role="tablist" aria-label="Model source">
          {SOURCES.map((s) => (
            <button
              key={s.id}
              type="button"
              role="tab"
              aria-selected={source === s.id}
              onClick={() => setSource(s.id)}
              className={`px-3 py-1.5 text-sm rounded-md ${source === s.id ? "bg-primary text-primary-foreground" : "bg-secondary hover:bg-secondary/80"}`}
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>
      <p className="text-sm text-muted-foreground">
        {note}
        {needsToken && (
          <>
            {" "}
            <Link to="/settings" className="underline">
              Add the token in Settings
            </Link>
            .
          </>
        )}
      </p>

      <div className="flex gap-2">
        <div className="relative flex-1">
          <Search className="w-4 h-4 absolute left-2.5 top-2.5 text-muted-foreground" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && void run(source, query)}
            placeholder={
              source === "polyhaven" ? "chair, barrel, lantern... (empty shows all)" : "donkey, sofa, temple..."
            }
            aria-label="Search models"
            className="w-full bg-background border border-input rounded-md pl-8 pr-3 py-2 text-sm"
          />
        </div>
        <button
          type="button"
          onClick={() => void run(source, query)}
          disabled={busy !== null}
          className="flex items-center gap-2 px-3 py-2 text-sm bg-secondary rounded-md hover:bg-secondary/80"
        >
          {busy === "search" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
          Search
        </button>
      </div>

      {message && (
        <div
          className={`px-3 py-2 rounded-md text-sm ${message.ok ? "bg-green-500/10 text-green-400" : "bg-red-500/10 text-red-400"}`}
        >
          {message.text}
        </div>
      )}

      {total !== null && (
        <p className="text-xs text-muted-foreground">
          {total} model{total === 1 ? "" : "s"}
          {total > items.length ? `, showing the best ${items.length}` : ""}
        </p>
      )}

      {items.length > 0 && (
        <ul className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
          {items.map((it) => (
            <li key={`${it.source}:${it.id}`} className="border border-border rounded-md overflow-hidden flex flex-col">
              <div className="aspect-video bg-muted flex items-center justify-center">
                {it.thumbnail_url ? (
                  <img src={it.thumbnail_url} alt={it.name} loading="lazy" className="w-full h-full object-cover" />
                ) : (
                  <Box className="w-8 h-8 text-muted-foreground" />
                )}
              </div>
              <div className="p-2.5 space-y-0.5 text-sm flex-1">
                <div className="font-medium line-clamp-1" title={it.name}>
                  {it.name}
                </div>
                <div className="text-xs text-muted-foreground line-clamp-1">
                  by{" "}
                  {it.author_url ? (
                    <a href={it.author_url} target="_blank" rel="noreferrer" className="underline">
                      {it.author}
                    </a>
                  ) : (
                    (it.author ?? "unknown")
                  )}
                </div>
                <div className="text-xs text-muted-foreground">
                  {it.license ?? "licence not stated"}
                  {it.faces ? ` - ${it.faces.toLocaleString()} faces` : ""}
                  {it.downloaded ? " - in the depot" : ""}
                </div>
              </div>
              <div className="p-2.5 pt-0 flex gap-1.5 flex-wrap">
                {!it.downloaded && (
                  <button
                    type="button"
                    onClick={() => void fetchItem(it, false)}
                    disabled={busy !== null}
                    className="flex items-center gap-1 px-2 py-1 text-xs bg-secondary rounded disabled:opacity-50"
                  >
                    {busy === `download:${it.id}` ? (
                      <Loader2 className="w-3 h-3 animate-spin" />
                    ) : (
                      <Download className="w-3 h-3" />
                    )}
                    Download
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => void fetchItem(it, true)}
                  disabled={busy !== null}
                  title="Download if needed, then import into the open Blender window"
                  className="flex items-center gap-1 px-2 py-1 text-xs bg-primary text-primary-foreground rounded disabled:opacity-50"
                >
                  {busy === `import:${it.id}` ? (
                    <Loader2 className="w-3 h-3 animate-spin" />
                  ) : (
                    <Box className="w-3 h-3" />
                  )}
                  Import
                </button>
                {it.page_url && (
                  <a
                    href={it.page_url}
                    target="_blank"
                    rel="noreferrer"
                    title="Open the model page"
                    className="flex items-center px-1.5 py-1 text-xs text-muted-foreground hover:text-foreground"
                  >
                    <ExternalLink className="w-3 h-3" />
                  </a>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      {next && (
        <button
          type="button"
          onClick={() => void run(source, query, next)}
          disabled={busy !== null}
          className="px-3 py-1.5 text-sm bg-secondary rounded-md"
        >
          More results
        </button>
      )}
      {source === "sketchfab" && items.length > 0 && (
        <p className="text-xs text-muted-foreground">
          Models provided by{" "}
          <a href="https://sketchfab.com" target="_blank" rel="noreferrer" className="underline">
            Sketchfab
          </a>
          . Each download keeps its licence and author in LICENSE.txt next to the files.
        </p>
      )}
    </section>
  );
}

/** Settings card: the Sketchfab API token, kept in this browser only (Sketchfab is called from the browser). */
export function SketchfabTokenSettings() {
  const [value, setValue] = useState("");
  const [saved, setSaved] = useState(Boolean(sketchfabToken.get()));

  return (
    <div className="bg-card border border-border rounded-lg p-6 space-y-3">
      <div className="flex items-center gap-2">
        <Globe className="w-5 h-5 text-sky-400" />
        <h2 className="font-semibold">Sketchfab (model downloads)</h2>
        <span className="text-sm text-muted-foreground ml-2">
          {saved ? `token ...${sketchfabToken.get().slice(-4)}` : "no token"}
        </span>
      </div>
      <p className="text-sm text-muted-foreground">
        Needed only to download from Sketchfab (search works without it). Find your API token on sketchfab.com under
        Settings, Password &amp; API. It stays in this browser: Sketchfab's API is called from here, not from the
        server.
      </p>
      <div className="flex gap-2">
        <input
          type="password"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Sketchfab API token"
          aria-label="Sketchfab API token"
          autoComplete="off"
          className="flex-1 bg-background border border-input rounded-md px-3 py-2 text-sm"
        />
        <button
          type="button"
          onClick={() => {
            sketchfabToken.set(value);
            setSaved(Boolean(value.trim()));
            setValue("");
          }}
          disabled={!value.trim()}
          className="px-3 py-2 text-sm bg-primary text-primary-foreground rounded-md disabled:opacity-50"
        >
          Save
        </button>
        {saved && (
          <button
            type="button"
            onClick={() => {
              sketchfabToken.set("");
              setSaved(false);
            }}
            className="px-3 py-2 text-sm bg-secondary rounded-md"
          >
            Remove
          </button>
        )}
      </div>
    </div>
  );
}
