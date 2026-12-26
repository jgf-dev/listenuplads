// Regression tests for .ds-sync/storybook/http-serve.mjs serveDir()
// Run: node --test tests/test_ds_sync_http_serve.test.mjs

import test from "node:test";
import assert from "node:assert/strict";
import { chmodSync, mkdtempSync, mkdirSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { request } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { serveDir } from "../.ds-sync/storybook/http-serve.mjs";

function rawGet(port, path, headers = {}) {
  return new Promise((resolve, reject) => {
    const req = request(
      {
        hostname: "127.0.0.1",
        port,
        path,
        method: "GET",
        headers,
      },
      (res) => {
        const chunks = [];
        res.on("data", (chunk) => chunks.push(chunk));
        res.on("end", () => {
          resolve({
            statusCode: res.statusCode,
            headers: res.headers,
            body: Buffer.concat(chunks).toString("utf8"),
          });
        });
      },
    );
    req.on("error", reject);
    req.end();
  });
}

async function withServedTempDir(fn) {
  const base = mkdtempSync(join(tmpdir(), "ds-sync-http-serve-"));
  const root = join(base, "root");
  const outside = join(base, "outside");
  mkdirSync(root, { recursive: true });
  mkdirSync(outside, { recursive: true });
  mkdirSync(join(root, "sub"), { recursive: true });

  writeFileSync(join(base, "outside.txt"), "OUTSIDE-SECRET");
  writeFileSync(join(outside, "outside.txt"), "OUTSIDE-DIR-SECRET");
  writeFileSync(join(root, "index.html"), "<h1>ok</h1>");
  writeFileSync(join(root, "app.js"), "console.log('hi');");
  writeFileSync(join(root, "styles.css"), "body { color: red; }");
  writeFileSync(join(root, "inside.txt"), "INSIDE-OK");
  symlinkSync(join(base, "outside.txt"), join(root, "link-outside.txt"));
  symlinkSync(outside, join(root, "dir-outside"));
  symlinkSync(join(root, "inside.txt"), join(root, "link-inside.txt"));

  const { srv, port } = await serveDir(root);
  try {
    await fn({ base, root, port });
  } finally {
    await new Promise((resolve) => srv.close(resolve));
    rmSync(base, { recursive: true, force: true });
  }
}

test("serveDir serves valid files with security headers and expected MIME types", async () => {
  await withServedTempDir(async ({ port }) => {
    const html = await rawGet(port, "/index.html");
    assert.equal(html.statusCode, 200);
    assert.equal(html.body, "<h1>ok</h1>");
    assert.equal(html.headers["cross-origin-resource-policy"], "same-origin");
    assert.equal(html.headers["x-content-type-options"], "nosniff");
    assert.equal(html.headers["content-type"], "text/html; charset=utf-8");

    const js = await rawGet(port, "/app.js");
    assert.equal(js.statusCode, 200);
    assert.equal(js.headers["content-type"], "text/javascript; charset=utf-8");

    const css = await rawGet(port, "/styles.css");
    assert.equal(css.statusCode, 200);
    assert.equal(css.headers["content-type"], "text/css");

    const rootPage = await rawGet(port, "/");
    assert.equal(rootPage.statusCode, 200);
    assert.equal(rootPage.body, "<!doctype html>");
    assert.equal(rootPage.headers["content-type"], "text/html; charset=utf-8");
  });
});

test("serveDir rejects non-local Host headers with 403", async () => {
  await withServedTempDir(async ({ port }) => {
    const res = await rawGet(port, "/index.html", { Host: "evil.example:1234" });
    assert.equal(res.statusCode, 403);
    assert.equal(res.headers["cross-origin-resource-policy"], "same-origin");
    assert.equal(res.headers["x-content-type-options"], "nosniff");
  });
});

test("serveDir blocks traversal, NUL bytes, malformed encoding, directories, and symlink escapes", async () => {
  await withServedTempDir(async ({ port }) => {
    const traversal = await rawGet(port, "/../outside.txt");
    assert.equal(traversal.statusCode, 404);

    const encodedTraversal = await rawGet(port, "/%2e%2e/outside.txt");
    assert.equal(encodedTraversal.statusCode, 404);

    const nulByte = await rawGet(port, "/%00");
    assert.equal(nulByte.statusCode, 404);

    const malformed = await rawGet(port, "/%E0%A4%A");
    assert.equal(malformed.statusCode, 400);

    const directory = await rawGet(port, "/sub");
    assert.equal(directory.statusCode, 404);

    const symlinkFile = await rawGet(port, "/link-outside.txt");
    assert.equal(symlinkFile.statusCode, 404);

    const symlinkDir = await rawGet(port, "/dir-outside/outside.txt");
    assert.equal(symlinkDir.statusCode, 404);

    const insideSymlink = await rawGet(port, "/link-inside.txt");
    assert.equal(insideSymlink.statusCode, 200);
    assert.equal(insideSymlink.body, "INSIDE-OK");
  });
});

test(
  "serveDir handles unreadable files with 500 without crashing the server",
  { skip: process.getuid?.() === 0 },
  async () => {
    await withServedTempDir(async ({ root, port }) => {
      const secret = join(root, "unreadable.txt");
      writeFileSync(secret, "NO-READ");
      chmodSync(secret, 0o000);
      try {
        const res = await rawGet(port, "/unreadable.txt");
        assert.equal(res.statusCode, 500);

        const stillAlive = await rawGet(port, "/inside.txt");
        assert.equal(stillAlive.statusCode, 200);
        assert.equal(stillAlive.body, "INSIDE-OK");
      } finally {
        chmodSync(secret, 0o644);
      }
    });
  },
);
