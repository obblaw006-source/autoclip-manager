import { useState } from "react";
import { useNavigate } from "react-router";
import { CheckCircle2, FileVideo, Link2, Loader2, Play, Upload } from "lucide-react";
import type { Folder, Settings } from "../api";
import { api, fmtBytes, fmtDuration, fpsValue, withDefaults } from "../api";
import SettingsForm from "../components/SettingsForm";
import { Button, Card, Chip, Label, ProgressBar, inputCls } from "../components/ui";

type YT = { title: string; author: string; thumbnail_url: string; studio_help: string };

export default function NewProject() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [source, setSource] = useState<"file" | "youtube">("file");
  const [ytUrl, setYtUrl] = useState("");
  const [yt, setYt] = useState<YT | null>(null);
  const [ytLoading, setYtLoading] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [drag, setDrag] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [folder, setFolder] = useState<Folder | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  async function lookupYoutube() {
    setError(null);
    setYtLoading(true);
    try {
      const data = await api.youtubeLookup(ytUrl);
      setYt(data);
      if (!name) setName(data.title);
    } catch (e) {
      setYt(null);
      setError((e as Error).message);
    } finally {
      setYtLoading(false);
    }
  }

  function pickFile(f: File | undefined) {
    if (!f) return;
    setFile(f);
    if (!name) setName(f.name.replace(/\.[^.]+$/, ""));
  }

  async function upload() {
    if (!file || !name.trim()) return;
    setError(null);
    setUploadProgress(0);
    try {
      const created =
        folder ?? (await api.createFolder({ name: name.trim(), source_url: source === "youtube" ? ytUrl : null }));
      setFolder(created);
      const uploaded = await api.uploadSource(created.id, file, setUploadProgress);
      setFolder(uploaded);
      setSettings(withDefaults(uploaded.settings));
    } catch (e) {
      setError((e as Error).message);
      setUploadProgress(null);
    }
  }

  async function start() {
    if (!folder || !settings) return;
    setStarting(true);
    setError(null);
    try {
      if (name.trim() && name.trim() !== folder.name) await api.updateFolder(folder.id, { name: name.trim() });
      await api.process(folder.id, settings);
      navigate(`/dossiers/${folder.id}`);
    } catch (e) {
      setError((e as Error).message);
      setStarting(false);
    }
  }

  const uploaded = folder?.status === "uploaded" && folder.source_meta;

  return (
    <div className="animate-rise mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">Importer une vidéo</h1>
        <p className="mt-1 text-sm text-ink-500">
          Importe une vidéo : elle sera découpée en entier, du début à la fin, dans l'ordre.
        </p>
      </div>

      {/* 1. Nom + source */}
      <Card className="space-y-5 p-5">
        <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-volt-400">
          <span className="grid size-5 place-items-center rounded-full bg-volt-600 text-[11px] text-white">1</span>
          La vidéo
        </div>

        <div>
          <Label>Nom du projet</Label>
          <input className={inputCls} value={name} maxLength={200} onChange={(e) => setName(e.target.value)} placeholder="Ex. Podcast épisode 12" />
        </div>

        {!uploaded && (
          <>
            <div className="flex flex-wrap gap-2">
              <Chip active={source === "file"} onClick={() => setSource("file")}>
                <span className="inline-flex items-center gap-2"><FileVideo className="size-4" /> Fichier de mon ordinateur</span>
              </Chip>
              <Chip active={source === "youtube"} onClick={() => setSource("youtube")}>
                <span className="inline-flex items-center gap-2"><Link2 className="size-4" /> Lien YouTube</span>
              </Chip>
            </div>

            {source === "youtube" && (
              <div className="space-y-3">
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input className={inputCls} value={ytUrl} onChange={(e) => setYtUrl(e.target.value)} placeholder="https://www.youtube.com/watch?v=…" />
                  <Button variant="ghost" onClick={lookupYoutube} disabled={!ytUrl || ytLoading}>
                    {ytLoading && <Loader2 className="size-4 animate-spin" />} Vérifier le lien
                  </Button>
                </div>
                {yt && (
                  <div className="flex gap-3 rounded-lg border border-ink-700 bg-ink-850 p-3">
                    <img src={yt.thumbnail_url} alt="" className="h-16 w-28 shrink-0 rounded object-cover" />
                    <div className="min-w-0 text-sm">
                      <div className="truncate font-semibold">{yt.title}</div>
                      <div className="text-ink-500">{yt.author}</div>
                    </div>
                  </div>
                )}
                <div className="rounded-lg bg-sky-500/10 p-3 text-sm text-sky-100">
                  <strong>Pourquoi un fichier est nécessaire :</strong> YouTube interdit aux outils tiers de télécharger ses
                  vidéos. Si c'est ta vidéo, télécharge l'original depuis{" "}
                  <strong>YouTube Studio → Contenu → ⋮ → Télécharger</strong>, puis dépose le fichier ci-dessous.{" "}
                  <a className="underline" href="https://support.google.com/youtube/answer/56100" target="_blank" rel="noreferrer">
                    Aide YouTube
                  </a>
                </div>
              </div>
            )}

            <label
              onDragOver={(e) => {
                e.preventDefault();
                setDrag(true);
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDrag(false);
                pickFile(e.dataTransfer.files[0]);
              }}
              className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors ${
                drag ? "border-volt-400 bg-volt-600/10" : "border-ink-700 hover:border-ink-500"
              }`}
            >
              <Upload className="size-8 text-volt-400" />
              {file ? (
                <div>
                  <div className="font-semibold">{file.name}</div>
                  <div className="text-sm text-ink-500">{fmtBytes(file.size)}</div>
                </div>
              ) : (
                <div>
                  <div className="font-semibold">Glisse ta vidéo ici ou clique pour choisir</div>
                  <div className="text-sm text-ink-500">MP4, MOV, MKV, WEBM… jusqu'à 50 Go</div>
                </div>
              )}
              <input type="file" accept="video/*,.mkv" className="hidden" onChange={(e) => pickFile(e.target.files?.[0])} />
            </label>

            {uploadProgress !== null ? (
              <div className="space-y-2">
                <ProgressBar value={uploadProgress} />
                <div className="text-sm text-ink-300">
                  {uploadProgress < 1 ? `Envoi… ${Math.round(uploadProgress * 100)} %` : "Analyse de la vidéo…"}
                </div>
              </div>
            ) : (
              <Button onClick={upload} disabled={!file || !name.trim()}>
                <Upload className="size-4" /> Importer la vidéo
              </Button>
            )}
          </>
        )}

        {uploaded && folder.source_meta && (
          <div className="flex items-start gap-3 rounded-lg bg-emerald-500/10 p-3 text-sm">
            <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-emerald-400" />
            <div>
              <div className="font-semibold text-emerald-200">{folder.source_filename} importée</div>
              <div className="text-ink-300">
                {fmtDuration(folder.source_meta.duration_s * 1000)} · {folder.source_meta.width}×{folder.source_meta.height} ·{" "}
                {fpsValue(folder.source_meta.fps).toFixed(2)} im/s · {fmtBytes(folder.source_meta.size_bytes)}
                {!folder.source_meta.has_audio && " · sans son"}
              </div>
            </div>
          </div>
        )}
      </Card>

      {/* 2. Paramètres */}
      {uploaded && settings && (
        <Card className="space-y-5 p-5">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-volt-400">
            <span className="grid size-5 place-items-center rounded-full bg-volt-600 text-[11px] text-white">2</span>
            Paramètres de découpage
          </div>
          <SettingsForm folder={folder} settings={settings} onChange={setSettings} onFolderChange={setFolder} />
          <div className="flex justify-end border-t border-ink-800 pt-5">
            <Button onClick={start} disabled={starting}>
              {starting ? <Loader2 className="size-4 animate-spin" /> : <Play className="size-4" />}
              Lancer le découpage
            </Button>
          </div>
        </Card>
      )}

      {error && <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-200">{error}</div>}
    </div>
  );
}
