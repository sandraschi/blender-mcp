import { Box, Download, Loader2, RefreshCw, Search, Sparkles } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, type TripoBalance, type TripoItem, type TripoKeyStatus, tripoApi } from "../api/projects";

const RUNNING = new Set(["queued", "running"]);

function expiresIn(iso: string | null): string | null {
  if (!iso) return null;
  const days = Math.round((Date.parse(iso) - Date.now()) / 86_400_000);
  return days <= 0 ? "files expire today" : `files kept ${days} more day${days === 1 ? "" : "s"}`;
}

/** Settings card: save or remove the Tripo API key (kept by the backend, never shown again). */
export function TripoKeySettings() {
  const [status, setStatus] = useState<TripoKeyStatus | null>(null);
  const [value, setValue] = useState("");
  const [note, setNote] = useState<{ text: string; ok: boolean } | null>(null);

  useEffect(() => {
    tripoApi
      .keyStatus()
      .then(setStatus)
      .catch((e) => setNote({ text: String(e instanceof Error ? e.message : e), ok: false }));
  }, []);

  const save = async (key: string) => {
    setNote(null);
    try {
      const s = await tripoApi.saveKey(key);
      setStatus(s);
      setValue("");
      if (!key) {
        setNote({ text: "Key removed.", ok: true });
        return;
      }
      try {
        const b = await tripoApi.balance();
        setNote({ text: `Saved and checked: ${b.balance.toLocaleString()} credits.`, ok: true });
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          setStatus(await tripoApi.saveKey("")); // a key Tripo rejects is not worth keeping
          setNote({ text: `${e.message} - not saved.`, ok: false });
          return;
        }
        throw e;
      }
    } catch (e) {
      setNote({ text: e instanceof Error ? e.message : String(e), ok: false });
    }
  };

  return (
    <div className="bg-card border border-border rounded-lg p-6 space-y-3">
      <div className="flex items-center gap-2">
        <Sparkles className="w-5 h-5 text-amber-400" />
        <h2 className="font-semibold">Tripo 3D (text-to-3D)</h2>
        <span className="text-sm text-muted-foreground ml-2">
          {status?.configured ? `key ${status.hint}${status.source === "env" ? " from TRIPO_API_KEY" : ""}` : "no key"}
        </span>
      </div>
      <p className="text-sm text-muted-foreground">
        Used by the Tripo panel on the Repository page and by blender_ai_generate. The backend keeps the key in
        ~/.blender-mcp/keys.json and never sends it back; TRIPO_API_KEY in the environment takes precedence. Create a
        key in the Tripo developer console.
      </p>
      <div className="flex gap-2">
        <input
          type="password"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="tsk_..."
          aria-label="Tripo API key"
          autoComplete="off"
          className="flex-1 bg-background border border-input rounded-md px-3 py-2 text-sm"
        />
        <button
          type="button"
          onClick={() => void save(value)}
          disabled={!value.trim()}
          className="px-3 py-2 text-sm bg-primary text-primary-foreground rounded-md disabled:opacity-50"
        >
          Save and check
        </button>
        {status?.source === "saved" && (
          <button type="button" onClick={() => void save("")} className="px-3 py-2 text-sm bg-secondary rounded-md">
            Remove
          </button>
        )}
      </div>
      {note && <p className={`text-sm ${note.ok ? "text-green-400" : "text-red-400"}`}>{note.text}</p>}
    </div>
  );
}

/** Your Tripo generations: search by prompt, generate, download into the depot, import into Blender. */
export function TripoPanel() {
  const [key, setKey] = useState<TripoKeyStatus | null>(null);
  const [balance, setBalance] = useState<TripoBalance | null>(null);
  const [items, setItems] = useState<TripoItem[]>([]);
  const [query, setQuery] = useState("");
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<{ text: string; ok: boolean } | null>(null);

  const load = useCallback(async (q: string) => {
    setBusy("list");
    try {
      const [lib, bal] = await Promise.all([tripoApi.library(q), tripoApi.balance()]);
      setItems(lib.items);
      setBalance(bal);
    } catch (e) {
      setMessage({ text: e instanceof Error ? e.message : String(e), ok: false });
    } finally {
      setBusy(null);
    }
  }, []);

  useEffect(() => {
    tripoApi
      .keyStatus()
      .then((k) => {
        setKey(k);
        if (k.configured) void load("");
      })
      .catch((e) => setMessage({ text: e instanceof Error ? e.message : String(e), ok: false }));
  }, [load]);

  // poll while something is generating
  useEffect(() => {
    if (!items.some((i) => RUNNING.has(i.status))) return;
    const t = setTimeout(() => void load(query), 5000);
    return () => clearTimeout(t);
  }, [items, load, query]);

  const act = async (id: string, what: "download" | "import") => {
    setBusy(`${what}:${id}`);
    setMessage(null);
    try {
      const r = what === "download" ? await tripoApi.download(id) : await tripoApi.importToBlender(id);
      setMessage({
        text: what === "download" ? `Saved to ${r.path}` : "Imported into the Blender window",
        ok: true,
      });
      await load(query);
    } catch (e) {
      setMessage({ text: e instanceof Error ? e.message : String(e), ok: false });
    } finally {
      setBusy(null);
    }
  };

  const generate = async () => {
    setBusy("generate");
    setMessage(null);
    try {
      await tripoApi.generate(prompt);
      setPrompt("");
      setMessage({ text: "Generating; it shows below and updates every few seconds.", ok: true });
      await load(query);
    } catch (e) {
      setMessage({ text: e instanceof Error ? e.message : String(e), ok: false });
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="bg-card border border-border rounded-lg p-5 space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h2 className="font-semibold flex items-center gap-2">
          <Sparkles className="w-5 h-5 text-amber-400" /> Tripo models
        </h2>
        {balance && (
          <span className="text-sm text-muted-foreground">
            {balance.balance.toLocaleString()} credits (${balance.balance_amount})
          </span>
        )}
      </div>
      <p className="text-sm text-muted-foreground">
        Your Tripo generations of the last 31 days and everything downloaded here, searchable by prompt. Tripo has no
        public model catalogue, and it deletes generated files after 7 days, so download what you want to keep.
      </p>

      {key && !key.configured ? (
        <p className="text-sm">
          No Tripo API key yet. Add it under{" "}
          <Link to="/settings" className="underline">
            Settings
          </Link>{" "}
          (create one in the Tripo console).
        </p>
      ) : (
        <>
          <div className="flex gap-2 flex-wrap">
            <div className="relative flex-1 min-w-[14rem]">
              <Search className="w-4 h-4 absolute left-2.5 top-2.5 text-muted-foreground" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && void load(query)}
                placeholder="Search your prompts"
                aria-label="Search your Tripo models"
                className="w-full bg-background border border-input rounded-md pl-8 pr-3 py-2 text-sm"
              />
            </div>
            <button
              type="button"
              onClick={() => void load(query)}
              disabled={busy !== null}
              className="flex items-center gap-2 px-3 py-2 text-sm bg-secondary rounded-md hover:bg-secondary/80"
            >
              {busy === "list" ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
              Search
            </button>
          </div>
          <div className="flex gap-2 flex-wrap">
            <input
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Generate: a small grey donkey, low poly"
              aria-label="Prompt for a new Tripo model"
              maxLength={1024}
              className="flex-1 min-w-[14rem] bg-background border border-input rounded-md px-3 py-2 text-sm"
            />
            <button
              type="button"
              onClick={() => void generate()}
              disabled={busy !== null || !prompt.trim()}
              title="Starts a Tripo text-to-model task; it uses credits"
              className="flex items-center gap-2 px-3 py-2 text-sm bg-primary text-primary-foreground rounded-md disabled:opacity-50"
            >
              {busy === "generate" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
              Generate (uses credits)
            </button>
          </div>
        </>
      )}

      {message && (
        <div
          className={`px-3 py-2 rounded-md text-sm ${message.ok ? "bg-green-500/10 text-green-400" : "bg-red-500/10 text-red-400"}`}
        >
          {message.text}
        </div>
      )}

      {items.length > 0 && (
        <ul className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {items.map((it) => {
            const thumb = it.downloaded ? tripoApi.localThumbUrl(it.task_id) : it.thumbnail_url;
            const running = RUNNING.has(it.status);
            const canFetch = it.status === "success" && (it.downloaded || it.model_url_live);
            return (
              <li key={it.task_id} className="border border-border rounded-md overflow-hidden flex flex-col">
                <div className="aspect-square bg-muted flex items-center justify-center">
                  {thumb ? (
                    <img src={thumb} alt={it.prompt ?? it.task_id} className="w-full h-full object-contain" />
                  ) : running ? (
                    <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
                  ) : (
                    <Box className="w-8 h-8 text-muted-foreground" />
                  )}
                </div>
                <div className="p-3 space-y-1 text-sm flex-1">
                  <div className="font-medium line-clamp-2">{it.prompt ?? "(prompt not known here)"}</div>
                  <div className="text-xs text-muted-foreground">
                    {running
                      ? `${it.status} ${it.progress ?? 0}%`
                      : it.downloaded
                        ? "in the depot"
                        : it.files_expired
                          ? "files expired at Tripo"
                          : (expiresIn(it.files_expire_at) ?? it.status)}
                    {it.created_at ? ` - ${it.created_at.slice(0, 10)}` : ""}
                  </div>
                  {it.error && <div className="text-xs text-red-400">{it.error}</div>}
                </div>
                <div className="p-3 pt-0 flex gap-2">
                  {!it.downloaded && (
                    <button
                      type="button"
                      onClick={() => void act(it.task_id, "download")}
                      disabled={busy !== null || !canFetch}
                      className="flex items-center gap-1 px-2 py-1 text-xs bg-secondary rounded disabled:opacity-50"
                    >
                      {busy === `download:${it.task_id}` ? (
                        <Loader2 className="w-3 h-3 animate-spin" />
                      ) : (
                        <Download className="w-3 h-3" />
                      )}
                      Download
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => void act(it.task_id, "import")}
                    disabled={busy !== null || !canFetch}
                    title="Download if needed, then import the GLB into the open Blender window"
                    className="flex items-center gap-1 px-2 py-1 text-xs bg-primary text-primary-foreground rounded disabled:opacity-50"
                  >
                    {busy === `import:${it.task_id}` ? (
                      <Loader2 className="w-3 h-3 animate-spin" />
                    ) : (
                      <Box className="w-3 h-3" />
                    )}
                    Import into Blender
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {key?.configured && items.length === 0 && busy === null && (
        <p className="text-sm text-muted-foreground">Nothing yet{query ? " for that search" : ""}.</p>
      )}
    </section>
  );
}
