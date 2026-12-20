export type Settings = {
  clip_seconds: number;
  min_seconds: number;
  mode: "smart" | "exact" | "balanced";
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
  hashtags: string;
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
  publishing_paused: boolean;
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
  qc_report: { passed: boolean; checks: QCCheck[]; warnings?: string[] } | null;
  available_resolutions: number[];
  clips: Clip[];
};

export type Plan = { estimate?: boolean; min_relaxed?: boolean; count: number; output_size: [number, number]; segments: { index: number; start_ms: number; end_ms: number }[] };

/** Session expirée : l'écran de connexion s'affiche. */
function unauthorized() {
  window.dispatchEvent(new Event("autoclip:unauthorized"));
}

export async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && !url.startsWith("/api/auth/")) unauthorized();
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
  updateFolder: (id: number, body: { name?: string; description?: string; publishing_paused?: boolean }) =>
    request<Folder>("PATCH", `/api/folders/${id}`, body),
  deleteFolder: (id: number) => request<void>("DELETE", `/api/folders/${id}`),
  previewPlan: (id: number, s: Settings) => request<Plan>("POST", `/api/folders/${id}/preview-plan`, s),
  process: (id: number, s: Settings) => request<Folder>("POST", `/api/folders/${id}/process`, s),
  updateClip: (id: number, body: { name?: string; description?: string; hashtags?: string }) =>
    request<Clip>("PATCH", `/api/clips/${id}`, body),
  deleteClip: (id: number) => request<void>("DELETE", `/api/clips/${id}`),

  // Connexion à AutoClip
  me: () => request<Me>("GET", "/api/auth/me"),
  login: (password: string) => request<void>("POST", "/api/auth/login", { password }),
  setup: (password: string) => request<void>("POST", "/api/auth/setup", { password }),
  logout: () => request<void>("POST", "/api/auth/logout"),
  changePassword: (current: string, password: string) =>
    request<void>("POST", "/api/auth/password", { current, password }),

  // Bibliothèque, réglages, tableau de bord
  library: (params: { q?: string; status?: string; folder_id?: number | null }) => {
    const qs = new URLSearchParams();
    if (params.q) qs.set("q", params.q);
    if (params.status) qs.set("status", params.status);
    if (params.folder_id) qs.set("folder_id", String(params.folder_id));
    return request<{ clips: LibraryClip[]; processing_folders: { id: number; number: number; name: string; progress: number }[] }>(
      "GET",
      `/api/clips?${qs}`,
    );
  },
  appSettings: () => request<AppSettings>("GET", "/api/settings"),
  saveAppSettings: (body: Partial<AppSettings>) => request<AppSettings>("PUT", "/api/settings", body),
  cleanup: (deleteSources: boolean) =>
    request<{ freed_bytes: number; removed_sources: number }>("POST", `/api/settings/cleanup?delete_sources=${deleteSources}`),
  dashboard: () => request<DashboardData>("GET", "/api/dashboard"),

  // TikTok
  tiktokStatus: () => request<TikTokStatus>("GET", "/api/tiktok/status"),
  tiktokDisconnect: () => request<void>("POST", "/api/tiktok/disconnect"),
  creatorInfo: () => request<CreatorInfo>("GET", "/api/tiktok/creator-info"),

  // Publications
  publications: (params: { status?: string; start?: string; end?: string; folder_id?: number } = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v).map(([k, v]) => [k, String(v)]));
    return request<Publication[]>("GET", `/api/publications?${qs}`);
  },
  createPublication: (body: PostOptions & { clip_id: number; when: string }) =>
    request<Publication>("POST", "/api/publications", body),
  bulkSchedule: (body: PostOptions & BulkRule & { clip_ids: number[] }) =>
    request<{ created: Publication[]; skipped_already_scheduled: number[]; waiting_no_slot: number[] }>(
      "POST",
      "/api/publications/bulk",
      body,
    ),
  updatePublication: (id: number, body: Partial<PostOptions> & { when?: string }) =>
    request<Publication>("PATCH", `/api/publications/${id}`, body),
  cancelPublication: (id: number) => request<Publication>("POST", `/api/publications/${id}/cancel`),
  retryPublication: (id: number) => request<Publication>("POST", `/api/publications/${id}/retry`),
  postponePublication: (id: number, minutes: number) =>
    request<Publication>("POST", `/api/publications/${id}/postpone`, { minutes }),
  swapPublications: (a: number, b: number) => request<Publication[]>("POST", "/api/publications/swap", { a, b }),

  youtubeLookup: (url: string) =>
    request<{ title: string; author: string; thumbnail_url: string; studio_help: string }>(
      "GET",
      `/api/youtube/lookup?url=${encodeURIComponent(url)}`,
    ),

  async uploadWatermark(id: number, file: File): Promise<Folder> {
    const res = await fetch(`/api/folders/${id}/watermark`, { method: "PUT", body: file });
    if (res.status === 401) unauthorized();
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
        if (xhr.status === 401) unauthorized();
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

// ------------------------------------------------------------------ types : connexion, TikTok, publications

export type Me = {
  authenticated: boolean;
  needs_setup: boolean;
  password_source: "env" | "db" | "none";
  password_is_default: boolean;
};

export type LibStatus = "processing" | "ready" | "scheduled" | "publishing" | "published" | "failed";

export type LibraryClip = Clip & {
  status: LibStatus;
  folder: { id: number; number: number; name: string };
  download_url: string;
};

export const LIB_STATUS_LABEL: Record<LibStatus, string> = {
  processing: "En cours de traitement",
  ready: "Prêt à publier",
  scheduled: "Programmé",
  publishing: "En cours de publication",
  published: "Publié",
  failed: "Échec",
};

/** Statut d'un clip (publish_status brut) → statut affiché */
export function clipStatus(publish_status: string): LibStatus {
  return (
    { scheduled: "scheduled", publishing: "publishing", processing: "publishing", published: "published", inbox: "published", failed: "failed" } as Record<string, LibStatus>
  )[publish_status] ?? "ready";
}

export type Privacy = "PUBLIC_TO_EVERYONE" | "MUTUAL_FOLLOW_FRIENDS" | "FOLLOWER_OF_CREATOR" | "SELF_ONLY";

export const PRIVACY_LABEL: Record<Privacy, string> = {
  PUBLIC_TO_EVERYONE: "Tout le monde",
  MUTUAL_FOLLOW_FRIENDS: "Amis",
  FOLLOWER_OF_CREATOR: "Abonnés",
  SELF_ONLY: "Moi uniquement",
};

export type PostOptions = {
  mode: "direct" | "inbox";
  caption: string;
  privacy_level: Privacy | null;
  disable_comment: boolean;
  disable_duet: boolean;
  disable_stitch: boolean;
  brand_content_toggle: boolean;
  brand_organic_toggle: boolean;
  is_aigc: boolean;
  consent: boolean;
};

export type BulkRule = {
  start_date: string;
  end_date: string | null;
  days_of_week: number[];
  dates: string[];
  start_time: string;
  end_time: string;
  interval_minutes: number;
  caption_template: string;
};

export type PubStatus = "scheduled" | "publishing" | "processing" | "published" | "inbox" | "failed" | "canceled";

export const PUB_STATUS_LABEL: Record<PubStatus, string> = {
  scheduled: "Programmée",
  publishing: "Envoi en cours",
  processing: "Traitement TikTok",
  published: "Publiée",
  inbox: "Dans les brouillons TikTok",
  failed: "Échec",
  canceled: "Annulée",
};

export type Publication = PostOptions & {
  id: number;
  status: PubStatus;
  scheduled_at: string;
  scheduled_local: string;
  publish_id: string | null;
  post_id: string | null;
  error: string | null;
  error_code: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  clip: { id: number; name: string; position: number; duration_ms: number; thumb_url: string | null; video_url: string };
  folder: { id: number; number: number; name: string; paused: boolean };
  logs: { at: string; level: "info" | "warn" | "error"; message: string }[];
};

export type CreatorInfo = {
  creator_avatar_url?: string;
  creator_username?: string;
  creator_nickname?: string;
  privacy_level_options?: Privacy[];
  comment_disabled?: boolean;
  duet_disabled?: boolean;
  stitch_disabled?: boolean;
  max_video_post_duration_sec?: number;
};

export type TikTokAccount = {
  open_id_suffix: string;
  display_name: string;
  username: string;
  avatar_url: string;
  scopes: string[];
  can_direct_post: boolean;
  can_upload_draft: boolean;
  access_expires_at: string;
  refresh_expires_at: string;
  connected_at: string;
  last_error: string | null;
  creator_info: CreatorInfo | null;
};

export type TikTokStatus = {
  configured: boolean;
  missing: string[];
  redirect_uri: string;
  requested_scopes: string[];
  app_audited: boolean;
  account: TikTokAccount | null;
};

export type AppSettings = {
  queue_paused: boolean;
  daily_limit: number;
  min_gap_minutes: number;
  app_audited: boolean;
  default_hashtags: string;
  timezone: string;
  password_is_default: boolean;
  disk: { free: number; total: number };
};

export type DashboardData = {
  videos_imported: number;
  videos_processing: number;
  clips_total: number;
  clips_published: number;
  clips_scheduled: number;
  clips_publishing: number;
  publications_failed: number;
  next: Publication[];
  recent: Publication[];
  in_flight: Publication[];
  queue_paused: boolean;
  tiktok: { connected: boolean; display_name: string | null; username: string | null; avatar_url: string | null; last_error: string | null };
};

const TZ = "Europe/Brussels";

/** "2026-12-24T18:00:00+00:00" → "jeu. 24/12 à 19:00" (heure de Bruxelles) */
export function fmtWhen(iso: string): string {
  const d = new Date(iso);
  const day = d.toLocaleDateString("fr-BE", { timeZone: TZ, weekday: "short", day: "2-digit", month: "2-digit" });
  const time = d.toLocaleTimeString("fr-BE", { timeZone: TZ, hour: "2-digit", minute: "2-digit" });
  return `${day} à ${time}`;
}

/** Date et heure locales de Bruxelles au format des champs <input type="datetime-local"> */
export function brusselsInput(date: Date): string {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", {
      timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    }).formatToParts(date).map((p) => [p.type, p.value]),
  );
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

export const DEFAULT_SETTINGS: Settings = {
  mode: "smart",
  clip_seconds: 90,
  min_seconds: 74,
  format: "9:16",
  fit: "blur",
  resolution: null,
  watermark_text: "",
  watermark_image: false,
  watermark_position: "bottom-right",
  watermark_opacity: 0.7,
  name_pattern: "CLIP {n}",
};

/** Réglages d'un dossier complétés avec les valeurs par défaut (anciens dossiers). */
export function withDefaults(s: Partial<Settings> | null | undefined): Settings {
  return { ...DEFAULT_SETTINGS, ...(s ?? {}) };
}
