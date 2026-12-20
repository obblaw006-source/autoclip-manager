import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Clock, Film, FolderOpen, Loader2, PlusCircle } from "lucide-react";
import type { FolderSummary } from "../api";
import { api, fmtDuration } from "../api";
import { ProgressBar, StatusBadge, folderLabel } from "../components/ui";

export default function Folders() {
  const [folders, setFolders] = useState<FolderSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    const load = () => api.folders().then(setFolders).catch((e) => setError(e.message));
    load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, []);

  const shown = folders?.filter((f) => f.name.toLowerCase().includes(query.toLowerCase()));

  return (
    <div className="animate-rise mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">Mes dossiers</h1>
          <p className="mt-1 text-sm text-ink-500">Un dossier par vidéo importée.</p>
        </div>
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Rechercher un projet…"
          className="w-full rounded-lg border border-ink-700 bg-ink-850 px-3 py-2 text-sm outline-none focus:border-volt-500 sm:w-64"
        />
      </div>

      {error && <p className="text-sm text-rose-300">{error}</p>}
      {!folders && !error && <Loader2 className="size-6 animate-spin text-ink-500" />}

      {folders?.length === 0 && (
        <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-ink-700 py-16 text-center">
          <FolderOpen className="size-10 text-ink-500" />
          <p className="text-ink-300">Aucun dossier pour l'instant.</p>
          <Link to="/nouveau" className="inline-flex items-center gap-2 rounded-lg bg-volt-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-volt-500">
            <PlusCircle className="size-4" /> Créer mon premier projet
          </Link>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {shown?.map((f) => (
          <Link
            key={f.id}
            to={`/dossiers/${f.id}`}
            className="group overflow-hidden rounded-xl border border-ink-800 bg-ink-900 transition-all hover:-translate-y-0.5 hover:border-volt-500/50"
          >
            <div className="relative aspect-video bg-ink-850">
              {f.cover_url ? (
                <img src={f.cover_url} alt="" className="size-full object-cover" />
              ) : (
                <div className="grid size-full place-items-center"><Film className="size-10 text-ink-700" /></div>
              )}
              <span className="absolute left-3 top-3 rounded bg-black/70 px-2 py-1 font-mono text-[11px] font-medium tracking-widest text-volt-300">
                {folderLabel(f.number)}
              </span>
            </div>
            <div className="space-y-2.5 p-4">
              <div className="flex items-start justify-between gap-2">
                <h2 className="truncate font-bold">{f.name}</h2>
                <StatusBadge status={f.status} />
              </div>
              {(f.status === "processing" || f.status === "queued") && <ProgressBar value={f.progress} />}
              <div className="flex gap-4 text-sm text-ink-500">
                <span className="inline-flex items-center gap-1.5"><Film className="size-4" /> {f.clip_count} clips</span>
                <span className="inline-flex items-center gap-1.5"><Clock className="size-4" /> {fmtDuration(f.total_duration_ms)}</span>
                <span>{f.published_count}/{f.clip_count} publiés</span>
              </div>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
