import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { TextField } from "../components/form";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/overview";

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (submitting) return;
    setError(null);
    setSubmitting(true);
    try {
      await login(username, password);
      navigate(from, { replace: true });
    } catch (cause) {
      setError(
        cause instanceof ApiError
          ? `${cause.message} (code: ${cause.code})`
          : "Unexpected error while signing in. Is the backend running?",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-4">
      <section className="rounded-lg border border-zinc-200 bg-white p-6 shadow-sm">
        <h1 className="text-xl font-semibold tracking-tight text-zinc-900">Sign in</h1>
        <p className="mt-1 text-sm text-zinc-600">
          Changes require a signed-in operator. Reading data does not (local single-operator
          application, loopback only).
        </p>

        {error ? (
          <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {error}
          </div>
        ) : null}

        <form className="mt-4 space-y-3" onSubmit={handleSubmit}>
          <TextField
            id="login-username"
            label="Username"
            value={username}
            onChange={setUsername}
          />
          <label className="block text-sm font-medium text-zinc-700">
            Password
            <input
              id="login-password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              className="mt-1 block w-full rounded-md border border-zinc-300 px-3 py-2 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
            />
          </label>
          <button
            type="submit"
            disabled={submitting || username === "" || password === ""}
            className="w-full rounded-md bg-indigo-600 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </section>

      <p className="text-xs text-zinc-500">
        No account yet? The application is provisioned from the CLI:
        <code className="mx-1 rounded bg-zinc-200 px-1 py-0.5 font-mono text-[11px]">
          python scripts/create_operator.py --username you
        </code>
        (see docs/setup/setup.md). Until the first account exists, the app runs in bootstrap mode
        and changes do not require login.
      </p>
      <p className="text-xs text-zinc-500">
        <Link to="/overview" className="underline">
          Continue without signing in
        </Link>{" "}
        — reading stays open in this MVP.
      </p>
    </div>
  );
}
