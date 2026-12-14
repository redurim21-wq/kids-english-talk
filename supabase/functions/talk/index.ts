import { handle } from "./handler.ts";

Deno.serve((req: Request) => handle(req, (name) => Deno.env.get(name)));
