import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { ArrowDown, ArrowUp, ChevronDown, Loader2, Pause, Play, RotateCcw, X } from "lucide-react";
import type { Publication } from "../api";
import { api, fmtDuration, fmtWhen, PRIVACY_LABEL } from "../api";
import { Alert, Button, Chip, Label, Modal, PageTitle, PubStatusBadge, inputCls } from "../components/ui";

const TABS = [
  { key: "upcoming", label: "À venir", status: "scheduled" },
  { key: "running", label: "En cours", status: "publishing,processing" },
  { key: "done", label: "Effectuées", status: "published,inbox" },
  { key: "failed", label: "Échecs", status: "failed" },
  { key: "canceled", label: "Annulées", status: "canceled" },
] as const;

export default function Publications() {
  const [tab, setTab] = useState<(typeof TABS)[number]["key"]>("upcoming");
  const [items, setItems] = useState<Publication[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [paused, setPaused] = useState<boolean | null>(null);
  const [editing, setEditing] = useState<Publication | null>(null);
  const current = TABS.find((t) => t.key === tab)!;

  const load = useCallback(async () => {
    try {
      const [list, settings] = await Promise.all([api.publications({ status: current.status }), api.appSettings()]);
      setItems(tab === "upcoming" || tab === "running" ? list : [...list].reverse());
      setPaused(settings.queue_paused);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [current.status, tab]);

  useEffect(() => {
    setItems(null);
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);

  async function act(fn: () => Promise<unknown>) {
    try {
      await fn();
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
    load();
  }

  return (
    <div className="animate-rise mx-auto max-w-5xl space-y-5">
      <PageTitle title="Publications" subtitle="File d'attente fiable : une seule publication à la fois, jamais deux fois le même clip.">
        {paused !== null && (
          <Button variant={paused ? "primary" : "ghost"} onClick={() => act(() => api.saveAppSettings({ queue_paused: !paused }))}>
            {paused ? <><Play className="size-4" /> Reprendre la file</> : <><Pause className="size-4" /> Tout mettre en pause</>}
          </Button>
        )}
      </PageTitle>
      {paused && <Alert kind="warn">La file est en pause : aucune publication ne part jusqu'à ce que tu la reprennes.</Alert>}

      <div className="flex flex-wrap gap-2">
        {TABS.map((t) => (
          <Chip key={t.key} active={tab === t.key} onClick={() => setTab(t.key)}>{t.label}</Chip>
        ))}
      </div>
      {error && <Alert>{error}</Alert>}
      {!items && !error && <Loader2 className="size-6 animate-spin text-ink-500" />}
      {items?.length === 0 && <p className="text-sm text-ink-500">Rien ici pour le moment.</p>}

      <div className="space-y-3">
        {items?.map((p, i) => (
          <PubRow
            key={p.id}
            p={p}
            onEdit={() => setEditing(p)}
            onCancel={() => confirm(`Annuler la publication de « ${p.clip.name} » ?`) && act(() => api.cancelPublication(p.id))}
            onRetry={() => act(() => api.retryPublication(p.id))}
            onPostpone={(m) => act(() => api.postponePublication(p.id, m))}
            onUp={tab === "upcoming" && i > 0 ? () => act(() => api.swapPublications(p.id, items[i - 1].id)) : undefined}
            onDown={tab === "upcoming" && i < items.length - 1 ? () => act(() => api.swapPublications(p.id, items[i + 1].id)) : undefined}
          />
        ))}
      </div>
      {editing && <EditPublicationModal p={editing} onClose={() => setEditing(null)} onSaved={load} />}
    </div>
  );
}

function PubRow({
  p,
  onEdit,
  onCancel,
  onRetry,
  onPostpone,
  onUp,
  onDown,
}: {
  p: Publication;
  onEdit: () => void;
  onCancel: () => void;
  onRetry: () => void;
  onPostpone: (minutes: number) => void;
  onUp?: () => void;
  onDown?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const when = p.status === "scheduled" ? p.scheduled_at : p.finished_at ?? p.started_at ?? p.scheduled_at;
  return (
    <div className="rounded-xl border border-ink-800 bg-ink-900">
      <div className="flex flex-wrap items-center gap-3 p-3">
        {p.clip.thumb_url && <img src={p.clip.thumb_url} alt="" className="h-16 w-9 rounded bg-black object-contain" />}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-bold">{p.clip.name}</span>
            <PubStatusBadge status={p.status} />
            {p.folder.paused && p.status === "scheduled" && <span className="text-xs text-amber-300">dossier en pause</span>}
          </div>
          <div className="text-xs text-ink-500">
            <Link to={`/dossiers/${p.folder.id}`} className="hover:underline">{p.folder.name}</Link> · {fmtDuration(p.clip.duration_ms)} ·{" "}
            {p.mode === "direct" ? `direct, ${p.privacy_level ? PRIVACY_LABEL[p.privacy_level] : "?"}` : "brouillon TikTok"}
          </div>
          <div className="mt-0.5 text-sm text-ink-300">{fmtWhen(when)}</div>
          {p.error && <p className="mt-1 text-sm text-rose-300">{p.error}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {onUp && <Button small variant="ghost" onClick={onUp} title="Passer avant"><ArrowUp className="size-3.5" /></Button>}
          {onDown && <Button small variant="ghost" onClick={onDown} title="Passer après"><ArrowDown className="size-3.5" /></Button>}
          {p.status === "scheduled" && (
            <>
              <Button small variant="ghost" onClick={onEdit}>Modifier</Button>
              <Button small variant="ghost" onClick={() => onPostpone(60)}>+1 h</Button>
              <Button small variant="ghost" onClick={() => onPostpone(24 * 60)}>+1 jour</Button>
              <Button small variant="danger" onClick={onCancel}><X className="size-3.5" /> Annuler</Button>
            </>
          )}
          {(p.status === "failed" || p.status === "canceled") && (
            <Button small onClick={onRetry} title="Crée une nouvelle publication (vérifie d'abord sur TikTok en cas d'état incertain)">
              <RotateCcw className="size-3.5" /> Relancer
            </Button>
          )}
          {p.post_id && <span className="font-mono text-[11px] text-ink-500" title="Identifiant de la vidéo chez TikTok">vidéo {p.post_id}</span>}
          <button onClick={() => setOpen(!open)} className="p-1 text-ink-500 hover:text-ink-100" aria-label="Journal">
            <ChevronDown className={`size-4 transition-transform ${open ? "rotate-180" : ""}`} />
          </button>
        </div>
      </div>
      {open && (
        <div className="space-y-2 border-t border-ink-800 p-3 text-xs">
          {p.caption && <p className="whitespace-pre-wrap text-ink-300"><span className="font-semibold text-ink-100">Légende : </span>{p.caption}</p>}
          {p.publish_id && <p className="font-mono text-ink-500">publish_id : {p.publish_id}</p>}
          <ol className="space-y-1">
            {p.logs.map((l, i) => (
              <li key={i} className={l.level === "error" ? "text-rose-300" : l.level === "warn" ? "text-amber-200" : "text-ink-300"}>
                <span className="font-mono text-ink-500">{new Date(l.at).toLocaleString("fr-BE", { timeZone: "Europe/Brussels" })}</span> — {l.message}
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}

export function EditPublicationModal({ p, onClose, onSaved }: { p: Publication; onClose: () => void; onSaved: () => void }) {
  const [when, setWhen] = useState(p.scheduled_local);
  const [caption, setCaption] = useState(p.caption);
  const [error, setError] = useState<string | null>(null);
  async function save() {
    try {
      await api.updatePublication(p.id, { when, caption });
      onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <Modal title={`Modifier la publication de ${p.clip.name}`} onClose={onClose}>
      <div className="space-y-4">
        <div>
          <Label hint="Heure de Bruxelles">Date et heure</Label>
          <input type="datetime-local" className={inputCls} value={when} onChange={(e) => setWhen(e.target.value)} />
        </div>
        {p.mode === "direct" && (
          <div>
            <Label hint={`${caption.length} / 2200`}>Légende</Label>
            <textarea className={`${inputCls} min-h-24`} maxLength={2200} value={caption} onChange={(e) => setCaption(e.target.value)} />
          </div>
        )}
        {error && <Alert>{error}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Annuler</Button>
          <Button onClick={save}>Enregistrer</Button>
        </div>
      </div>
    </Modal>
  );
}
