// Entry point of the web container in the local stack (local/docker-compose.yml).
//
// web's bundle has NEXT_PUBLIC_SUPABASE_URL = http://127.0.0.1:54321 inlined at
// build time, which is right for the browser: the Supabase CLI publishes its
// gateway there. Next's server code uses the same value, and inside this
// container 127.0.0.1 is the container itself. So before Next starts, this
// listens on 127.0.0.1:54321 and forwards every connection to the gateway on
// the CLI's Docker network. Signed Storage URLs and auth redirects then carry
// the same origin for the browser and the server, which the CSP expects.

import net from "node:net";

const target = {
  host: process.env.SUPABASE_INTERNAL_HOST || "supabase_kong_qualifier",
  port: Number(process.env.SUPABASE_INTERNAL_PORT || 8000),
};

const tunnel = net.createServer((client) => {
  const upstream = net.connect(target);
  const close = () => {
    client.destroy();
    upstream.destroy();
  };
  client.on("error", close);
  upstream.on("error", close);
  client.pipe(upstream).pipe(client);
});

tunnel.on("error", (err) => {
  console.error("web-start: could not open the Supabase tunnel on 127.0.0.1:54321", err);
  process.exit(1);
});

tunnel.listen(54321, "127.0.0.1", async () => {
  console.log(`web-start: 127.0.0.1:54321 -> ${target.host}:${target.port}`);
  // Next's standalone server (CommonJS), copied to /app by web/Dockerfile.
  await import("./server.js");
});
