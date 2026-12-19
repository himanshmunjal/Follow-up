import { createRoot } from "react-dom/client";
import Layout from "./app/layout";
import Workspace from "./app/page";
import Room from "./app/room/page";
import Example from "./app/example/page";
import Architecture from "./app/architecture/page";
import Invitation from "./app/i/[token]/page";
const Page =
  (
    {
      "": Workspace,
      i: Invitation,
      room: Room,
      example: Example,
      architecture: Architecture,
    } as Record<string, typeof Workspace>
  )[location.pathname.split("/")[1]] || Workspace;
createRoot(document).render(
  <Layout>
    <link rel="stylesheet" href="/assets/preview.css" />
    <Page />
  </Layout>,
);
