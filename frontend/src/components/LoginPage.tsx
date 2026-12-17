import { useState, type FormEvent } from "react";
import { api } from "../api";

export function LoginPage() {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api.login(String(f.get("username")).trim(), String(f.get("password")));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="login">
      <form className="login__card" onSubmit={submit}>
        <div className="brand brand--large">
          <svg viewBox="0 0 24 24" aria-hidden="true" className="brand__mark">
            <path d="M12 2 L19 21 L12 16.5 L5 21 Z" />
          </svg>
          <span>Filo İzleme</span>
        </div>
        <p className="login__lead">Filoyu izlemek ve görev atamak için giriş yap.</p>

        <label>
          Kullanıcı adı
          <input name="username" autoComplete="username" required autoFocus spellCheck={false} />
        </label>
        <label>
          Parola
          <input name="password" type="password" autoComplete="current-password" required />
        </label>

        {error && (
          <p className="notice notice--error" role="alert">
            {error}
          </p>
        )}

        <button className="btn btn--primary btn--block" disabled={busy}>
          {busy ? "Giriş yapılıyor…" : "Giriş yap"}
        </button>

        <details className="login__demo">
          <summary>Demo hesapları</summary>
          <p>
            Operatör: <code>operator</code> / <code>operator123</code>
            <br />
            İzleyici: <code>izleyici</code> / <code>izleyici123</code>
          </p>
          <p className="muted">İzleyici haritayı ve kamerayı görür, görev gönderemez.</p>
        </details>
      </form>
    </main>
  );
}
