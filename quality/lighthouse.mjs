// Lighthouse on the sign-in page and the main screens of the throwaway copy
// (.github/workflows/quality.yml), at phone size (Lighthouse's own slow-phone
// settings) and on a desktop. Signed-in pages get the profile's session
// cookie as a request header. Every page must score 100 for accessibility
// and best practices and 90 or more for speed.
//
//   node lighthouse.mjs   (needs VAULT_URL, VAULT_ADMIN_COOKIE, VAULT_MEMBER_COOKIE)
//
// The scores go in the job's summary; what pulled a score down is printed.
//
// Speed on the slow-phone settings moves from run to run (the copy's own
// start-up work shares the runner's processors), so each phone page runs
// three times and the run with the middle speed score counts, as
// Lighthouse's own guide advises. Desktop runs once.
//
// A run that crashes (Lighthouse exits with an error, or its report has a
// runtimeError such as NO_NAVSTART) is tried again, at most twice, and the
// log says so. A crashed run never counts as a score. A page fails only when
// all three tries crash, and the table is written for every page that worked.
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const base = process.env.VAULT_URL.replace(/\/$/, '');
const member = process.env.VAULT_MEMBER_COOKIE;
const admin = process.env.VAULT_ADMIN_COOKIE;
const PAGES = [
  ['Sign-in page', '/', null],
  ['Home', '/', member],
  ['Consoles', '/consoles', member],
  ['A console', '/consoles/nes', member],
  ['A game', '/consoles/nes/games/ci-nes-0', member],
  ['Search', '/search?q=Moss', member],
  ['My games', '/mine', member],
  ['System > Status (admin)', '/system/status', admin],
];
const NEED = { accessibility: 1, 'best-practices': 1, performance: 0.9 };
const out = `${here}lighthouse/`;
fs.mkdirSync(out, { recursive: true });
// The cookie header goes outside the folder that's uploaded, and each report
// loses it even when Lighthouse stops on a page.
const headers = `${process.env.RUNNER_TEMP || here}/lighthouse-headers.json`;
function strip(file) {
  if (!fs.existsSync(file)) return null;
  let report;
  try {
    report = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch {
    // Half written: it can't be read, and may still hold the cookie.
    fs.rmSync(file, { force: true });
    return null;
  }
  delete report.configSettings?.extraHeaders;
  fs.writeFileSync(file, JSON.stringify(report));
  return report;
}

function run(preset, path, cookie, file) {
  const args = [
    `${base}${path}`,
    '--output=json',
    `--output-path=${file}`,
    '--quiet',
    '--only-categories=performance,accessibility,best-practices',
    '--chrome-flags=--headless=new --no-sandbox',
  ];
  if (preset === 'desktop') args.push('--preset=desktop');
  if (cookie) {
    fs.writeFileSync(headers, JSON.stringify({ Cookie: `vault_session=${cookie}` }));
    args.push(`--extra-headers=${headers}`);
  }
  let crash = null;
  try {
    execFileSync(`${here}node_modules/.bin/lighthouse`, args, { stdio: 'inherit' });
  } catch (err) {
    crash = `Lighthouse exited with ${err.status ?? err.message}`;
  } finally {
    fs.rmSync(headers, { force: true });
  }
  // Stripped even after a crash, so no report keeps the cookie.
  const report = strip(file);
  if (!crash && !report) crash = 'no report was written';
  if (!crash && report.runtimeError) crash = `${report.runtimeError.code}: ${report.runtimeError.message}`;
  if (crash) {
    fs.rmSync(file, { force: true });
    return { crash };
  }
  return { report };
}

// One run, tried again at most twice if it crashes. Null if every try did.
const TRIES = 3;
function measure(preset, name, path, cookie, file) {
  let last = null;
  for (let attempt = 1; attempt <= TRIES; attempt += 1) {
    const { report, crash } = run(preset, path, cookie, file);
    if (report) return { report };
    last = crash;
    const next = attempt < TRIES ? ', running it again' : '; giving up on this run';
    console.log(`::warning::${preset}, ${name}: try ${attempt} of ${TRIES} crashed (${crash})${next}.`);
  }
  return { crash: last };
}

const RUNS = { phone: 3, desktop: 1 };
const rows = [];
const problems = [];
for (const preset of ['phone', 'desktop']) {
  for (const [name, path, cookie] of PAGES) {
    const file = `${out}${preset}-${rows.length}.json`;
    const runs = [];
    let crash = null;
    for (let i = 1; i <= RUNS[preset]; i += 1) {
      const each = RUNS[preset] === 1 ? file : `${out}${preset}-${rows.length}-run${i}.json`;
      const result = measure(preset, name, path, cookie, each);
      if (result.report) runs.push({ each, report: result.report });
      else crash = result.crash;
    }
    if (runs.length === 0) {
      rows.push([preset, name, 'crashed', 'crashed', 'crashed']);
      problems.push(`${preset}, ${name}: Lighthouse crashed on every try (${crash}).`);
      continue;
    }
    // The middle run by speed among the ones that worked; its report is kept.
    runs.sort((a, b) => (a.report.categories.performance?.score ?? 0) - (b.report.categories.performance?.score ?? 0));
    const { each: kept, report } = runs[Math.floor(runs.length / 2)];
    if (kept !== file) {
      fs.renameSync(kept, file);
      for (const r of runs) if (r.each !== kept) fs.rmSync(r.each, { force: true });
    }
    const score = (id) => report.categories[id]?.score ?? 0;
    rows.push([preset, name, ...Object.keys(NEED).map((id) => Math.round(score(id) * 100))]);
    for (const [id, need] of Object.entries(NEED)) {
      if (score(id) >= need) continue;
      const lost = report.categories[id].auditRefs
        .filter((ref) => ref.weight > 0 && (report.audits[ref.id]?.score ?? 1) < 1)
        .map((ref) => `${ref.id} (${report.audits[ref.id].displayValue || report.audits[ref.id].score})`);
      problems.push(`${preset}, ${name}: ${id} ${Math.round(score(id) * 100)}, needs ${need * 100}. Lost on: ${lost.join(', ')}`);
    }
  }
}

const table = [
  '| Size | Page | Accessibility | Best practices | Speed |',
  '| --- | --- | --- | --- | --- |',
  ...rows.map((r) => `| ${r.join(' | ')} |`),
].join('\n');
console.log(table);
if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, `## Lighthouse\n\n${table}\n`);
for (const p of problems) console.log(`::error::${p}`);
process.exit(problems.length ? 1 : 0);
