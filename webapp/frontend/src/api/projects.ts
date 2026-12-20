/**
 * Project depot + Blender session REST client.
 * Backend: src/blender_mcp/projects/routes.py
 */

import { PROD_API_BASE } from "../lib/api";

/** Dev: Vite proxies /api to the backend. Prod (Tauri): direct URL. */
const BASE = import.meta.env.DEV ? "" : PROD_API_BASE;

export interface BuildRecord {
  ok: boolean;
  kind: "build" | "thumbnail";
  at: string;
  seconds: number;
  blender_version: string | null;
  error: string | null;
  log_tail: string;
}

export interface Project {
  slug: string;
  title: string;
  description: string;
  category: string;
  tags: string[];
  source: "demo" | "user";
  min_blender: string | null;
  created: string | null;
  updated: string | null;
  has_build: boolean;
  has_blend: boolean;
  blend_path: string;
  blend_bytes: number;
  thumbnail_url: string | null;
  exports: string[];
  last_build: BuildRecord | null;
  folder: string;
  building: boolean;
  build_source?: string | null;
}

export interface SessionStatus {
  running: boolean;
  bridge: boolean;
  bridge_port: number;
  started_here: boolean;
  starting: boolean;
  pid: number | null;
  blender_processes: number;
  log: string | null;
  executable: string;
  installed: boolean;
  file: string | null;
  dirty: boolean | null;
  version: string | null;
  objects: number | null;
  scene: string | null;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch (e) {
    throw new ApiError(`Backend not reachable (${e instanceof Error ? e.message : "network error"})`, 0);
  }
  let body: { success?: boolean; data?: T; error?: string } = {};
  try {
    body = await res.json();
  } catch {
    // non-JSON answer
  }
  if (!res.ok || body.success === false) {
    throw new ApiError(body.error ?? `HTTP ${res.status}`, res.status);
  }
  return body.data as T;
}

const json = (data: unknown) => JSON.stringify(data ?? {});

export const projectsApi = {
  list: () => request<{ root: string; projects: Project[] }>("/api/v1/projects"),
  get: (slug: string) => request<Project>(`/api/v1/projects/${slug}`),
  create: (data: { title: string; description?: string; category?: string; from_session?: boolean }) =>
    request<Project>("/api/v1/projects", { method: "POST", body: json(data) }),
  update: (slug: string, data: Partial<Pick<Project, "title" | "description" | "category" | "tags">>) =>
    request<Project>(`/api/v1/projects/${slug}`, { method: "PATCH", body: json(data) }),
  remove: (slug: string) => request<{ trashed_to: string }>(`/api/v1/projects/${slug}`, { method: "DELETE" }),
  rebuild: (slug: string) =>
    request<{ ok: boolean; build: BuildRecord; project: Project }>(`/api/v1/projects/${slug}/rebuild`, {
      method: "POST",
    }),
  thumbnail: (slug: string) =>
    request<{ ok: boolean; build: BuildRecord; project: Project }>(`/api/v1/projects/${slug}/thumbnail`, {
      method: "POST",
    }),
  open: (slug: string, force = false) =>
    request<{ session: SessionStatus & { action: string }; built: boolean }>(`/api/v1/projects/${slug}/open`, {
      method: "POST",
      body: json({ force }),
    }),
  duplicate: (slug: string, title?: string) =>
    request<Project>(`/api/v1/projects/${slug}/duplicate`, { method: "POST", body: json({ title }) }),
  restoreDemos: () => request<{ restored: string[] }>("/api/v1/projects/restore-demos", { method: "POST" }),
  thumbnailSrc: (p: Project) => (p.thumbnail_url ? `${BASE}${p.thumbnail_url}` : null),
};

export interface TourStep {
  title: string;
  say: string;
  tool: string;
  args: Record<string, unknown>;
}

export interface TourResult {
  index: number;
  title: string;
  ok: boolean;
  error: string | null;
  ms: number;
  result: unknown;
}

export interface TourState {
  steps: TourStep[];
  prepared: boolean;
  next: number;
  running: boolean;
  done: boolean;
  results: TourResult[];
}

/** Hands-on tour: real MCP tool calls in the open Blender window (projects/tour.py). */
export const tourApi = {
  get: () => request<TourState>("/api/v1/tour"),
  prepare: (force = false) => request<TourState>("/api/v1/tour/prepare", { method: "POST", body: json({ force }) }),
  step: () => request<TourState>("/api/v1/tour/step", { method: "POST" }),
  run: () => request<TourState>("/api/v1/tour/run", { method: "POST" }),
  back: () => request<TourState>("/api/v1/tour/back", { method: "POST" }),
  pause: () => request<TourState>("/api/v1/tour/pause", { method: "POST" }),
};

/** The model the prompt builder uses; base_url without /v1 is fine. */
export interface BuildLLM {
  base_url: string;
  model: string;
  vision?: boolean;
  api_key?: string;
}

export interface BuildModel {
  id: string;
  loaded: boolean;
  vision: boolean;
}

export interface BuildModels {
  default: (BuildLLM & { source: string; vision: boolean }) | null;
  lmstudio: BuildModel[];
  ollama: BuildModel[];
  errors: string[];
}

export interface BuildState extends TourState {
  prompt: string;
  title: string;
  model: (BuildLLM & { source: string }) | null;
  notes: string[];
  planning: boolean;
  reviewing: boolean;
}

/** Prompt builder: a model plans real tool calls, stepped through in Blender (projects/prompt.py). */
export const buildApi = {
  get: () => request<BuildState>("/api/v1/build"),
  models: () => request<BuildModels>("/api/v1/build/models"),
  plan: (body: { prompt: string; keep_scene?: boolean; force?: boolean; llm?: BuildLLM | null }) =>
    request<BuildState>("/api/v1/build/plan", { method: "POST", body: json(body) }),
  step: () => request<BuildState>("/api/v1/build/step", { method: "POST" }),
  run: () => request<BuildState>("/api/v1/build/run", { method: "POST" }),
  back: () => request<BuildState>("/api/v1/build/back", { method: "POST" }),
  skip: () => request<BuildState>("/api/v1/build/skip", { method: "POST" }),
  pause: () => request<BuildState>("/api/v1/build/pause", { method: "POST" }),
  review: (llm?: BuildLLM | null) =>
    request<BuildState>("/api/v1/build/review", { method: "POST", body: json({ llm: llm ?? null }) }),
};

export const sessionApi = {
  status: () => request<SessionStatus>("/api/v1/blender/session"),
  start: () => request<SessionStatus & { action: string }>("/api/v1/blender/session/start", { method: "POST" }),
  stop: () => request<SessionStatus>("/api/v1/blender/session/stop", { method: "POST" }),
};

// -- Tripo (src/blender_mcp/utils/tripo.py) --

export interface TripoKeyStatus {
  configured: boolean;
  source: "env" | "saved" | null;
  hint: string | null;
}

export interface TripoBalance {
  balance: number;
  frozen: number;
  currency: string;
  balance_amount: string;
}

export interface TripoItem {
  task_id: string;
  type: string;
  status: string;
  progress: number | null;
  prompt: string | null;
  created_at: string | null;
  thumbnail_url: string | null;
  model_url_live: boolean;
  files_expire_at: string | null;
  files_expired: boolean;
  downloaded: boolean;
  credits: number | null;
  error: string | null;
}

const T = "/api/v1/tripo";

export const tripoApi = {
  keyStatus: () => request<TripoKeyStatus>(`${T}/key`),
  saveKey: (key: string) => request<TripoKeyStatus>(`${T}/key`, { method: "PUT", body: JSON.stringify({ key }) }),
  balance: () => request<TripoBalance>(`${T}/balance`),
  library: (q: string, days = 31) =>
    request<{ items: TripoItem[]; days: number }>(`${T}/library?q=${encodeURIComponent(q)}&days=${days}`),
  generate: (prompt: string) =>
    request<{ task_id: string }>(`${T}/generate`, { method: "POST", body: JSON.stringify({ prompt }) }),
  download: (id: string) => request<{ path: string }>(`${T}/tasks/${id}/download`, { method: "POST" }),
  importToBlender: (id: string) => request<{ path: string }>(`${T}/tasks/${id}/import`, { method: "POST" }),
  localThumbUrl: (id: string) => `${BASE}${T}/tasks/${id}/thumbnail`,
};
