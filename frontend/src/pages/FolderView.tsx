import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { AlertTriangle, ArrowLeft, CalendarClock, CheckCircle2, Clock, Download, Film, Loader2, Pause, Play, RotateCcw, Trash2, XCircle } from "lucide-react";
import type { Folder, Settings } from "../api";
import { api, fmtDuration, withDefaults } from "../api";
import { BulkScheduleModal, ClipCard } from "../components/clips";
import SettingsForm from "../components/SettingsForm";
import { Button, Card, ProgressBar, StatusBadge, Toggle, folderLabel } from "../components/ui";

export default function FolderView() {
  const { id } = useParams();
  const folderId = Number(id);
  const navigate = useNavigate();
  const [folder, setFolder] = useState<Folder | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [bulk, setBulk] = useState(false);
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
        <div className="flex flex-wrap gap-2">
          {folder.clips.length > 0 && (
            <>
              <Button onClick={() => setBulk(true)}><CalendarClock className="size-4" /> Planifier les clips</Button>
              <a href={`/api/folders/${folder.id}/download`} className="inline-flex items-center gap-2 rounded-lg border border-ink-700 bg-ink-850 px-4 py-2.5 text-sm font-semibold hover:border-volt-500">
                <Download className="size-4" /> ZIP
              </a>
            </>
          )}
          {!busy && folder.source_meta && (
            <Button variant="ghost" onClick={() => setReprocess(reprocess ? null : withDefaults(folder.settings))}>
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

      {folder.clips.length > 0 && (
        <Card className="p-4">
          <Toggle
            checked={folder.publishing_paused}
            onChange={async (v) => setFolder(await api.updateFolder(folder.id, { publishing_paused: v }))}
            label={<span className="inline-flex items-center gap-1.5"><Pause className="size-4" /> Mettre en pause les publications de ce dossier</span>}
            hint="Les clips programmés restent dans le calendrier mais ne partent pas tant que la pause est active."
          />
        </Card>
      )}

      {!!folder.qc_report?.warnings?.length && !busy && (
        <div className="space-y-1 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-sm text-amber-100">
          {folder.qc_report.warnings.map((w) => (
            <div key={w} className="flex gap-2"><AlertTriangle className="mt-0.5 size-4 shrink-0" /> {w}</div>
          ))}
        </div>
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
            <ClipCard key={c.id} clip={c} onChanged={load} />
          ))}
        </div>
      )}

      {bulk && <BulkScheduleModal clips={folder.clips} onClose={() => setBulk(false)} onDone={load} />}
    </div>
  );
}
