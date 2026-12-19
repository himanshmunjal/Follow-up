import { useSyncExternalStore } from "react";

// Every URL below also has a Next page, so a reload works without any
// in-memory navigation state. Keep drafts, invite links and reports out of history.
export type RecruiterRoute = {
  view: "home" | "login" | "list" | "builder" | "compare" | "bulk" | "report";
  role?: string;
  session?: string;
  audience?: "single" | "group";
  step?: number;
};

const roleId = /^(?:personal-)?[A-Za-z0-9_-]{32}$/;
const sessionId = /^[A-Za-z0-9_-]{32}$/;

export function recruiterRoute(path: string): RecruiterRoute | null {
  if (path === "/") return { view: "home" };
  if (path === "/login") return { view: "login" };
  if (path === "/interviews") return { view: "list" };
  if (!path.startsWith("/interviews/")) return null;
  const [, , id, page, leaf, extra] = path.split("/");
  if (extra !== undefined) return null;
  const step =
    leaf === undefined
      ? 0
      : leaf === "questions"
        ? 1
        : leaf === "review"
          ? 2
          : -1;
  if (id === "new") {
    if (page === undefined) return { view: "builder" };
    if ((page === "single" || page === "group") && step >= 0)
      return { view: "builder", audience: page, step };
    return null;
  }
  if (!roleId.test(id ?? "")) return null;
  if (page === "edit" && step >= 0) return { view: "builder", role: id, step };
  if (page === "reports" && leaf && sessionId.test(leaf))
    return { view: "report", role: id, session: leaf };
  if (leaf !== undefined) return null;
  if (page === undefined) return { view: "list", role: id };
  if (page === "compare" || page === "bulk") return { view: page, role: id };
  return null;
}

const change = "workspace:navigate";
const path = () => window.location.pathname;
function subscribe(callback: () => void) {
  // Reports and comparisons load asynchronously. Restore scroll once the
  // previous content has enough height, even if it arrived after popstate.
  let observer: ResizeObserver | undefined;
  let timeout: number | undefined;
  let frame: number | undefined;
  function stop() {
    if (frame !== undefined) cancelAnimationFrame(frame);
    observer?.disconnect();
    window.clearTimeout(timeout);
  }
  function restore(event: PopStateEvent) {
    stop();
    callback();
    const y = event.state?.returnY;
    if (!Number.isFinite(y) || location.hash) return;
    frame = requestAnimationFrame(() => {
      if (
        typeof ResizeObserver !== "undefined" &&
        document.documentElement.scrollHeight < y + innerHeight
      ) {
        observer = new ResizeObserver(() => {
          if (document.documentElement.scrollHeight >= y + innerHeight) {
            window.scrollTo(0, y);
            stop();
          }
        });
        observer.observe(document.body);
        timeout = window.setTimeout(stop, 4000);
      }
      window.scrollTo(0, y);
    });
  }
  function update() {
    stop();
    callback();
  }
  window.addEventListener("popstate", restore);
  window.addEventListener(change, update);
  return () => {
    stop();
    window.removeEventListener("popstate", restore);
    window.removeEventListener(change, update);
  };
}

export function usePath() {
  return useSyncExternalStore(subscribe, path, () => "/");
}

// The App Router integrates native history changes. This keeps the editor
// mounted through a step change and also works in the standalone preview.
export function navigate(to: string, replace = false) {
  if (
    !recruiterRoute(to) &&
    !/^\/(room\/(consent|setup|interview|review|complete)|example\/(complete|probe|disputed))$/.test(
      to,
    )
  )
    throw new Error("Invalid route");
  if (path() === to) return;
  const previous = path();
  const state = replace ? {} : { previous };
  if (replace) history.replaceState(state, "", to);
  else {
    history.replaceState({ ...history.state, returnY: window.scrollY }, "");
    history.pushState(state, "", to);
  }
  window.dispatchEvent(new Event(change));
  window.scrollTo(0, 0);
}

// Direct links have no in-app parent in history.
export function backTo(target: string) {
  if (history.state?.previous === target && !location.hash) history.back();
  else navigate(target, true);
}
