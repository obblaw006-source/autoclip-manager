import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { ArrowLeft, CheckCircle2, Clock, Film, Loader2, Pencil, Play, RotateCcw, Trash2, X, XCircle } from "lucide-react";
import type { Clip, Folder, Settings } from "../api";
import { api, fmtBytes, fmtDuration, fmtTimecode } from "../api";
import SettingsForm from "../components/SettingsForm";
import { Button, Card, ProgressBar, StatusBadge, folderLabel, inputCls } from "../components/ui";

export default function FolderView() {
  const { id } = useParams();
  const folderId = Number(id);
  const navigate = useNavigate();
  const [folder, setFolder] = useState<Folder | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState<Clip | null>(null);
  const [reprocess, setReprocess] = useState<Settings | null>(null);

  const load = useCallback(async () => {
    try {
      setFolder(await api.folder(folderId));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [folderId]);

  useEffect(() => {
    load();
  }, [load]);

  // Rafraîchit pendant le découpage
  const busy = folder?.status === "queued" || folder?.status === "processing";
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [busy, load]);

  async function remove() {
    if (!folder || !confirm(`Supprimer « ${folder.name} » et ses ${folder.clip_count} clips ? C'est définitif.`)) return;
    try {
      await api.deleteFolder(folder.id);
      navigate("/dossiers");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function startReprocess() {
    if (!folder || !reprocess) return;
    try {
      setFolder(await api.process(folder.id, reprocess));
      setReprocess(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (error && !folder) return <p className="text-rose-300">{error}</p>;
  if (!folder) return <Loader2 className="size-6 animate-spin text-ink-500" />;

  return (
    <div className="animate-rise mx-auto max-w-6xl space-y-6">
      <Link to="/dossiers" className="inline-flex items-center gap-1.5 text-sm text-ink-500 hover:text-ink-100">
        <ArrowLeft className="size-4" /> Mes dossiers
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="font-mono text-xs font-medium tracking-widest text-volt-400">{folderLabel(folder.number)}</div>
          <h1 className="mt-1 truncate text-2xl font-extrabold tracking-tight">{folder.name}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-ink-500">
            <StatusBadge status={folder.status} />
            <span className="inline-flex items-center gap-1.5"><Film className="size-4" /> {folder.clip_count} clips</span>
            <span className="inline-flex items-center gap-1.5"><Clock className="size-4" /> {fmtDuration(folder.total_duration_ms)}</span>
          </div>
        </div>
        <div className="flex gap-2">
          {!busy && folder.source_meta && (
            <Button variant="ghost" onClick={() => setReprocess(reprocess ? null : folder.settings)}>
              <RotateCcw className="size-4" /> Redécouper
            </Button>
          )}
          <Button variant="danger" onClick={remove} disabled={busy}>
            <Trash2 className="size-4" /> Supprimer
          </Button>
        </div>
      </div>

      {error && <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-200">{error}</div>}

      {busy && (
        <Card className="space-y-3 p-5">
          <div className="flex items-center justify-between text-sm">
            <span className="inline-flex items-center gap-2 font-semibold">
              <Loader2 className="size-4 animate-spin text-volt-400" />
              {folder.status === "queued" ? "En attente du worker…" : folder.progress < 0.85 ? "Découpage en cours…" : "Contrôle qualité…"}
            </span>
            <span className="font-mono text-ink-300">{Math.round(folder.progress * 100)} %</span>
          </div>
          <ProgressBar value={folder.progress} />
          <p className="text-xs text-ink-500">Tu peux quitter cette page : le découpage continue en arrière-plan.</p>
        </Card>
      )}

      {folder.error && !busy && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
          <div className="font-semibold">Le découpage n'a pas abouti</div>
          <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap font-mono text-xs opacity-80">{folder.error}</pre>
        </div>
      )}

      {reprocess && (
        <Card className="space-y-5 p-5">
          <div className="font-bold">Redécouper avec d'autres paramètres</div>
          <p className="text-sm text-ink-500">Les clips actuels seront remplacés une fois le nouveau découpage validé.</p>
          <SettingsForm folder={folder} settings={reprocess} onChange={setReprocess} onFolderChange={setFolder} />
          <div className="flex justify-end gap-2 border-t border-ink-800 pt-5">
            <Button variant="ghost" onClick={() => setReprocess(null)}>Annuler</Button>
            <Button onClick={startReprocess}><Play className="size-4" /> Lancer</Button>
          </div>
        </Card>
      )}

      {folder.qc_report && !busy && (
        <Card>
          <div className="flex items-center justify-between border-b border-ink-800 px-5 py-3.5">
            <h2 className="font-bold">Contrôle qualité</h2>
            <span className={`text-sm font-semibold ${folder.qc_report.passed ? "text-emerald-300" : "text-rose-300"}`}>
              {folder.qc_report.passed ? "Toutes les vérifications sont réussies" : "Échec"}
            </span>
          </div>
          <ul className="grid gap-x-6 px-5 py-3 sm:grid-cols-2">
            {folder.qc_report.checks.map((c) => (
              <li key={c.name} className="flex items-start gap-2.5 py-1.5">
                {c.ok ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-400" /> : <XCircle className="mt-0.5 size-4 shrink-0 text-rose-400" />}
                <div className="min-w-0 text-sm">
                  <span className="font-semibold">{c.name}</span>
                  <span className="text-ink-500"> — {c.detail}</span>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {folder.clips.length > 0 && (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {folder.clips.map((c) => (
            <ClipCard key={c.id} clip={c} onPlay={() => setPlaying(c)} onRenamed={load} />
          ))}
        </div>
      )}

      {playing && <PlayerModal clip={playing} onClose={() => setPlaying(null)} />}
    </div>
  );
}

function ClipCard({ clip, onPlay, onRenamed }: { clip: Clip; onPlay: () => void; onRenamed: () => void }) {
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(clip.name);
  const vertical = clip.height > clip.width;

  async function save() {
    setEditing(false);
    if (name.trim() && name !== clip.name) {
      await api.updateClip(clip.id, { name: name.trim() });
      onRenamed();
    }
  }

  return (
    <div className="group overflow-hidden rounded-xl border border-ink-800 bg-ink-900 transition-colors hover:border-ink-700">
      <button onClick={onPlay} className={`relative block w-full overflow-hidden bg-black ${vertical ? "aspect-[9/16]" : clip.width === clip.height ? "aspect-square" : "aspect-video"}`}>
        {clip.thumb_url && <img src={clip.thumb_url} alt="" className="size-full object-contain transition-transform duration-300 group-hover:scale-[1.03]" />}
        <span className="absolute inset-0 grid place-items-center bg-black/0 transition-colors group-hover:bg-black/40">
          <Play className="size-10 fill-white text-white opacity-0 transition-opacity group-hover:opacity-100" />
        </span>
        <span className="absolute left-2 top-2 rounded bg-black/70 px-1.5 py-0.5 font-mono text-[11px] font-medium">
          {String(clip.position).padStart(3, "0")}
        </span>
        <span className="absolute bottom-2 right-2 rounded bg-black/70 px-1.5 py-0.5 font-mono text-[11px]">
          {fmtDuration(clip.duration_ms)}
        </span>
      </button>
      <div className="space-y-1 p-3">
        {editing ? (
          <input
            autoFocus
            className={`${inputCls} py-1.5`}
            value={name}
            onChange={(e) => setName(e.target.value)}
            onBlur={save}
            onKeyDown={(e) => e.key === "Enter" && save()}
          />
        ) : (
          <button onClick={() => setEditing(true)} className="flex w-full items-center gap-1.5 text-left text-sm font-semibold">
            <span className="truncate">{clip.name}</span>
            <Pencil className="size-3 shrink-0 text-ink-500 opacity-0 group-hover:opacity-100" />
          </button>
        )}
        <div className="font-mono text-[11px] text-ink-500">
          {fmtTimecode(clip.start_ms)} → {fmtTimecode(clip.end_ms)}
        </div>
      </div>
    </div>
  );
}

function PlayerModal({ clip, onClose }: { clip: Clip; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/80 p-4 backdrop-blur-sm" onClick={onClose}>
      <div className="animate-rise w-full max-w-3xl" onClick={(e) => e.stopPropagation()}>
        <div className="mb-2 flex items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="truncate font-semibold">{clip.name}</div>
            <div className="font-mono text-xs text-ink-500">
              {fmtTimecode(clip.start_ms)} → {fmtTimecode(clip.end_ms)} · {clip.width}×{clip.height} · {fmtBytes(clip.size_bytes)}
            </div>
          </div>
          <button onClick={onClose} aria-label="Fermer"><X className="size-6 text-ink-300" /></button>
        </div>
        <video src={clip.video_url} controls autoPlay className="max-h-[80vh] w-full rounded-lg bg-black" />
      </div>
    </div>
  );
}
