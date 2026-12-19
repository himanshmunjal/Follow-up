import "./style.css";
import type { ReactNode } from "react";
export const metadata = { title: "Follow-up · Technical interviews" };
export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header>
          <a className="brand" href="/">
            <b>Ⅱ</b> Follow-up
          </a>
          <nav>
            <a href="/example">Sample report</a>
            <a href="/architecture">Architecture</a>
          </nav>
        </header>
        <main>{children}</main>
      </body>
    </html>
  );
}
