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
  const report = JSON.parse(fs.readFileSync(file, 'utf8'));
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
  try {
    execFileSync(`${here}node_modules/.bin/lighthouse`, args, { stdio: 'inherit' });
  } finally {
    fs.rmSync(headers, { force: true });
  }
  return strip(file);
}

const RUNS = { phone: 3, desktop: 1 };
const rows = [];
const problems = [];
for (const preset of ['phone', 'desktop']) {
  for (const [name, path, cookie] of PAGES) {
    const file = `${out}${preset}-${rows.length}.json`;
    const runs = [];
    for (let i = 1; i <= RUNS[preset]; i += 1) {
      const each = RUNS[preset] === 1 ? file : `${out}${preset}-${rows.length}-run${i}.json`;
      runs.push({ each, report: run(preset, path, cookie, each) });
    }
    // The middle run by speed; its report is the one kept.
    runs.sort((a, b) => (a.report.categories.performance?.score ?? 0) - (b.report.categories.performance?.score ?? 0));
    const { each: kept, report } = runs[Math.floor(runs.length / 2)];
    if (kept !== file) {
      fs.renameSync(kept, file);
      for (const r of runs) fs.rmSync(r.each, { force: true });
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
