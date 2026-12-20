"use client";
import { useEffect, useRef, useState } from "react";
import type { Room } from "livekit-client";
import { measure } from "../audio";
import { api } from "../shared";
import { navigate, usePath } from "../routing";
export default function RoomPage() {
  const [s, S] = useState<any>(),
    [error, X] = useState(""),
    [busy, B] = useState(false),
    [muted, M] = useState(false),
    [state, A] = useState("Offline"),
    [tested, T] = useState(false),
    [lost, setLost] = useState(""),
    [captions, setCaptions] = useState(false),
    [late, setLate] = useState(false),
    [away, setAway] = useState({ count: 0, seconds: 0 });
  const alone = useRef(0),
    leaving = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const meter = useRef<ReturnType<typeof measure> | null>(null);
  const room = useRef<Room | null>(null),
    stopped = useRef(false),
    opened = useRef(false);
  async function refresh() {
    const next = await api("me");
    S(next);
    return next;
  }
  async function act(action: string, text = "", seq = s?.seq ?? 0) {
    B(true);
    X("");
    try {
      await api("action", { action, text, seq });
      await refresh();
      return true;
    } catch (e) {
      X(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      B(false);
    }
  }
  function disconnect() {
    stopped.current = true;
    clearTimeout(leaving.current);
    leaving.current = undefined;
    meter.current?.close();
    meter.current = null;
    room.current?.localParticipant.audioTrackPublications.forEach((p) =>
      p.track?.stop(),
    );
    room.current?.disconnect();
    room.current = null;
  }
  // The interviewer says goodbye after capture ends. Stop the microphone first.
  function windDown() {
    if (leaving.current) return;
    room.current?.localParticipant.audioTrackPublications.forEach((p) =>
      p.track?.stop(),
    );
    room.current?.localParticipant.setMicrophoneEnabled(false).catch(() => {});
    leaving.current = setTimeout(disconnect, 16000);
  }
  // Ask for a replacement when the interviewer drops out, e.g. during a deploy.
  async function findAgent(status: string) {
    if (!room.current || room.current.state !== "connected") return;
    if (room.current.remoteParticipants.size) {
      alone.current = 0;
      return;
    }
    const now = Date.now();
    alone.current ||= now;
    // Allow a new worker time to start before asking for another.
    if (now - alone.current < (status === "Joining" ? 20000 : 4000)) return;
    A("Calling the interviewer");
    if (status === "Joining") setLate(true);
    alone.current = now;
    await api("agent", {}).catch(() => {});
  }
  useEffect(() => {
    const poll = async () => {
      try {
        const v = await refresh();
        // A page that opens on a running interview was reloaded or reopened.
        if (!opened.current && v.status === "Active")
          api("signal", { kind: "reload" }).catch(() => {});
        opened.current = true;
        if (v.status === "Active" && !v.voice)
          await api("action", { action: "beat" });
        if (["Joining", "Active"].includes(v.status)) await findAgent(v.status);
        else if (room.current) windDown();
        setLost("");
      } catch (e) {
        const expired = (e as { status?: number }).status === 401;
        if (expired) disconnect();
        setLost(
          expired
            ? "This browser has no active invitation. Open your invitation link, or ask the recruiter for a new one."
            : "Connection lost. Retrying. Your saved answers are safe.",
        );
      }
    };
    poll();
    const id = setInterval(poll, 2000);
    return () => {
      clearInterval(id);
      disconnect();
    };
  }, []);
  // A URL can describe a room state but cannot grant consent or advance it.
  const path = usePath();
  useEffect(() => {
    if (!s?.status) return;
    const stage =
      s.status === "Invited"
        ? "consent"
        : s.status === "Consented"
          ? "setup"
          : ["Joining", "Active"].includes(s.status)
            ? "interview"
            : s.status === "Closing"
              ? "review"
              : "complete";
    navigate("/room/" + stage, true);
  }, [s?.status, path]);
  const active = s?.status === "Active";
  useEffect(() => {
    if (!active) return;
    let left = 0;
    // Browsers cannot block switching, so record it and tell the candidate.
    const back = () => {
      const ms = left ? Math.round(performance.now() - left) : 0;
      left = 0;
      if (ms < 1000) return; // Ignore a brief loss of focus.
      setAway((v) => ({
        count: v.count + 1,
        seconds: Math.round(ms / 1000),
      }));
      api("signal", { kind: "hidden", ms }).catch(() => {});
    };
    const change = () => {
      if (document.hidden || !document.hasFocus()) left ||= performance.now();
      else back();
    };
    change();
    document.addEventListener("visibilitychange", change);
    window.addEventListener("blur", change);
    window.addEventListener("focus", change);
    return () => {
      document.removeEventListener("visibilitychange", change);
      window.removeEventListener("blur", change);
      window.removeEventListener("focus", change);
      back();
    };
  }, [active]);
  async function join() {
    stopped.current = false;
    alone.current = 0;
    X("");
    B(true);
    for (let i = 0; i < 4 && !stopped.current; i++) {
      try {
        A("Connecting");
        meter.current?.close();
        meter.current = measure((kind, ms) => {
          api("timing", { kind, ms: Math.round(ms) }).catch(() => {});
        });
        const { Room, RoomEvent, Track } = await import("livekit-client");
        const r = new Room();
        room.current = r;
        r.on(RoomEvent.TrackSubscribed, (t) => {
          if (t.kind === Track.Kind.Audio) {
            document.body.appendChild(t.attach());
            meter.current?.attach(t.mediaStreamTrack, false);
          }
        });
        r.on(RoomEvent.TrackUnsubscribed, (t) =>
          t.detach().forEach((el) => el.remove()),
        );
        r.on(RoomEvent.ActiveSpeakersChanged, (people) =>
          A(
            people.length
              ? people[0].isLocal
                ? "You are speaking"
                : "AI speaking"
              : "Listening",
          ),
        );
        r.on(RoomEvent.ParticipantConnected, () => A("Listening"));
        r.on(RoomEvent.Reconnecting, () => A("Reconnecting"));
        r.on(RoomEvent.Reconnected, () => A("Listening"));
        r.on(RoomEvent.Disconnected, () => {
          if (room.current === r) {
            meter.current?.close();
            meter.current = null;
            room.current = null;
            A("Offline");
          }
        });
        const { url, token } = await api("room", {});
        if (stopped.current) break;
        await r.connect(url, token);
        if (stopped.current) {
          await r.disconnect();
          break;
        }
        await r.startAudio();
        const pub = await r.localParticipant.setMicrophoneEnabled(!muted);
        if (pub?.track) meter.current?.attach(pub.track.mediaStreamTrack, true);
        A(r.remoteParticipants.size ? "Listening" : "Connecting");
        B(false);
        return;
      } catch {
        await room.current?.disconnect();
        await new Promise((resolve) => setTimeout(resolve, 500 * 2 ** i));
      }
    }
    meter.current?.close();
    meter.current = null;
    A("Offline");
    B(false);
    if (!stopped.current)
      X("Could not join. Check microphone permission and retry.");
  }
  const warning = (error || lost) && (
    <aside role="alert">{error || lost}</aside>
  );
  if (!s) return <article>{warning || "Checking invitation…"}</article>;
  const live = ["Joining", "Active"].includes(s.status);
  return (
    <>
      <small>
        {s.voice ? "AI voice interview" : "Text rehearsal · no microphone"} ·
        English
      </small>
      <h1>{s.role}</h1>
      {warning}
      {s.status === "Invited" ? (
        <article>
          <h2>Before you start</h2>
          <p>
            An AI interviewer will ask {s.count}{" "}
            {s.count === 1 ? "question" : "questions"} plus optional follow-ups
            in up to {s.duration_minutes} minutes. A recruiter reviews your
            answers and makes the hiring decision.{" "}
            {s.personalized &&
              "The recruiter approved this interview for you. Gnani may have helped draft questions from your resume and the job description."}
          </p>
          <p>
            {s.voice
              ? "LiveKit carries audio. Gnani processes speech and the words you say."
              : "This rehearsal uses typed answers."}{" "}
            Processing details · {s.processors?.replace(/\.+$/, "")}. The app
            stores your name, email, reference, consent, transcript, timings, assessments and
            review for up to {s.retention_days}{" "}
            {s.retention_days === 1 ? "day" : "days"} from invitation. No audio
            is saved for replay. Flag transcription problems during the session
            for human follow-up.
          </p>
          <p>
            Please answer in your own words, without outside help. During the
            interview the app notes when you switch to another tab or window,
            when the page is reloaded, when captions are shown, when text is
            pasted and how long you take to start each answer. The recruiter
            sees these notes. They do not affect the proposed rating.
          </p>
          <p>For an alternative, contact {s.contact}.</p>
          <div className="row">
            <button disabled={busy} onClick={() => act("consent")}>
              I consent
            </button>
            <button
              disabled={busy}
              className="soft"
              onClick={() => act("decline")}
            >
              Decline
            </button>
          </div>
        </article>
      ) : s.status === "Consented" ? (
        <article>
          <h2>Ready when you are</h2>
          <p>
            You can interrupt, ask for a repeat, say “skip” to move on, or stop.
            Pauses to think are fine. Laptop speakers, earphones, a headset or
            an external microphone all work. Stay on this page until you finish,
            because switching tabs or windows is noted for the recruiter. If
            your connection drops, refresh in this browser to resume.
            Disconnections share 90 seconds of pause time.
          </p>
          {s.voice && (
            <button
              className="soft"
              onClick={async () => {
                try {
                  const stream = await navigator.mediaDevices.getUserMedia({
                    audio: true,
                  });
                  stream.getTracks().forEach((t) => t.stop());
                  T(true);
                } catch {
                  X("Microphone access blocked.");
                }
              }}
            >
              {tested ? "Microphone available ✓" : "Check microphone"}
            </button>
          )}
          <button
            disabled={busy || (s.voice && !tested)}
            onClick={async () => {
              if ((await act("start")) && s.voice) await join();
            }}
          >
            Start interview →
          </button>
        </article>
      ) : live || s.status === "Closing" ? (
        <>
          {active && away.count > 0 && (
            <aside role="alert">
              <strong>Please stay on this page.</strong> You were away for{" "}
              {away.seconds}s. The recruiter will see this. Total so far:{" "}
              {away.count} {away.count === 1 ? "time" : "times"}.
            </aside>
          )}
          {s.status === "Closing" ? (
            <article>
              <h2>Check your transcript</h2>
              <p>
                Capture has ended. Flag any incorrect answers below before
                automatic submission in 15 seconds.
              </p>
              <button disabled={busy} onClick={() => act("finish")}>
                Finish now
              </button>
            </article>
          ) : (
            <article>
              <div className="row">
                <small>
                  {s.index == null
                    ? "Joining"
                    : "Question " + (s.index + 1) + " of " + s.count}
                </small>
                <strong>
                  {s.left != null
                    ? Math.floor(Math.ceil(s.left) / 60) +
                      ":" +
                      String(Math.ceil(s.left) % 60).padStart(2, "0") +
                      " remaining"
                    : ""}
                </strong>
                <span className="tag">
                  {s.pending ? "Processing" : s.voice ? state : "Text mode"}
                </span>
              </div>
              {!s.prompted ? (
                <>
                  <h2>Waiting for the interviewer…</h2>
                  {late && (
                    <p role="status">
                      This is taking longer than usual. We are calling the
                      interviewer again. Your time has not started. If this
                      continues, contact {s.contact}.
                    </p>
                  )}
                </>
              ) : s.prompt && (!s.voice || captions) ? (
                <>
                  <h2>{s.prompt}</h2>
                  {s.ask && !s.prompt.includes(s.ask) && (
                    <p>Question · {s.ask}</p>
                  )}
                </>
              ) : (
                <>
                  <h2>Listen to the interviewer</h2>
                  <p>
                    Answer out loud. Say “repeat” to hear the question again.
                  </p>
                </>
              )}
              {!s.voice && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    const f = e.currentTarget;
                    act("answer", String(new FormData(f).get("answer")));
                    f.reset();
                  }}
                >
                  <textarea
                    name="answer"
                    required
                    maxLength={6000}
                    placeholder="Type your answer"
                    onPaste={() =>
                      api("signal", { kind: "paste" }).catch(() => {})
                    }
                  />
                  <button disabled={busy || s.pending}>Send answer</button>
                </form>
              )}
              <div className="row">
                {s.voice &&
                  (state === "Offline" ? (
                    <button disabled={busy} onClick={join}>
                      Resume audio
                    </button>
                  ) : (
                    <button
                      onClick={async () => {
                        await room.current?.localParticipant.setMicrophoneEnabled(
                          muted,
                        );
                        M(!muted);
                      }}
                    >
                      {muted ? "Unmute" : "Mute"}
                    </button>
                  ))}
                {s.voice && (
                  <button
                    className="soft"
                    aria-pressed={captions}
                    disabled={!s.prompted}
                    onClick={async () => {
                      if (captions) return setCaptions(false);
                      try {
                        await api("signal", { kind: "captions" });
                        await refresh();
                        setCaptions(true);
                      } catch (e) {
                        X(String(e));
                      }
                    }}
                  >
                    {captions ? "Hide captions" : "Show captions"}
                  </button>
                )}
                <button
                  className="soft"
                  disabled={busy || s.pending || !s.seq}
                  onClick={() => act("repeat")}
                >
                  Repeat
                </button>
                <button
                  className="danger"
                  onClick={() => {
                    disconnect();
                    act("stop");
                  }}
                >
                  Stop interview
                </button>
              </div>
            </article>
          )}
          {s.answers.map((t: any) => (
            <article key={t.id}>
              <p>{t.text}</p>
              <button
                className="soft"
                disabled={busy || t.quality === "disputed"}
                onClick={() => act("dispute", "", t.id)}
              >
                {t.quality === "disputed"
                  ? "Flagged for review"
                  : "Report transcript issue"}
              </button>
            </article>
          ))}
        </>
      ) : (
        <article>
          <h2>{s.end || s.status}</h2>
          <p>The session has ended. For human follow-up contact {s.contact}.</p>
        </article>
      )}
    </>
  );
}
