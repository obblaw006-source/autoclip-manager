import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { AlertTriangle, CalendarClock, Download, Loader2, Pencil, Play, Send, Trash2 } from "lucide-react";
import type { AppSettings, BulkRule, Clip, CreatorInfo, PostOptions, Privacy, TikTokStatus } from "../api";
import { api, brusselsInput, clipStatus, fmtBytes, fmtDuration, fmtTimecode, PRIVACY_LABEL } from "../api";
import { Alert, Button, Chip, Label, LibStatusBadge, Modal, Toggle, inputCls } from "./ui";

type ClipLike = Clip & { folder?: { id: number; number: number; name: string } };

// ------------------------------------------------------------------ carte d'un clip

export function ClipCard({
  clip,
  onChanged,
  selected,
  onSelect,
  showFolder = false,
}: {
  clip: ClipLike;
  onChanged: () => void;
  selected?: boolean;
  onSelect?: (v: boolean) => void;
  showFolder?: boolean;
}) {
  const [modal, setModal] = useState<null | "play" | "edit" | "publish" | "schedule">(null);
  const vertical = clip.height > clip.width;
  const status = clipStatus(clip.publish_status);
  const canPublish = status === "ready" || status === "failed";

  return (
    <div className={`group flex flex-col overflow-hidden rounded-xl border bg-ink-900 transition-colors ${selected ? "border-volt-500" : "border-ink-800 hover:border-ink-700"}`}>
      <button
        onClick={() => setModal("play")}
        className={`relative block w-full overflow-hidden bg-black ${vertical ? "aspect-[9/16]" : clip.width === clip.height ? "aspect-square" : "aspect-video"}`}
        aria-label={`Lire ${clip.name}`}
      >
        {clip.thumb_url && <img src={clip.thumb_url} alt="" loading="lazy" className="size-full object-contain transition-transform duration-300 group-hover:scale-[1.03]" />}
        <span className="absolute inset-0 grid place-items-center bg-black/0 transition-colors group-hover:bg-black/40">
          <Play className="size-10 fill-white text-white opacity-0 transition-opacity group-hover:opacity-100" />
        </span>
        <span className="absolute right-2 top-2 rounded bg-black/70 px-1.5 py-0.5 font-mono text-[11px]">{fmtDuration(clip.duration_ms)}</span>
        <span className="absolute bottom-2 left-2 rounded-full bg-black/80"><LibStatusBadge status={status} /></span>
      </button>
      {onSelect && (
        <label className="flex cursor-pointer items-center gap-2 border-b border-ink-800 px-3 py-1.5 text-xs text-ink-300">
          <input type="checkbox" className="accent-volt-500" checked={!!selected} onChange={(e) => onSelect(e.target.checked)} />
          Sélectionner
        </label>
      )}
      <div className="flex flex-1 flex-col gap-1 p-3">
        <div className="truncate text-sm font-bold" title={clip.name}>{clip.name}</div>
        {showFolder && clip.folder && (
          <Link to={`/dossiers/${clip.folder.id}`} className="truncate text-xs text-volt-300 hover:underline">{clip.folder.name}</Link>
        )}
        <div className="font-mono text-[11px] text-ink-500" title="Début → fin dans la vidéo originale">
          {fmtTimecode(clip.start_ms)} → {fmtTimecode(clip.end_ms)}
        </div>
        {clip.description && <p className="line-clamp-2 text-xs text-ink-300">{clip.description}</p>}
        <div className="mt-auto grid grid-cols-2 gap-1.5 pt-2">
          <a
            href={`/api/clips/${clip.id}/download`}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-ink-700 bg-ink-850 px-2 py-1.5 text-xs font-semibold hover:border-volt-500"
          >
            <Download className="size-3.5" /> Télécharger
          </a>
          <Button small variant="ghost" onClick={() => setModal("edit")}><Pencil className="size-3.5" /> Modifier</Button>
          <Button small onClick={() => setModal("publish")} disabled={!canPublish} title={canPublish ? "" : "Déjà programmé ou publié"}>
            <Send className="size-3.5" /> Publier
          </Button>
          <Button small variant="ghost" onClick={() => setModal("schedule")} disabled={!canPublish}>
            <CalendarClock className="size-3.5" /> Planifier
          </Button>
        </div>
      </div>

      {modal === "play" && <PlayerModal clip={clip} onClose={() => setModal(null)} />}
      {modal === "edit" && <EditClipModal clip={clip} onClose={() => setModal(null)} onSaved={onChanged} />}
      {(modal === "publish" || modal === "schedule") && (
        <PublishModal clips={[clip]} schedule={modal === "schedule"} onClose={() => setModal(null)} onDone={onChanged} />
      )}
    </div>
  );
}

export function PlayerModal({ clip, onClose }: { clip: Clip; onClose: () => void }) {
  return (
    <Modal title={clip.name} onClose={onClose} wide>
      <video src={clip.video_url} controls autoPlay className="max-h-[70vh] w-full rounded-lg bg-black" />
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 font-mono text-xs text-ink-500">
        <span>Dans la vidéo originale : {fmtTimecode(clip.start_ms)} → {fmtTimecode(clip.end_ms)}</span>
        <span>Durée {fmtTimecode(clip.duration_ms)}</span>
        <span>{clip.width}×{clip.height}</span>
        <span>{fmtBytes(clip.size_bytes)}</span>
      </div>
    </Modal>
  );
}

export function EditClipModal({ clip, onClose, onSaved }: { clip: Clip; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(clip.name);
  const [description, setDescription] = useState(clip.description);
  const [hashtags, setHashtags] = useState(clip.hashtags);
  const [error, setError] = useState<string | null>(null);
  const locked = ["scheduled", "publishing"].includes(clipStatus(clip.publish_status));

  async function save() {
    try {
      await api.updateClip(clip.id, { name: name.trim() || clip.name, description, hashtags: normalizeTags(hashtags) });
      onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function remove() {
    if (!confirm(`Supprimer définitivement « ${clip.name} » ? Les clips suivants seront renumérotés.`)) return;
    try {
      await api.deleteClip(clip.id);
      onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <Modal title={`Modifier ${clip.name}`} onClose={onClose}>
      <div className="space-y-4">
        <div>
          <Label>Titre du clip</Label>
          <input className={inputCls} value={name} maxLength={200} onChange={(e) => setName(e.target.value)} />
        </div>
        <div>
          <Label hint="Utilisée comme légende TikTok par défaut.">Description</Label>
          <textarea className={`${inputCls} min-h-24`} value={description} maxLength={2000} onChange={(e) => setDescription(e.target.value)} />
        </div>
        <div>
          <Label hint="Séparés par des espaces, ex. #film #extrait">Hashtags</Label>
          <input className={inputCls} value={hashtags} maxLength={500} onChange={(e) => setHashtags(e.target.value)} placeholder="#film #extrait" />
        </div>
        {error && <Alert>{error}</Alert>}
        <div className="flex flex-wrap justify-between gap-2 border-t border-ink-800 pt-4">
          <Button variant="danger" onClick={remove} disabled={locked} title={locked ? "Annule d'abord la publication programmée" : ""}>
            <Trash2 className="size-4" /> Supprimer
          </Button>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onClose}>Annuler</Button>
            <Button onClick={save}>Enregistrer</Button>
          </div>
        </div>
      </div>
    </Modal>
  );
}

function normalizeTags(s: string): string {
  return s
    .split(/[\s,]+/)
    .filter(Boolean)
    .map((t) => (t.startsWith("#") ? t : `#${t}`))
    .join(" ");
}

// ------------------------------------------------------------------ options de publication TikTok

const DEFAULT_OPTIONS: PostOptions = {
  mode: "direct",
  caption: "",
  privacy_level: null, // règle TikTok : aucune visibilité choisie par défaut
  disable_comment: true,
  disable_duet: true,
  disable_stitch: true,
  brand_content_toggle: false,
  brand_organic_toggle: false,
  is_aigc: false,
  consent: false,
};

type Ctx = { status: TikTokStatus; info: CreatorInfo | null; settings: AppSettings; infoError: string | null };

/** Charge l'état du compte et les infos créateur À JOUR (exigé par TikTok à chaque ouverture). */
function usePublishContext() {
  const [ctx, setCtx] = useState<Ctx | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    (async () => {
      try {
        const [status, settings] = await Promise.all([api.tiktokStatus(), api.appSettings()]);
        let info: CreatorInfo | null = null;
        let infoError: string | null = null;
        if (status.account) {
          try {
            info = await api.creatorInfo();
          } catch (e) {
            infoError = (e as Error).message;
          }
        }
        setCtx({ status, info, settings, infoError });
      } catch (e) {
        setError((e as Error).message);
      }
    })();
  }, []);
  return { ctx, error };
}

function PostOptionsForm({
  ctx,
  opts,
  set,
  maxDurationMs,
  captionField = true,
}: {
  ctx: Ctx;
  opts: PostOptions;
  set: (p: Partial<PostOptions>) => void;
  maxDurationMs: number;
  captionField?: boolean;
}) {
  const acc = ctx.status.account!;
  const info = ctx.info ?? acc.creator_info ?? {};
  const audited = ctx.settings.app_audited;
  const options = (info.privacy_level_options ?? []) as Privacy[];
  const tooLong = info.max_video_post_duration_sec && maxDurationMs / 1000 > info.max_video_post_duration_sec;
  const commercial = opts.brand_content_toggle || opts.brand_organic_toggle;
  const [commercialOn, setCommercialOn] = useState(commercial);

  return (
    <div className="space-y-5">
      <div className="flex items-center gap-3 rounded-lg border border-ink-800 bg-ink-850 p-3">
        {(info.creator_avatar_url || acc.avatar_url) && (
          <img src={info.creator_avatar_url || acc.avatar_url} alt="" className="size-9 rounded-full" />
        )}
        <div className="min-w-0 text-sm">
          <div className="text-xs text-ink-500">Publication sur le compte TikTok</div>
          <div className="truncate font-bold">
            {info.creator_nickname || acc.display_name} <span className="font-normal text-ink-500">@{info.creator_username || acc.username}</span>
          </div>
        </div>
      </div>
      {ctx.infoError && <Alert kind="warn">Infos du compte non actualisées : {ctx.infoError}</Alert>}
      {tooLong && (
        <Alert>Ce compte accepte des vidéos de {info.max_video_post_duration_sec} s maximum.</Alert>
      )}

      <div>
        <Label>Type d'envoi</Label>
        <div className="flex flex-wrap gap-2">
          <Chip active={opts.mode === "direct"} onClick={() => acc.can_direct_post && set({ mode: "direct" })}>
            Publication directe {!acc.can_direct_post && "(non autorisée)"}
          </Chip>
          <Chip active={opts.mode === "inbox"} onClick={() => acc.can_upload_draft && set({ mode: "inbox" })}>
            Brouillon TikTok {!acc.can_upload_draft && "(non autorisé)"}
          </Chip>
        </div>
        <p className="mt-2 text-xs text-ink-500">
          {opts.mode === "direct"
            ? "La vidéo est publiée directement sur ton profil avec les réglages ci-dessous."
            : "La vidéo arrive dans tes brouillons/notifications TikTok : tu ajoutes la légende et tu publies depuis l'appli TikTok. Solution autorisée si la publication directe n'est pas encore validée par TikTok."}
        </p>
      </div>

      {opts.mode === "direct" && (
        <>
          {captionField && (
            <div>
              <Label hint={`${opts.caption.length} / 2200 caractères · hashtags et @mentions acceptés`}>Légende (titre TikTok)</Label>
              <textarea className={`${inputCls} min-h-24`} maxLength={2200} value={opts.caption} onChange={(e) => set({ caption: e.target.value })} />
            </div>
          )}

          <div>
            <Label hint="Obligatoire : TikTok interdit de choisir à ta place.">Qui peut voir cette vidéo ?</Label>
            <div className="flex flex-wrap gap-2">
              {options.length === 0 && <span className="text-sm text-ink-500">Aucune option reçue de TikTok.</span>}
              {options.map((p) => {
                const blocked = (!audited && p !== "SELF_ONLY") || (opts.brand_content_toggle && p === "SELF_ONLY");
                return (
                  <button
                    key={p}
                    type="button"
                    disabled={blocked}
                    onClick={() => set({ privacy_level: p })}
                    className={`rounded-lg border px-3 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
                      opts.privacy_level === p ? "border-volt-500 bg-volt-600/20 text-volt-300" : "border-ink-700 bg-ink-850 text-ink-300 hover:border-ink-500"
                    }`}
                  >
                    {PRIVACY_LABEL[p] ?? p}
                  </button>
                );
              })}
            </div>
            {!audited && (
              <p className="mt-2 text-xs text-amber-200">
                Application TikTok non encore validée (audit) : TikTok n'accepte que « Moi uniquement », sur un compte réglé en privé.
                Une fois l'audit validé, active-le dans Paramètres.
              </p>
            )}
          </div>

          <div className="space-y-3">
            <Label>Interactions</Label>
            <Toggle checked={!opts.disable_comment} disabled={info.comment_disabled} onChange={(v) => set({ disable_comment: !v })}
              label="Autoriser les commentaires" hint={info.comment_disabled ? "Désactivé dans les réglages de ton compte TikTok" : undefined} />
            <Toggle checked={!opts.disable_duet} disabled={info.duet_disabled} onChange={(v) => set({ disable_duet: !v })}
              label="Autoriser les duos" hint={info.duet_disabled ? "Désactivé dans les réglages de ton compte TikTok" : undefined} />
            <Toggle checked={!opts.disable_stitch} disabled={info.stitch_disabled} onChange={(v) => set({ disable_stitch: !v })}
              label="Autoriser les collages (stitch)" hint={info.stitch_disabled ? "Désactivé dans les réglages de ton compte TikTok" : undefined} />
          </div>

          <div className="space-y-3">
            <Toggle
              checked={commercialOn}
              onChange={(v) => {
                setCommercialOn(v);
                if (!v) set({ brand_content_toggle: false, brand_organic_toggle: false });
              }}
              label="Contenu commercial"
              hint="Indique si cette vidéo fait la promotion de toi, d'une marque, d'un produit ou d'un service."
            />
            {commercialOn && (
              <div className="ml-12 space-y-2">
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" className="accent-volt-500" checked={opts.brand_organic_toggle} onChange={(e) => set({ brand_organic_toggle: e.target.checked })} />
                  Ta marque (tu fais ta propre promotion) — affiché « Contenu promotionnel »
                </label>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    className="accent-volt-500"
                    checked={opts.brand_content_toggle}
                    onChange={(e) => set({ brand_content_toggle: e.target.checked, privacy_level: e.target.checked && opts.privacy_level === "SELF_ONLY" ? null : opts.privacy_level })}
                  />
                  Contenu de marque (partenariat rémunéré) — affiché « Partenariat rémunéré »
                </label>
                {!opts.brand_content_toggle && !opts.brand_organic_toggle && (
                  <p className="text-xs text-amber-200">Choisis au moins une option, ou désactive « Contenu commercial ».</p>
                )}
              </div>
            )}
            <Toggle checked={opts.is_aigc} onChange={(v) => set({ is_aigc: v })} label="Contenu généré par IA" hint="Ajoute l'étiquette « Généré par IA » de TikTok." />
          </div>
        </>
      )}

      <label className="flex items-start gap-2 rounded-lg border border-ink-800 bg-ink-850 p-3 text-xs text-ink-300">
        <input type="checkbox" className="mt-0.5 accent-volt-500" checked={opts.consent} onChange={(e) => set({ consent: e.target.checked })} />
        <span>
          En publiant, j'accepte la{" "}
          <a className="text-volt-300 underline" href="https://www.tiktok.com/legal/page/global/music-usage-confirmation/en" target="_blank" rel="noreferrer">confirmation d'utilisation de la musique</a>
          {opts.brand_content_toggle && (
            <>
              {" "}et la{" "}
              <a className="text-volt-300 underline" href="https://www.tiktok.com/legal/page/global/bc-policy/en" target="_blank" rel="noreferrer">politique sur le contenu de marque</a>
            </>
          )}{" "}
          de TikTok. La vidéo peut mettre quelques minutes à apparaître sur ton profil après l'envoi.
        </span>
      </label>
    </div>
  );
}

function optionsProblem(ctx: Ctx, opts: PostOptions, commercialIncomplete: boolean): string | null {
  if (opts.mode === "direct" && !opts.privacy_level) return "Choisis qui peut voir la vidéo.";
  if (opts.mode === "direct" && commercialIncomplete) return "Précise le type de contenu commercial.";
  if (!opts.consent) return "Coche la case d'accord avec les conditions de TikTok.";
  if (opts.mode === "direct" && !ctx.status.account?.can_direct_post) return "Publication directe non autorisée pour ce compte.";
  return null;
}

function NotConnected({ status }: { status: TikTokStatus }) {
  return (
    <div className="space-y-3">
      <Alert kind="warn">
        {status.configured
          ? "Aucun compte TikTok n'est connecté."
          : `TikTok n'est pas encore configuré (il manque : ${status.missing.join(", ")}).`}
      </Alert>
      <Link to="/tiktok" className="inline-flex text-sm font-semibold text-volt-300 hover:underline">
        Aller à la page Compte TikTok →
      </Link>
    </div>
  );
}

// ------------------------------------------------------------------ publier / planifier UN clip

export function PublishModal({
  clips,
  schedule,
  onClose,
  onDone,
}: {
  clips: Clip[];
  schedule: boolean;
  onClose: () => void;
  onDone: () => void;
}) {
  const clip = clips[0];
  const { ctx, error: ctxError } = usePublishContext();
  const [opts, setOpts] = useState<PostOptions>(DEFAULT_OPTIONS);
  const [when, setWhen] = useState(() => brusselsInput(new Date(Date.now() + 60 * 60 * 1000)).slice(0, 14) + "00");
  const [later, setLater] = useState(schedule);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  useEffect(() => {
    if (ctx) {
      const tags = clip.hashtags || ctx.settings.default_hashtags;
      setOpts((o) => ({
        ...o,
        caption: [clip.description, tags].filter(Boolean).join(" ").trim().slice(0, 2200),
        mode: ctx.status.account && !ctx.status.account.can_direct_post && ctx.status.account.can_upload_draft ? "inbox" : "direct",
      }));
    }
  }, [ctx, clip]);

  const set = (p: Partial<PostOptions>) => setOpts((o) => ({ ...o, ...p }));
  const commercialIncomplete = false;
  const problem = ctx?.status.account ? optionsProblem(ctx, opts, commercialIncomplete) : null;

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const p = await api.createPublication({ ...opts, clip_id: clip.id, when: later ? when : "now" });
      setDone(
        later
          ? `Programmé pour le ${new Date(p.scheduled_at).toLocaleString("fr-BE", { timeZone: "Europe/Brussels", dateStyle: "full", timeStyle: "short" })}.`
          : p.status === "scheduled"
            ? "Ajouté en tête de la file : il partira dès que la publication précédente sera terminée (écart minimal entre deux publications)."
            : "Envoi vers TikTok lancé. Suis l'avancement dans la page Publications : rien n'est indiqué comme publié tant que TikTok ne l'a pas confirmé.",
      );
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title={`${later ? "Planifier" : "Publier"} ${clip.name} sur TikTok`} onClose={onClose} wide>
      {ctxError && <Alert>{ctxError}</Alert>}
      {!ctx && !ctxError && <Loader2 className="mx-auto size-6 animate-spin text-ink-500" />}
      {ctx && !ctx.status.account && <NotConnected status={ctx.status} />}
      {ctx?.status.account && done && (
        <div className="space-y-4">
          <Alert kind="ok">{done}</Alert>
          <div className="flex justify-end gap-2">
            <Link to="/publications" className="inline-flex items-center rounded-lg border border-ink-700 px-4 py-2.5 text-sm font-semibold hover:border-volt-500">Voir les publications</Link>
            <Button onClick={onClose}>Fermer</Button>
          </div>
        </div>
      )}
      {ctx?.status.account && !done && (
        <div className="grid gap-6 md:grid-cols-[200px_1fr]">
          <div>
            <video src={clip.video_url} controls className="aspect-[9/16] w-full rounded-lg bg-black object-contain" />
            <div className="mt-2 font-mono text-xs text-ink-500">{fmtDuration(clip.duration_ms)} · {clip.width}×{clip.height}</div>
          </div>
          <div className="space-y-5">
            <PostOptionsForm ctx={ctx} opts={opts} set={set} maxDurationMs={clip.duration_ms} />
            <div>
              <Label>Quand ?</Label>
              <div className="flex flex-wrap items-center gap-2">
                <Chip active={!later} onClick={() => setLater(false)}>Maintenant</Chip>
                <Chip active={later} onClick={() => setLater(true)}>Planifier</Chip>
                {later && (
                  <input type="datetime-local" className={`${inputCls} w-auto`} value={when} onChange={(e) => setWhen(e.target.value)} />
                )}
              </div>
              {later && <p className="mt-1 text-xs text-ink-500">Heure de Bruxelles. Ton PC et AutoClip doivent être allumés à cette heure-là.</p>}
            </div>
            {error && <Alert>{error}</Alert>}
            <div className="flex justify-end gap-2 border-t border-ink-800 pt-4">
              <Button variant="ghost" onClick={onClose}>Annuler</Button>
              <Button onClick={submit} disabled={busy || !!problem} title={problem ?? ""}>
                {busy ? <Loader2 className="size-4 animate-spin" /> : later ? <CalendarClock className="size-4" /> : <Send className="size-4" />}
                {later ? "Planifier" : "Publier maintenant"}
              </Button>
            </div>
            {problem && <p className="text-right text-xs text-ink-500">{problem}</p>}
          </div>
        </div>
      )}
    </Modal>
  );
}

// ------------------------------------------------------------------ planifier PLUSIEURS clips

const DAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"];

export function BulkScheduleModal({ clips, onClose, onDone }: { clips: Clip[]; onClose: () => void; onDone: () => void }) {
  const { ctx, error: ctxError } = usePublishContext();
  const [opts, setOpts] = useState<PostOptions>(DEFAULT_OPTIONS);
  const today = brusselsInput(new Date()).slice(0, 10);
  const [rule, setRule] = useState<BulkRule>({
    start_date: today,
    end_date: null,
    days_of_week: [0, 1, 2, 3, 4, 5, 6],
    dates: [],
    start_time: "12:00",
    end_time: "20:00",
    interval_minutes: 120,
    caption_template: "{description} {hashtags}",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<string | null>(null);
  const set = (p: Partial<PostOptions>) => setOpts((o) => ({ ...o, ...p }));
  const setR = (p: Partial<BulkRule>) => setRule((r) => ({ ...r, ...p }));
  const eligible = useMemo(() => clips.filter((c) => ["ready", "failed"].includes(clipStatus(c.publish_status))), [clips]);
  const longest = Math.max(0, ...eligible.map((c) => c.duration_ms));
  const perDay = Math.max(1, Math.floor(((toMin(rule.end_time) - toMin(rule.start_time)) / rule.interval_minutes)) + 1);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const r = await api.bulkSchedule({ ...opts, ...rule, clip_ids: eligible.map((c) => c.id) });
      const first = r.created[0];
      const last = r.created.at(-1);
      setResult(
        `${r.created.length} clip(s) programmé(s)` +
          (first && last ? ` du ${fmtDay(first.scheduled_at)} au ${fmtDay(last.scheduled_at)}` : "") +
          (r.skipped_already_scheduled.length ? ` · ${r.skipped_already_scheduled.length} déjà programmé(s), ignoré(s)` : "") +
          (r.waiting_no_slot.length ? ` · ${r.waiting_no_slot.length} sans créneau libre (élargis la période)` : "") + ".",
      );
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const problem = ctx?.status.account ? optionsProblem(ctx, opts, false) : null;

  return (
    <Modal title={`Planifier ${eligible.length} clip(s)`} onClose={onClose} wide>
      {ctxError && <Alert>{ctxError}</Alert>}
      {!ctx && !ctxError && <Loader2 className="mx-auto size-6 animate-spin text-ink-500" />}
      {ctx && !ctx.status.account && <NotConnected status={ctx.status} />}
      {ctx?.status.account && result && (
        <div className="space-y-4">
          <Alert kind="ok">{result}</Alert>
          <div className="flex justify-end gap-2">
            <Link to="/calendrier" className="inline-flex items-center rounded-lg border border-ink-700 px-4 py-2.5 text-sm font-semibold hover:border-volt-500">Voir le calendrier</Link>
            <Button onClick={onClose}>Fermer</Button>
          </div>
        </div>
      )}
      {ctx?.status.account && !result && (
        <div className="space-y-6">
          {eligible.length < clips.length && (
            <Alert kind="info">{clips.length - eligible.length} clip(s) déjà programmé(s) ou publié(s) seront ignorés (jamais de double publication).</Alert>
          )}
          <div className="rounded-lg border border-ink-800 bg-ink-850 p-4">
            <div className="mb-3 text-sm font-bold">Créneaux (heure de Bruxelles) — les clips partent dans l'ordre CLIP 1, CLIP 2…</div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <Label>À partir du</Label>
                <input type="date" className={inputCls} value={rule.start_date} min={today} onChange={(e) => setR({ start_date: e.target.value })} />
              </div>
              <div>
                <Label hint="Facultatif">Jusqu'au</Label>
                <input type="date" className={inputCls} value={rule.end_date ?? ""} min={rule.start_date} onChange={(e) => setR({ end_date: e.target.value || null })} />
              </div>
              <div className="sm:col-span-2">
                <Label>Jours</Label>
                <div className="flex flex-wrap gap-1.5">
                  {DAYS.map((d, i) => (
                    <Chip
                      key={d}
                      active={rule.days_of_week.includes(i)}
                      onClick={() =>
                        setR({ days_of_week: rule.days_of_week.includes(i) ? rule.days_of_week.filter((x) => x !== i) : [...rule.days_of_week, i].sort() })
                      }
                    >
                      {d}
                    </Chip>
                  ))}
                </div>
              </div>
              <div>
                <Label>Première publication</Label>
                <input type="time" className={inputCls} value={rule.start_time} onChange={(e) => setR({ start_time: e.target.value })} />
              </div>
              <div>
                <Label>Dernière publication au plus tard</Label>
                <input type="time" className={inputCls} value={rule.end_time} onChange={(e) => setR({ end_time: e.target.value })} />
              </div>
              <div>
                <Label hint={`≈ ${perDay} publication(s) par jour`}>Intervalle (minutes)</Label>
                <input type="number" min={1} max={1440} className={inputCls} value={rule.interval_minutes} onChange={(e) => setR({ interval_minutes: Math.max(1, Number(e.target.value) || 60) })} />
              </div>
              <div>
                <Label hint="{titre} {description} {hashtags} {n}">Modèle de légende</Label>
                <input className={inputCls} value={rule.caption_template} maxLength={2200} onChange={(e) => setR({ caption_template: e.target.value })} />
              </div>
            </div>
            {perDay > ctx.settings.daily_limit && (
              <p className="mt-3 flex items-center gap-1.5 text-xs text-amber-200">
                <AlertTriangle className="size-3.5" /> Plus de {ctx.settings.daily_limit} publications par jour : les suivantes attendront le lendemain (limite TikTok).
              </p>
            )}
          </div>
          <PostOptionsForm ctx={ctx} opts={opts} set={set} maxDurationMs={longest} captionField={false} />
          {error && <Alert>{error}</Alert>}
          <div className="flex justify-end gap-2 border-t border-ink-800 pt-4">
            <Button variant="ghost" onClick={onClose}>Annuler</Button>
            <Button onClick={submit} disabled={busy || !!problem || eligible.length === 0} title={problem ?? ""}>
              {busy ? <Loader2 className="size-4 animate-spin" /> : <CalendarClock className="size-4" />} Planifier {eligible.length} clip(s)
            </Button>
          </div>
          {problem && <p className="text-right text-xs text-ink-500">{problem}</p>}
        </div>
      )}
    </Modal>
  );
}

function toMin(t: string) {
  const [h, m] = t.split(":").map(Number);
  return h * 60 + m;
}

function fmtDay(iso: string) {
  return new Date(iso).toLocaleString("fr-BE", { timeZone: "Europe/Brussels", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}
