export type Settings = {
  clip_seconds: number;
  mode: "exact" | "balanced";
  format: "original" | "9:16" | "1:1";
  fit: "crop" | "blur";
  resolution: number | null;
  watermark_text: string;
  watermark_image: boolean;
  watermark_position: "top-left" | "top-right" | "bottom-left" | "bottom-right";
  watermark_opacity: number;
  name_pattern: string;
};

export type Clip = {
  id: number;
  folder_id: number;
  position: number;
  name: string;
  description: string;
  origin_index: number;
  start_ms: number;
  end_ms: number;
  duration_ms: number;
  frames: number;
  size_bytes: number;
  width: number;
  height: number;
  publish_status: string;
  video_url: string;
  thumb_url: string | null;
};

export type FolderSummary = {
  id: number;
  number: number;
  name: string;
  description: string;
  status: "draft" | "uploaded" | "queued" | "processing" | "ready" | "qc_failed" | "error";
  progress: number;
  error: string | null;
  source_type: string;
  source_url: string | null;
  source_filename: string | null;
  clip_count: number;
  total_duration_ms: number;
  published_count: number;
  cover_url: string | null;
  created_at: string;
  updated_at: string;
};

export type QCCheck = { name: string; ok: boolean; detail: string };

export type Folder = FolderSummary & {
  settings: Settings;
  source_meta: {
    duration_s: number;
    width: number;
    height: number;
    fps: string;
    has_audio: boolean;
    video_codec: string;
    size_bytes: number;
  } | null;
  qc_report: { passed: boolean; checks: QCCheck[] } | null;
  available_resolutions: number[];
  clips: Clip[];
};

export type Plan = { count: number; output_size: [number, number]; segments: { index: number; start_ms: number; end_ms: number }[] };

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(await errorMessage(res));
  return res.status === 204 ? (undefined as T) : res.json();
}

async function errorMessage(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) return data.detail.map((d: { msg: string }) => d.msg).join(" · ");
  } catch {
    /* réponse non JSON */
  }
  return `Erreur ${res.status}`;
}

export const api = {
  folders: () => request<FolderSummary[]>("GET", "/api/folders"),
  folder: (id: number) => request<Folder>("GET", `/api/folders/${id}`),
  createFolder: (body: { name: string; description?: string; source_url?: string | null }) =>
    request<Folder>("POST", "/api/folders", body),
  updateFolder: (id: number, body: { name?: string; description?: string }) =>
    request<Folder>("PATCH", `/api/folders/${id}`, body),
  deleteFolder: (id: number) => request<void>("DELETE", `/api/folders/${id}`),
  previewPlan: (id: number, s: Settings) => request<Plan>("POST", `/api/folders/${id}/preview-plan`, s),
  process: (id: number, s: Settings) => request<Folder>("POST", `/api/folders/${id}/process`, s),
  updateClip: (id: number, body: { name?: string; description?: string }) =>
    request<Clip>("PATCH", `/api/clips/${id}`, body),
  youtubeLookup: (url: string) =>
    request<{ title: string; author: string; thumbnail_url: string; studio_help: string }>(
      "GET",
      `/api/youtube/lookup?url=${encodeURIComponent(url)}`,
    ),

  async uploadWatermark(id: number, file: File): Promise<Folder> {
    const res = await fetch(`/api/folders/${id}/watermark`, { method: "PUT", body: file });
    if (!res.ok) throw new Error(await errorMessage(res));
    return res.json();
  },

  /** Envoi du fichier vidéo avec suivi de progression (XHR, car fetch ne donne pas la progression d'envoi). */
  uploadSource(id: number, file: File, onProgress: (ratio: number) => void): Promise<Folder> {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("PUT", `/api/folders/${id}/source`);
      xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name));
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) return resolve(JSON.parse(xhr.responseText));
        try {
          const d = JSON.parse(xhr.responseText).detail;
          reject(new Error(typeof d === "string" ? d : `Erreur ${xhr.status}`));
        } catch {
          reject(new Error(`Erreur ${xhr.status}`));
        }
      };
      xhr.onerror = () => reject(new Error("Connexion interrompue pendant l'envoi."));
      xhr.send(file);
    });
  },
};

export function fmtDuration(ms: number): string {
  const s = Math.round(ms / 1000);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(sec).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

/** Horodatage précis au dixième : 01:30.0 */
export function fmtTimecode(ms: number): string {
  const tenths = Math.round(ms / 100); // arrondi une seule fois : jamais « 00:60.0 »
  const h = Math.floor(tenths / 36000);
  const m = Math.floor((tenths % 36000) / 600);
  const s = (tenths % 600) / 10;
  const ss = s.toFixed(1).padStart(4, "0");
  return (h ? `${h}:${String(m).padStart(2, "0")}` : String(m).padStart(2, "0")) + ":" + ss;
}

export function fmtBytes(b: number): string {
  if (b > 1024 ** 3) return `${(b / 1024 ** 3).toFixed(2)} Go`;
  if (b > 1024 ** 2) return `${(b / 1024 ** 2).toFixed(1)} Mo`;
  return `${Math.round(b / 1024)} Ko`;
}

export const STATUS_LABEL: Record<FolderSummary["status"], string> = {
  draft: "Brouillon",
  uploaded: "Vidéo importée",
  queued: "En attente",
  processing: "Découpage…",
  ready: "Prêt",
  qc_failed: "Contrôle échoué",
  error: "Erreur",
};

/** "30000/1001" → 29.97 */
export function fpsValue(fps: string): number {
  const [a, b] = fps.split("/").map(Number);
  return b ? a / b : a;
}
