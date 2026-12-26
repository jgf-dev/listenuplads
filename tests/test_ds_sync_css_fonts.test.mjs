// Regression tests for .ds-sync/lib/css.mjs extractFonts()
// Run: node --test tests/test_ds_sync_css_fonts.test.mjs

import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { copyFontFile, extractFonts, rewriteBundleFontFaces } from "../.ds-sync/lib/css.mjs";

function withTempWorkspace(fn) {
  const dir = mkdtempSync(join(tmpdir(), "ds-sync-fonts-"));
  try {
    fn(dir);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

test("extractFonts gives colliding basenames unique output names without overwriting", () => {
  withTempWorkspace((root) => {
    const srcDir = join(root, "src");
    const fontsOut = join(root, "out", "fonts");
    mkdirSync(join(srcDir, "a"), { recursive: true });
    mkdirSync(join(srcDir, "b"), { recursive: true });

    const bytesA = Buffer.from("FONT-A-BYTES");
    const bytesB = Buffer.from("FONT-B-BYTES");
    writeFileSync(join(srcDir, "a", "regular.woff2"), bytesA);
    writeFileSync(join(srcDir, "b", "regular.woff2"), bytesB);

    const cssPath = join(srcDir, "fonts.css");
    writeFileSync(
      cssPath,
      [
        `@font-face { font-family: "Alpha"; src: url("./a/regular.woff2"); }`,
        `@font-face { font-family: "Beta"; src: url("./b/regular.woff2"); }`,
      ].join("\n"),
    );

    const rules = extractFonts(cssPath, srcDir, { fontsOut, roots: [root] });
    assert.equal(rules.length, 2);

    const urlA = rules[0].match(/url\(['"]?\.\/([^'")]+)['"]?\)/)?.[1];
    const urlB = rules[1].match(/url\(['"]?\.\/([^'")]+)['"]?\)/)?.[1];
    assert.ok(urlA, `expected rewritten url in rule 0: ${rules[0]}`);
    assert.ok(urlB, `expected rewritten url in rule 1: ${rules[1]}`);
    assert.notEqual(urlA, urlB, "colliding fonts must not share the same output filename");

    assert.equal(urlA, "regular.woff2");
    assert.deepEqual(readFileSync(join(fontsOut, urlA)), bytesA);
    assert.deepEqual(readFileSync(join(fontsOut, urlB)), bytesB);
  });
});

test("extractFonts avoids overwriting across multiple calls sharing fontsOut", () => {
  withTempWorkspace((root) => {
    const srcDir = join(root, "src");
    const fontsOut = join(root, "out", "fonts");
    mkdirSync(join(srcDir, "pkg1"), { recursive: true });
    mkdirSync(join(srcDir, "pkg2"), { recursive: true });

    const bytes1 = Buffer.from("PKG1-FONT");
    const bytes2 = Buffer.from("PKG2-FONT");
    writeFileSync(join(srcDir, "pkg1", "display.woff2"), bytes1);
    writeFileSync(join(srcDir, "pkg2", "display.woff2"), bytes2);

    const css1 = join(srcDir, "pkg1.css");
    const css2 = join(srcDir, "pkg2.css");
    writeFileSync(css1, `@font-face { font-family: "One"; src: url("./pkg1/display.woff2"); }`);
    writeFileSync(css2, `@font-face { font-family: "Two"; src: url("./pkg2/display.woff2"); }`);

    const rules1 = extractFonts(css1, srcDir, { fontsOut, roots: [root] });
    const rules2 = extractFonts(css2, srcDir, { fontsOut, roots: [root] });

    const url1 = rules1[0].match(/url\(['"]?\.\/([^'")]+)['"]?\)/)?.[1];
    const url2 = rules2[0].match(/url\(['"]?\.\/([^'")]+)['"]?\)/)?.[1];
    assert.equal(url1, "display.woff2");
    assert.ok(url2 && url2 !== url1);
    assert.deepEqual(readFileSync(join(fontsOut, url1)), bytes1);
    assert.deepEqual(readFileSync(join(fontsOut, url2)), bytes2);
  });
});

test("extractFonts reuses output name when referencing the same font file twice", () => {
  withTempWorkspace((root) => {
    const srcDir = join(root, "src");
    const fontsOut = join(root, "out", "fonts");
    mkdirSync(join(srcDir, "fonts"), { recursive: true });

    const bytes = Buffer.from("SAME-FONT");
    writeFileSync(join(srcDir, "fonts", "inter.woff2"), bytes);

    const cssPath = join(srcDir, "fonts.css");
    writeFileSync(
      cssPath,
      [
        `@font-face { font-family: "Inter"; font-weight: 400; src: url("./fonts/inter.woff2"); }`,
        `@font-face { font-family: "InterAlt"; font-weight: 400; src: url("./fonts/inter.woff2"); }`,
      ].join("\n"),
    );

    const rules = extractFonts(cssPath, srcDir, { fontsOut, roots: [root] });
    assert.equal(rules.length, 2);
    assert.match(rules[0], /url\(['"]?\.\/inter\.woff2['"]?\)/);
    assert.match(rules[1], /url\(['"]?\.\/inter\.woff2['"]?\)/);
    assert.deepEqual(readFileSync(join(fontsOut, "inter.woff2")), bytes);
  });
});

test("extractFonts handles 3+ collisions, suffixed-font reuse, and identical bytes at distinct paths", () => {
  withTempWorkspace((root) => {
    const srcDir = join(root, "src");
    const fontsOut = join(root, "out", "fonts");
    mkdirSync(join(srcDir, "a"), { recursive: true });
    mkdirSync(join(srcDir, "b"), { recursive: true });
    mkdirSync(join(srcDir, "c"), { recursive: true });
    mkdirSync(join(srcDir, "a-copy"), { recursive: true });

    const bytesA = Buffer.from("FONT-A");
    const bytesB = Buffer.from("FONT-B");
    const bytesC = Buffer.from("FONT-C");
    writeFileSync(join(srcDir, "a", "regular.woff2"), bytesA);
    writeFileSync(join(srcDir, "b", "regular.woff2"), bytesB);
    writeFileSync(join(srcDir, "c", "regular.woff2"), bytesC);
    writeFileSync(join(srcDir, "a-copy", "regular.woff2"), bytesA);

    const cssPath = join(srcDir, "fonts.css");
    writeFileSync(
      cssPath,
      [
        `@font-face { font-family: "A"; src: url("./a/regular.woff2"); }`,
        `@font-face { font-family: "B"; src: url("./b/regular.woff2"); }`,
        `@font-face { font-family: "C"; src: url("./c/regular.woff2"); }`,
        `@font-face { font-family: "B2"; src: url("./b/regular.woff2"); }`,
        `@font-face { font-family: "ACopy"; src: url("./a-copy/regular.woff2"); }`,
      ].join("\n"),
    );

    const rules = extractFonts(cssPath, srcDir, { fontsOut, roots: [root] });
    assert.equal(rules.length, 5);
    assert.match(rules[0], /url\(['"]?\.\/regular\.woff2['"]?\)/);
    assert.match(rules[1], /url\(['"]?\.\/regular-2\.woff2['"]?\)/);
    assert.match(rules[2], /url\(['"]?\.\/regular-3\.woff2['"]?\)/);
    assert.match(rules[3], /url\(['"]?\.\/regular-2\.woff2['"]?\)/);
    assert.match(rules[4], /url\(['"]?\.\/regular\.woff2['"]?\)/);

    assert.deepEqual(readFileSync(join(fontsOut, "regular.woff2")), bytesA);
    assert.deepEqual(readFileSync(join(fontsOut, "regular-2.woff2")), bytesB);
    assert.deepEqual(readFileSync(join(fontsOut, "regular-3.woff2")), bytesC);
  });
});

test("rewriteBundleFontFaces uses urlMap from extractFonts so colliding fonts are not shadowed", () => {
  withTempWorkspace((root) => {
    const srcDir = join(root, "src");
    const out = join(root, "out");
    const fontsOut = join(out, "fonts");
    mkdirSync(join(srcDir, "a"), { recursive: true });
    mkdirSync(join(srcDir, "b"), { recursive: true });
    mkdirSync(out, { recursive: true });

    const bytesA = Buffer.from("BUNDLE-FONT-A");
    const bytesB = Buffer.from("BUNDLE-FONT-B");
    writeFileSync(join(srcDir, "a", "regular.woff2"), bytesA);
    writeFileSync(join(srcDir, "b", "regular.woff2"), bytesB);

    const bundleCss = join(out, "_ds_bundle.css");
    writeFileSync(
      bundleCss,
      [
        `@font-face { font-family: "Alpha"; src: url("./a/regular.woff2"); }`,
        `@font-face { font-family: "Beta"; src: url("./b/regular.woff2"); }`,
      ].join("\n"),
    );

    const urlMap = new Map();
    extractFonts(bundleCss, srcDir, { fontsOut, roots: [root], urlMap });
    rewriteBundleFontFaces({ out, bundleCss, urlMap });

    const rewritten = readFileSync(bundleCss, "utf8");
    assert.match(rewritten, /font-family:\s*"Alpha";\s*src:\s*url\("\.\/fonts\/regular\.woff2"\)/);
    assert.match(rewritten, /font-family:\s*"Beta";\s*src:\s*url\("\.\/fonts\/regular-2\.woff2"\)/);
    assert.deepEqual(readFileSync(join(fontsOut, "regular.woff2")), bytesA);
    assert.deepEqual(readFileSync(join(fontsOut, "regular-2.woff2")), bytesB);
  });
});

test("multi-format @font-face with .woff before .woff2 does not corrupt .woff2 URLs", () => {
  withTempWorkspace((root) => {
    const srcDir = join(root, "src");
    const out = join(root, "out");
    const fontsOut = join(out, "fonts");
    mkdirSync(join(srcDir, "a"), { recursive: true });
    mkdirSync(join(srcDir, "b"), { recursive: true });
    mkdirSync(out, { recursive: true });

    const woffA = Buffer.from("WOFF-A");
    const woff2A = Buffer.from("WOFF2-A");
    const woff2B = Buffer.from("WOFF2-B");
    writeFileSync(join(srcDir, "a", "regular.woff"), woffA);
    writeFileSync(join(srcDir, "a", "regular.woff2"), woff2A);
    writeFileSync(join(srcDir, "b", "regular.woff2"), woff2B);

    const bundleCss = join(out, "_ds_bundle.css");
    writeFileSync(
      bundleCss,
      [
        `@font-face { font-family: "First"; src: url("./a/regular.woff2"); }`,
        `@font-face { font-family: "Second"; src: url("./b/regular.woff"), url("./b/regular.woff2"); }`,
      ].join("\n"),
    );

    // Put a matching .woff inside b/ as well so both URLs resolve cleanly.
    const woffB = Buffer.from("WOFF-B");
    writeFileSync(join(srcDir, "b", "regular.woff"), woffB);

    const urlMap = new Map();
    const rules = extractFonts(bundleCss, srcDir, { fontsOut, roots: [root], urlMap });
    assert.equal(rules.length, 2);
    assert.match(rules[0], /url\("\.\/regular\.woff2"\)/);
    assert.match(rules[1], /url\("\.\/regular\.woff"\)/);
    assert.match(rules[1], /url\("\.\/regular-2\.woff2"\)/);

    rewriteBundleFontFaces({ out, bundleCss, urlMap });
    const rewritten = readFileSync(bundleCss, "utf8");
    assert.match(rewritten, /font-family:\s*"First";\s*src:\s*url\("\.\/fonts\/regular\.woff2"\)/);
    assert.match(
      rewritten,
      /font-family:\s*"Second";\s*src:\s*url\("\.\/fonts\/regular\.woff"\),\s*url\("\.\/fonts\/regular-2\.woff2"\)/,
    );
    assert.deepEqual(readFileSync(join(fontsOut, "regular.woff2")), woff2A);
    assert.deepEqual(readFileSync(join(fontsOut, "regular.woff")), woffB);
    assert.deepEqual(readFileSync(join(fontsOut, "regular-2.woff2")), woff2B);
  });
});

test("extractFonts and rewriteBundleFontFaces handle query strings and fragments with deduplication", () => {
  withTempWorkspace((root) => {
    const srcDir = join(root, "src");
    const out = join(root, "out");
    const fontsOut = join(out, "fonts");
    mkdirSync(join(srcDir, "a"), { recursive: true });
    mkdirSync(join(srcDir, "b"), { recursive: true });
    mkdirSync(out, { recursive: true });

    const bytesA = Buffer.from("QUERY-FONT-A");
    const bytesB = Buffer.from("QUERY-FONT-B");
    writeFileSync(join(srcDir, "a", "regular.woff2"), bytesA);
    writeFileSync(join(srcDir, "b", "regular.woff2"), bytesB);

    const bundleCss = join(out, "_ds_bundle.css");
    writeFileSync(
      bundleCss,
      [
        `@font-face { font-family: "Alpha"; src: url("./a/regular.woff2?v=123#iefix"); }`,
        `@font-face { font-family: "Beta"; src: url("./b/regular.woff2?v=456"); }`,
      ].join("\n"),
    );

    const urlMap = new Map();
    const rules = extractFonts(bundleCss, srcDir, { fontsOut, roots: [root], urlMap });
    assert.equal(rules.length, 2);
    assert.match(rules[0], /url\("\.\/regular\.woff2"\)/);
    assert.match(rules[1], /url\("\.\/regular-2\.woff2"\)/);

    rewriteBundleFontFaces({ out, bundleCss, urlMap });
    const rewritten = readFileSync(bundleCss, "utf8");
    assert.doesNotMatch(rewritten, /@ds-font-face-dropped/);
    assert.match(rewritten, /font-family:\s*"Alpha";\s*src:\s*url\("\.\/fonts\/regular\.woff2"\)/);
    assert.match(rewritten, /font-family:\s*"Beta";\s*src:\s*url\("\.\/fonts\/regular-2\.woff2"\)/);
    assert.deepEqual(readFileSync(join(fontsOut, "regular.woff2")), bytesA);
    assert.deepEqual(readFileSync(join(fontsOut, "regular-2.woff2")), bytesB);
  });
});

test("copyFontFile deduplicates colliding basenames and reuses identical bytes", () => {
  withTempWorkspace((root) => {
    const srcA = join(root, "a", "brand.woff2");
    const srcB = join(root, "b", "brand.woff2");
    const srcACopy = join(root, "c", "brand.woff2");
    const fontsOut = join(root, "out", "fonts");
    mkdirSync(join(root, "a"), { recursive: true });
    mkdirSync(join(root, "b"), { recursive: true });
    mkdirSync(join(root, "c"), { recursive: true });

    const bytesA = Buffer.from("BRAND-A");
    const bytesB = Buffer.from("BRAND-B");
    writeFileSync(srcA, bytesA);
    writeFileSync(srcB, bytesB);
    writeFileSync(srcACopy, bytesA);

    assert.equal(copyFontFile(srcA, fontsOut, "brand.woff2"), "brand.woff2");
    assert.equal(copyFontFile(srcB, fontsOut, "brand.woff2"), "brand-2.woff2");
    assert.equal(copyFontFile(srcACopy, fontsOut, "brand.woff2"), "brand.woff2");

    assert.deepEqual(readFileSync(join(fontsOut, "brand.woff2")), bytesA);
    assert.deepEqual(readFileSync(join(fontsOut, "brand-2.woff2")), bytesB);
  });
});

test("rewriteBundleFontFaces drops unresolvable query-only URLs instead of matching fonts dir", () => {
  withTempWorkspace((root) => {
    const out = join(root, "out");
    const fontsOut = join(out, "fonts");
    mkdirSync(fontsOut, { recursive: true });

    const bundleCss = join(out, "_ds_bundle.css");
    writeFileSync(bundleCss, `@font-face { font-family: "Broken"; src: url("?v=1"); }`);

    rewriteBundleFontFaces({ out, bundleCss, urlMap: new Map() });
    const rewritten = readFileSync(bundleCss, "utf8");
    assert.match(rewritten, /@ds-font-face-dropped: unresolvable src/);
  });
});
