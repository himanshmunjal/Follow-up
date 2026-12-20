"use client";
import { useState } from "react";
import { api, ApiError } from "../../shared";
export default function Invite() {
  const [message, set] = useState(""),
    [busy, setBusy] = useState(false),
    [details, setDetails] = useState({ name: "", email: "" }),
    [code, setCode] = useState(""),
    [sent, setSent] = useState(false);
  async function run(fn: () => Promise<void>) {
    setBusy(true);
    set("");
    try {
      await fn();
    } catch (e) {
      set(
        e instanceof ApiError && e.status !== 410
          ? e.message
          : e instanceof ApiError
            ? "Link expired or already opened. Resume in the original browser or contact the recruiter."
            : "Could not connect. Check your internet and try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  const token = () => location.pathname.split("/").pop();
  async function request() {
    const { code: needed } = await api("identify", {
      token: token(),
      ...details,
    });
    if (!needed) return open();
    setCode("");
    setSent(true);
  }
  async function open() {
    await api("redeem", {
      token: token(),
      ...details,
      confirm: true,
      ...(code ? { code } : {}),
    });
    location.replace("/room");
  }
  return (
    <article>
      <small>Private invitation</small>
      <h1>Technical interview</h1>
      {sent ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run(open);
          }}
        >
          <p>
            We sent a 6-digit code to {details.email}. It works for 10 minutes.
            Check your spam folder if you cannot see it.
          </p>
          <label>
            Code
            <input
              name="code"
              required
              autoFocus
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="[0-9]{6}"
              title="Enter the 6 digits from the email"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.trim())}
            />
          </label>
          <div className="row">
            <button disabled={busy}>Open interview →</button>
            <button
              type="button"
              className="soft"
              disabled={busy}
              onClick={() => run(request)}
            >
              Send a new code
            </button>
            <button
              type="button"
              className="soft"
              disabled={busy}
              onClick={() => {
                setSent(false);
                setCode("");
                set("");
              }}
            >
              Change details
            </button>
          </div>
        </form>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run(request);
          }}
        >
          <p>
            This invitation is for one person. Enter your details to open it in
            the browser you plan to use. You can review everything before
            consenting, and the microphone stays off.
          </p>
          <label>
            Full name
            <input
              name="name"
              required
              maxLength={120}
              autoComplete="name"
              value={details.name}
              onChange={(e) => setDetails({ ...details, name: e.target.value })}
            />
          </label>
          <label>
            Email address you were invited with
            <input
              name="email"
              type="email"
              required
              maxLength={254}
              autoComplete="email"
              value={details.email}
              onChange={(e) =>
                setDetails({ ...details, email: e.target.value })
              }
            />
          </label>
          <p>
            <input
              id="confirm"
              type="checkbox"
              required
              style={{ width: "auto" }}
            />{" "}
            <label htmlFor="confirm" style={{ display: "inline" }}>
              I am the invited candidate and will take this interview myself.
            </label>
          </p>
          <p>
            Your name and email are shown to the recruiter and deleted with the
            interview record.
          </p>
          <div className="row">
            <button disabled={busy}>{busy ? "Checking…" : "Continue →"}</button>
            <a href="/room">Already opened it here? Resume</a>
          </div>
        </form>
      )}
      {message && <aside role="alert">{message}</aside>}
    </article>
  );
}
