/**
 * Material Store: the procedural materials the backend can build.
 * Backend: src/blender_mcp/materials_catalog.py. Previews are one sprite sheet
 * (public/material-previews.webp + .json), rendered by scripts/render_material_previews.py.
 */

import { request } from "./projects";

export interface StoreMaterial {
  id: string;
  name: string;
  category: string;
  kind: string;
}

export interface ApplyResult {
  id: string;
  material: string;
  created: boolean;
  assigned: string[];
}

export interface PreviewSheet {
  tile: number;
  cols: number;
  ids: string[];
}

export const PREVIEW_SHEET_URL = "/material-previews.webp";

export async function loadPreviewSheet(): Promise<PreviewSheet | null> {
  try {
    const res = await fetch("/material-previews.json");
    return res.ok ? ((await res.json()) as PreviewSheet) : null;
  } catch {
    return null;
  }
}

export const materialsApi = {
  list: () => request<{ materials: StoreMaterial[] }>("/api/v1/materials"),
  apply: (id: string) => request<ApplyResult>(`/api/v1/materials/${encodeURIComponent(id)}/apply`, { method: "POST" }),
};
