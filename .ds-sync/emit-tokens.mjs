/**
 * Emits the shipped --token-* custom properties as static CSS.
 * Source of truth: src/tokens.ts (listenupladsTheme + sharedTokens).
 * Used only by the design-sync build; not part of the app.
 */
import { getThemeCssVariables } from "../src/tokens.ts";
import { writeFileSync } from "node:fs";

const css = getThemeCssVariables();
writeFileSync(process.argv[2], css + "\n");
console.log(`wrote ${process.argv[2]} (${css.length} chars)`);
