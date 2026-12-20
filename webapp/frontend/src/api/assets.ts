/**
 * Ready-made models: Poly Haven (through the backend) and Sketchfab (from the browser).
 * Backend: src/blender_mcp/utils/asset_sources.py
 *
 * Sketchfab's API challenges server clients (AWS WAF) but allows browsers, so
 * search and the download-link request go straight from here to Sketchfab with
 * the token kept in this browser; the backend fetches the archive it is handed.
 */

import { ApiError, request } from "./projects";

export type AssetSource = "polyhaven" | "sketchfab";

export interface AssetItem {
  source: AssetSource;
  id: string;
  name: string;
  thumbnail_url: string | null;
  author: string | null;
  author_url?: string | null;
  license: string | null;
  faces: number | null;
  page_url: string | null;
  downloaded: boolean;
}

export interface AssetPage {
  items: AssetItem[];
  total: number | null;
  next: string | null;
}

const A = "/api/v1/assets";
const SF = "https://api.sketchfab.com/v3";
const TOKEN_KEY = "blender-mcp.sketchfab.token";

export const sketchfabToken = {
  get: () => localStorage.getItem(TOKEN_KEY) ?? "",
  set: (t: string) => (t ? localStorage.setItem(TOKEN_KEY, t.trim()) : localStorage.removeItem(TOKEN_KEY)),
};

interface SfModel {
  uid: string;
  name?: string;
  isAgeRestricted?: boolean;
  faceCount?: number;
  viewerUrl?: string;
  license?: { label?: string };
  user?: { username?: string; displayName?: string; profileUrl?: string };
  thumbnails?: { images?: { url: string; width: number }[] };
}

function sfThumb(m: SfModel): string | null {
  const imgs = [...(m.thumbnails?.images ?? [])].sort((x, y) => x.width - y.width);
  return (imgs.find((i) => i.width >= 256) ?? imgs.at(-1))?.url ?? null;
}

async function sfFetch(url: string, token?: string): Promise<Response> {
  try {
    return await fetch(url, token ? { headers: { Authorization: `Bearer ${token}` } } : undefined);
  } catch (e) {
    throw new ApiError(`Sketchfab not reachable (${e instanceof Error ? e.message : "network error"})`, 0);
  }
}

/** Sketchfab search, downloadable models only; `downloaded` marks what is already in the depot. */
async function searchSketchfab(q: string, cursor: string | null, have: Set<string>): Promise<AssetPage> {
  const p = new URLSearchParams({ type: "models", q, downloadable: "true", count: "24" });
  if (cursor) p.set("cursor", cursor);
  const res = await sfFetch(`${SF}/search?${p}`);
  if (res.status !== 200) throw new ApiError(`Sketchfab search: HTTP ${res.status}`, res.status);
  const body = (await res.json()) as { results: SfModel[]; cursors?: { next?: string | null } };
  return {
    items: body.results
      .filter((m) => !m.isAgeRestricted)
      .map((m) => ({
        source: "sketchfab" as const,
        id: m.uid,
        name: m.name ?? m.uid,
        thumbnail_url: sfThumb(m),
        author: m.user?.displayName ?? m.user?.username ?? null,
        author_url: m.user?.profileUrl ?? null,
        license: m.license?.label ?? null,
        faces: m.faceCount ?? null,
        page_url: m.viewerUrl ?? null,
        downloaded: have.has(m.uid),
      })),
    total: null,
    next: body.cursors?.next ?? null,
  };
}

/** Ask Sketchfab for the temporary download links (needs the user's token). */
async function sketchfabLinks(uid: string): Promise<{ glb_url?: string; gltf_url?: string }> {
  const token = sketchfabToken.get();
  if (!token) throw new ApiError("Downloading from Sketchfab needs your API token. Add it in Settings.", 400);
  // documented auth is an OAuth Bearer token; the personal API token is tried both ways
  let res = await sfFetch(`${SF}/models/${uid}/download`, token);
  if (res.status === 401 || res.status === 403) {
    res = await fetch(`${SF}/models/${uid}/download`, { headers: { Authorization: `Token ${token}` } });
  }
  if (res.status === 401 || res.status === 403) {
    throw new ApiError("Sketchfab did not accept the token (check it in your Sketchfab settings).", 401);
  }
  if (!res.ok) throw new ApiError(`Sketchfab download: HTTP ${res.status}`, res.status);
  const links = (await res.json()) as { glb?: { url?: string }; gltf?: { url?: string } };
  return { glb_url: links.glb?.url, gltf_url: links.gltf?.url };
}

/** Sketchfab ids already in the depot (from a previous download). */
export const downloadedIds = () => request<string[]>(`${A}/sketchfab/downloaded`);

export const assetsApi = {
  search: async (source: AssetSource, q: string, cursor: string | null = null): Promise<AssetPage> => {
    if (source === "polyhaven") return request<AssetPage>(`${A}/search?source=polyhaven&q=${encodeURIComponent(q)}`);
    const have = new Set(await downloadedIds().catch(() => [] as string[]));
    return searchSketchfab(q, cursor, have);
  },
  /** Into the depot; for Sketchfab the browser fetches the links first. */
  download: async (item: AssetItem, andImport = false): Promise<{ path: string }> => {
    const body =
      item.source === "sketchfab" && !item.downloaded
        ? {
            ...(await sketchfabLinks(item.id)),
            name: item.name,
            author: item.author,
            license: item.license,
            page_url: item.page_url,
          }
        : {};
    return request<{ path: string }>(`${A}/${item.source}/${item.id}/${andImport ? "import" : "download"}`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
};
