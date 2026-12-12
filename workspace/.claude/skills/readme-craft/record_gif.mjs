// Record a deterministic canvas animation into a GIF.
//
//   node record_gif.mjs <page.html> <out.gif> [fps]
//
// The page must expose its frame count as document.body.dataset.total and redraw frame N when it receives
// a 'drawframe' event after document.body.dataset.frame = N. (The recorder works through the DOM because
// the browser driver runs scripts in an isolated world that cannot see the page's own variables.)
// Add ?render support to the page to hide controls and shadows while recording.
import { existsSync, mkdtempSync, readdirSync, rmSync, statSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { createRequire } from 'node:module'
import { tmpdir, homedir } from 'node:os'
import { join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const [html, out, fpsArg] = process.argv.slice(2)
if (!html || !out) { console.error('usage: node record_gif.mjs <page.html> <out.gif> [fps]'); process.exit(2) }
const fps = Number(fpsArg || 15)

function findDriver() {
  const require = createRequire(import.meta.url)
  for (const name of ['playwright', 'patchright']) { try { return require(name) } catch {} }
  const ext = join(homedir(), '.vscode', 'extensions')
  if (existsSync(ext)) for (const d of readdirSync(ext).filter(d => d.includes('codegpt')).sort().reverse()) {
    const p = join(ext, d, 'standalone', 'node_modules', 'patchright')
    if (existsSync(p)) return createRequire(join(p, 'package.json'))(p)
  }
  throw new Error('No playwright or patchright found. Install one with: npm i playwright')
}

function findBrowser() {
  const local = process.env.LOCALAPPDATA || ''
  const pw = join(local, 'ms-playwright')
  const cands = []
  if (existsSync(pw)) for (const d of readdirSync(pw).filter(d => d.startsWith('chromium-')).sort().reverse())
    cands.push(join(pw, d, 'chrome-win64', 'chrome.exe'))
  cands.push('C:/Program Files/Google/Chrome/Application/chrome.exe',
             'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')
  return cands.find(existsSync)
}

function findFfmpeg() {
  try { execFileSync('ffmpeg', ['-version'], { stdio: 'ignore' }); return 'ffmpeg' } catch {}
  const conda = join(homedir(), 'anaconda3', 'envs')
  if (existsSync(conda)) for (const e of readdirSync(conda)) {
    const p = join(conda, e, 'Library', 'bin', 'ffmpeg.exe'); if (existsSync(p)) return p
  }
  throw new Error('ffmpeg not found')
}

const { chromium } = findDriver()
const browser = await chromium.launch({ headless: true, executablePath: findBrowser() })
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
await page.goto(pathToFileURL(resolve(html)).href + '?render')
await page.evaluate(() => document.fonts.ready)
await page.waitForTimeout(800)
const total = Number(await page.evaluate(() => document.body.dataset.total))
if (!total) throw new Error('page does not set document.body.dataset.total')
const dir = mkdtempSync(join(tmpdir(), 'gif-'))
const canvas = page.locator('canvas').first()
for (let i = 0; i < total; i++) {
  await page.evaluate(i => { document.body.dataset.frame = i; document.dispatchEvent(new Event('drawframe')) }, i)
  await canvas.screenshot({ path: join(dir, `f${String(i).padStart(4, '0')}.png`) })
}
await browser.close()
execFileSync(findFfmpeg(), ['-v', 'error', '-y', '-framerate', String(fps), '-i', join(dir, 'f%04d.png'),
  '-vf', 'split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle',
  '-loop', '0', out])
rmSync(dir, { recursive: true, force: true })
console.log(`${out}: ${total} frames at ${fps} fps, ${(statSync(out).size / 1024).toFixed(0)} KB`)
