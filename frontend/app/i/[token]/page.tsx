"use client";
import { useState } from "react";
import { api } from "../../shared";
export default function Invite() {
  const [message, set] = useState("");
  return (
    <article>
      <small>Private invitation</small>
      <h1>Technical interview</h1>
      <p>
        Open this invitation once in the browser you plan to use. You can review
        the details before consenting. The microphone stays off.
      </p>
      <button
        onClick={async () => {
          try {
            await api("redeem", { token: location.pathname.split("/").pop() });
            location.replace("/room");
          } catch {
            set(
              "Link expired or already opened. Resume in the original browser or contact the recruiter.",
            );
          }
        }}
      >
        Open invitation →
      </button>{" "}
      <a href="/room">Resume</a>
      <p>{message}</p>
    </article>
  );
}
