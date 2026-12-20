import { useCallback, useEffect, useMemo, useState } from "react";
import { CalendarClock, Download, Loader2, Search } from "lucide-react";
import type { FolderSummary, LibStatus, LibraryClip } from "../api";
import { api, LIB_STATUS_LABEL } from "../api";
import { BulkScheduleModal, ClipCard } from "../components/clips";
import { Alert, Button, Chip, PageTitle, ProgressBar, inputCls } from "../components/ui";

const FILTERS: (LibStatus | "")[] = ["", "ready", "scheduled", "publishing", "published", "failed", "processing"];

export default function Clips() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<LibStatus | "">("");
  const [folderId, setFolderId] = useState<number | null>(null);
  const [folders, setFolders] = useState<FolderSummary[]>([]);
  const [data, setData] = useState<Awaited<ReturnType<typeof api.library>> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [bulk, setBulk] = useState(false);
  const [zipping, setZipping] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.library({ q, status: status === "processing" ? "" : status, folder_id: folderId }));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [q, status, folderId]);

  useEffect(() => {
    const t = setTimeout(load, 250);
    return () => clearTimeout(t);
  }, [load]);
  useEffect(() => {
    api.folders().then(setFolders).catch(() => {});
  }, []);
  // rafraîchit pendant un découpage ou un envoi
  const live = !!data && (data.processing_folders.length > 0 || data.clips.some((c) => c.status === "publishing"));
  useEffect(() => {
    if (!live) return;
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [live, load]);

  const clips: LibraryClip[] = useMemo(() => (status === "processing" ? [] : data?.clips ?? []), [data, status]);
  const chosen = clips.filter((c) => selected.has(c.id));
  const toggle = (id: number, v: boolean) =>
    setSelected((s) => {
      const n = new Set(s);
      if (v) n.add(id);
      else n.delete(id);
      return n;
    });

  async function downloadZip(ids: number[]) {
    setZipping(true);
    try {
      const res = await fetch("/api/clips/zip", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ clip_ids: ids }),
      });
      if (!res.ok) throw new Error(`Erreur ${res.status}`);
      const blob = await res.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "clips-autoclip.zip";
      a.click();
      URL.revokeObjectURL(a.href);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setZipping(false);
    }
  }

  return (
    <div className="animate-rise mx-auto max-w-7xl space-y-5">
      <PageTitle title="Mes clips" subtitle={data ? `${data.clips.length} clip(s)` : undefined}>
        {chosen.length > 0 && (
          <>
            <Button onClick={() => setBulk(true)}><CalendarClock className="size-4" /> Planifier ({chosen.length})</Button>
            <Button variant="ghost" onClick={() => downloadZip(chosen.map((c) => c.id))} disabled={zipping}>
              {zipping ? <Loader2 className="size-4 animate-spin" /> : <Download className="size-4" />} ZIP ({chosen.length})
            </Button>
            <Button variant="ghost" onClick={() => setSelected(new Set())}>Désélectionner</Button>
          </>
        )}
        {chosen.length === 0 && clips.length > 0 && (
          <>
            <Button variant="ghost" onClick={() => setSelected(new Set(clips.map((c) => c.id)))}>Tout sélectionner</Button>
            <Button variant="ghost" onClick={() => downloadZip(clips.map((c) => c.id))} disabled={zipping}>
              {zipping ? <Loader2 className="size-4 animate-spin" /> : <Download className="size-4" />} ZIP de tous les clips affichés
            </Button>
          </>
        )}
      </PageTitle>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative min-w-60 flex-1">
          <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-500" />
          <input className={`${inputCls} pl-9`} placeholder="Rechercher (nom, description, hashtag, dossier)…" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <select className={`${inputCls} w-auto`} value={folderId ?? ""} onChange={(e) => setFolderId(e.target.value ? Number(e.target.value) : null)}>
          <option value="">Tous les dossiers</option>
          {folders.map((f) => (
            <option key={f.id} value={f.id}>{f.name}</option>
          ))}
        </select>
      </div>
      <div className="flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <Chip key={f || "all"} active={status === f} onClick={() => setStatus(f)}>
            {f ? LIB_STATUS_LABEL[f] : "Tous"}
          </Chip>
        ))}
      </div>

      {error && <Alert>{error}</Alert>}
      {!data && !error && <Loader2 className="size-6 animate-spin text-ink-500" />}

      {data && (status === "" || status === "processing") && data.processing_folders.length > 0 && (
        <div className="space-y-2">
          {data.processing_folders.map((f) => (
            <div key={f.id} className="rounded-lg border border-ink-800 bg-ink-900 p-3">
              <div className="mb-2 flex justify-between text-sm">
                <span className="font-semibold">{f.name} — {LIB_STATUS_LABEL.processing}</span>
                <span className="font-mono text-ink-300">{Math.round(f.progress * 100)} %</span>
              </div>
              <ProgressBar value={f.progress} />
            </div>
          ))}
        </div>
      )}

      {data && clips.length === 0 && status !== "processing" && <p className="text-sm text-ink-500">Aucun clip ne correspond.</p>}

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
        {clips.map((c) => (
          <ClipCard key={c.id} clip={c} onChanged={load} showFolder selected={selected.has(c.id)} onSelect={(v) => toggle(c.id, v)} />
        ))}
      </div>

      {bulk && <BulkScheduleModal clips={chosen} onClose={() => setBulk(false)} onDone={() => { setSelected(new Set()); load(); }} />}
    </div>
  );
}
