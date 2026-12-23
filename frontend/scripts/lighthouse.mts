/** Lighthouse budget for the public pages, run against a production build: in CI after the
 * browser tests, or locally with `E2E_BASE_URL=http://localhost:3010 npm run lighthouse`.
 * Exits with 1 when a page drops below the budget. Uses Playwright's Chromium. */
import { execFileSync } from "node:child_process";

import { chromium } from "@playwright/test";

const BASE = process.env.E2E_BASE_URL ?? "http://localhost:3000";
const LIGHTHOUSE = "lighthouse@13.9.1";
const PAGES = ["/ru", "/ky", "/ru/search", "/ru/gigs/1"];
// Single runs are noisy (a busy machine can triple blocking time), so each page is judged by the
// median of several runs, as Lighthouse CI does.
const RUNS = 3;
// Category scores from 0 to 1. The pages score 0.97 and up locally; CI machines are slower.
const MIN_SCORE: Record<string, number> = { performance: 0.8, accessibility: 0.95, "best-practices": 0.95, seo: 0.95 };
// Core Web Vitals in Lighthouse's simulated mid-range phone on a slow 4G connection.
const MAX_METRIC: Record<string, number> = {
  "largest-contentful-paint": 2500,
  "cumulative-layout-shift": 0.1,
  "total-blocking-time": 300,
};

type Report = {
  categories: Record<string, { score: number | null }>;
  audits: Record<string, { numericValue?: number; displayValue?: string }>;
};

function lighthouse(url: string): Report {
  const output = execFileSync(
    "npx",
    [
      "--yes",
      LIGHTHOUSE,
      url,
      "--quiet",
      "--output=json",
      "--output-path=stdout",
      "--only-categories=performance,accessibility,best-practices,seo",
      "--chrome-flags=--headless=new --no-sandbox",
    ],
    { env: { ...process.env, CHROME_PATH: chromium.executablePath() }, maxBuffer: 64 * 1024 * 1024 },
  );
  return JSON.parse(output.toString()) as Report;
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)] ?? NaN;
}

let failed = false;
for (const path of PAGES) {
  await fetch(`${BASE}${path}`); // warm the server's caches; the first render is not what users get
  const reports = Array.from({ length: RUNS }, () => lighthouse(`${BASE}${path}`));
  const score = (id: string) => median(reports.map((report) => report.categories[id]?.score ?? 0));
  const metric = (id: string) => median(reports.map((report) => report.audits[id]?.numericValue ?? Infinity));
  const problems: string[] = [];
  for (const [id, min] of Object.entries(MIN_SCORE)) {
    if (score(id) < min) problems.push(`${id}: ${score(id)} is below ${min}`);
  }
  for (const [id, max] of Object.entries(MAX_METRIC)) {
    if (metric(id) > max) problems.push(`${id}: ${Math.round(metric(id) * 1000) / 1000} is over ${max}`);
  }
  const scores = Object.keys(MIN_SCORE)
    .map((id) => `${id} ${Math.round(score(id) * 100)}`)
    .join(", ");
  console.log(`${problems.length ? "✘" : "✓"} ${path}: ${scores}`);
  for (const problem of problems) console.log(`    ${problem}`);
  failed ||= problems.length > 0;
}
process.exit(failed ? 1 : 0);
