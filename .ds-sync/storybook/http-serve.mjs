// Shared by probe.mjs, compare.mjs, and package-capture.mjs. Kept standalone
// (node builtins only) so serving files never drags in the build toolchain
// (esbuild, ts-morph).
// Also runnable directly - `node http-serve.mjs <dir>` serves <dir> and
// prints the URL (used for the human review pass over .review.html).

import { readdirSync, readFileSync, realpathSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, resolve, sep } from "node:path";
import { pathToFileURL } from "node:url";

// Without a charset, chromium decodes pages and the scripts they load as
// windows-1252, so raw UTF-8 in a bundle turns into a SyntaxError.
const MIME = Object.assign(Object.create(null), {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css",
  ".json": "application/json",
  ".png": "image/png",
  ".svg": "image/svg+xml",
});

// Browsers send the host name from the address bar as Host. A site that points its own
// domain at 127.0.0.1 (DNS rebinding) still sends its own domain, so only these names pass.
// The port isn't checked: through port forwarding, the browser sends the forwarded port, not ours.
const OWN_NAMES = new Set(["127.0.0.1", "localhost", "[::1]"]);
const refusal = (port) =>
  `This page opens only at localhost or 127.0.0.1, so that other websites can't read it. If Claude Code runs on this computer, open http://localhost:${port}/.review.html. If it runs on another computer or in a cloud IDE, first forward port ${port} from there to this computer, then open that address.\n`;

/**
 * Walk `pathname` segment-by-segment from `rootReal` using directory listings
 * and canonicalized paths so neither traversal segments nor symlinks can
 * escape the served root.
 */
function resolveSafeFile(rootReal, pathname) {
  if (!rootReal || pathname.includes("\0")) return null;
  const rootPrefix = rootReal.endsWith(sep) ? rootReal : rootReal + sep;
  const segments = pathname.split("/").filter(Boolean);
  if (segments.length === 0) return null;

  let current = rootReal;
  for (let i = 0; i < segments.length; i++) {
    const seg = segments[i];
    if (seg === "." || seg === ".." || seg.includes("/") || seg.includes("\\")) {
      return null;
    }
    let entries;
    try {
      entries = readdirSync(current, { withFileTypes: true });
    } catch {
      return null;
    }
    const entry = entries.find((e) => e.name === seg);
    if (!entry) return null;

    let realPath;
    try {
      realPath = realpathSync(join(current, entry.name));
    } catch {
      return null;
    }
    if (!realPath.startsWith(rootPrefix)) return null;

    let st;
    try {
      st = statSync(realPath);
    } catch {
      return null;
    }
    if (i === segments.length - 1) {
      return st.isFile() ? realPath : null;
    }
    if (!st.isDirectory()) return null;
    current = realPath;
  }
  return null;
}

export function serveDir(root) {
  const rootResolved = resolve(root);
  let rootRealCache = null;
  const getRootReal = () => {
    if (rootRealCache) return rootRealCache;
    try {
      rootRealCache = realpathSync(rootResolved);
      return rootRealCache;
    } catch {
      return null;
    }
  };
  const srv = createServer((req, res) => {
    // Another site's page can still load these files with a <script> or <img> tag: that request
    // names 127.0.0.1, so it passes the Host check below. Browsers refuse such loads when they see this header.
    res.setHeader("Cross-Origin-Resource-Policy", "same-origin");
    res.setHeader("X-Content-Type-Options", "nosniff");
    if (!OWN_NAMES.has(req.headers.host?.replace(/:\d*$/, ""))) {
      res.statusCode = 403;
      res.setHeader("Content-Type", "text/plain; charset=utf-8");
      return res.end(refusal(req.socket.localPort));
    }
    let pathname;
    try {
      pathname = decodeURIComponent(new URL(req.url, "http://x").pathname);
    } catch {
      res.statusCode = 400;
      return res.end();
    }
    // 200 on / so a caller can goto('/') to establish a same-origin page
    // before setContent() (-> fonts load same-origin, no CORS header needed).
    if (pathname === "/") {
      res.setHeader("Content-Type", MIME[".html"]);
      return res.end("<!doctype html>");
    }
    const target = resolveSafeFile(getRootReal(), pathname);
    if (!target) {
      res.statusCode = 404;
      return res.end();
    }
    let body;
    try {
      body = readFileSync(target);
    } catch (err) {
      res.statusCode =
        err?.code === "ENOENT" || err?.code === "ENOTDIR" || err?.code === "EISDIR" ? 404 : 500;
      return res.end();
    }
    res.setHeader("Content-Type", MIME[extname(target)] ?? "application/octet-stream");
    res.end(body);
  });
  return new Promise((r) => srv.listen(0, "127.0.0.1", () => r({ srv, port: srv.address().port })));
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const { port } = await serveDir(process.argv[2] ?? ".");
  console.log(
    `serving ${resolve(process.argv[2] ?? ".")} at http://127.0.0.1:${port}/ (Ctrl-C to stop)`,
  );
}
