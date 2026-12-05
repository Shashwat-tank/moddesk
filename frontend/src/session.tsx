import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, tokenStore, type Me, type Thresholds } from "./api";

interface Session {
  me: Me | null;
  thresholds: Thresholds;
  modelVersion: string;
  pending: number;
  signIn: (me: Me) => void;
  signOut: () => void;
  refresh: () => void;
}

const Ctx = createContext<Session | null>(null);
const FALLBACK: Thresholds = { review: 0.5, auto_remove: 0.95 };

export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);
  const [thresholds, setThresholds] = useState<Thresholds>(FALLBACK);
  const [modelVersion, setModelVersion] = useState("");
  const [pending, setPending] = useState(0);

  const refresh = useCallback(() => {
    api.modelStatus().then((s) => { setThresholds(s.thresholds); setModelVersion(s.active_version); }).catch(() => {});
    api.queueStats().then((s) => setPending(s.pending)).catch(() => {});
  }, []);

  useEffect(() => {
    if (!tokenStore.get()) { setReady(true); return; }
    api.me().then(setMe).catch(() => tokenStore.clear()).finally(() => setReady(true));
  }, []);

  useEffect(() => {
    const onOut = () => setMe(null);
    window.addEventListener("moddesk:signed-out", onOut);
    return () => window.removeEventListener("moddesk:signed-out", onOut);
  }, []);

  useEffect(() => {
    if (!me) return;
    refresh();
    const id = window.setInterval(refresh, 10_000);
    return () => window.clearInterval(id);
  }, [me, refresh]);

  const signIn = (m: Me) => { if (m.token) tokenStore.set(m.token); setMe(m); };
  const signOut = () => { tokenStore.clear(); setMe(null); };

  if (!ready) return null;
  return <Ctx.Provider value={{ me, thresholds, modelVersion, pending, signIn, signOut, refresh }}>{children}</Ctx.Provider>;
}

export function useSession() {
  const s = useContext(Ctx);
  if (!s) throw new Error("useSession outside SessionProvider");
  return s;
}
