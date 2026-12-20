import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { KeyRound, Loader2, Scissors } from "lucide-react";
import type { Me } from "../api";
import { api } from "../api";
import { Alert, Button, inputCls } from "./ui";

/** Affiche l'écran de connexion tant que l'utilisateur n'est pas connecté à AutoClip. */
export default function AuthGate({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  const check = useCallback(async () => {
    try {
      setMe(await api.me());
      setError(null);
    } catch (e) {
      setError(`AutoClip ne répond pas encore (${(e as Error).message}). Nouvel essai…`);
      setTimeout(check, 3000);
    }
  }, []);

  useEffect(() => {
    check();
    const onLost = () => setMe((m) => (m ? { ...m, authenticated: false } : m));
    window.addEventListener("autoclip:unauthorized", onLost);
    return () => window.removeEventListener("autoclip:unauthorized", onLost);
  }, [check]);

  if (me?.authenticated) return <>{children}</>;
  return (
    <div className="grid min-h-full place-items-center p-4">
      <div className="animate-rise w-full max-w-sm">
        <div className="mb-6 flex items-center justify-center gap-2.5">
          <div className="grid size-10 place-items-center rounded-lg bg-volt-600 shadow-[0_0_24px_-4px] shadow-volt-500">
            <Scissors className="size-5 text-white" />
          </div>
          <div className="text-xl font-extrabold tracking-tight">AutoClip Manager</div>
        </div>
        {error && <Alert kind="warn">{error}</Alert>}
        {!me && !error && <Loader2 className="mx-auto size-6 animate-spin text-ink-500" />}
        {me && <LoginForm me={me} onDone={check} />}
      </div>
    </div>
  );
}

function LoginForm({ me, onDone }: { me: Me; onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const setup = me.needs_setup;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (setup && password.length < 8) return setError("8 caractères minimum.");
    if (setup && password !== confirm) return setError("Les deux mots de passe sont différents.");
    setBusy(true);
    try {
      await (setup ? api.setup(password) : api.login(password));
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4 rounded-xl border border-ink-800 bg-ink-900 p-6">
      <div className="flex items-center gap-2 font-bold">
        <KeyRound className="size-5 text-volt-400" />
        {setup ? "Crée ton mot de passe AutoClip" : "Connexion"}
      </div>
      {setup && (
        <p className="text-sm text-ink-500">
          Premier lancement : choisis un mot de passe pour protéger ton application (il n'a rien à voir avec TikTok).
        </p>
      )}
      <input
        type="password"
        autoFocus
        autoComplete={setup ? "new-password" : "current-password"}
        placeholder="Mot de passe"
        className={inputCls}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      {setup && (
        <input
          type="password"
          autoComplete="new-password"
          placeholder="Confirme le mot de passe"
          className={inputCls}
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
        />
      )}
      {error && <p className="text-sm text-rose-300">{error}</p>}
      <div className="flex justify-end">
        <Button type="submit" disabled={busy || !password}>
          {busy && <Loader2 className="size-4 animate-spin" />}
          {setup ? "Créer et entrer" : "Se connecter"}
        </Button>
      </div>
    </form>
  );
}
