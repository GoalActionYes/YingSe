const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { performance } = require('node:perf_hooks');

const names = ['DSC_2498', 'IMG_0316', 'IMG_4416'];
const films = { before: 'kodak_portra_400', after: 'kodak_ektar_100' };
const paper = 'kodak_portra_endura';
const effects = ['Lens Diffusion', 'Grain', 'Halation', 'DIR Couplers', 'Print Diffusion', 'Glare'];
const url = 'https://getnegs.com/try/';
const digest = bytes => createHash('sha256').update(bytes).digest('hex');

async function main() {
  const [sources, output, playwright, executablePath] = process.argv.slice(2);
  if (!sources || !output || !playwright || !executablePath) {
    throw new Error('Usage: node export_negs_same_exposure.cjs SOURCES OUTPUT PLAYWRIGHT EDGE');
  }
  const { chromium } = require(path.resolve(playwright));
  const catalog = JSON.parse(await fs.readFile(path.join(sources, 'catalog.json'), 'utf8'));
  for (const name of names) {
    const entry = catalog.samples.find(row => row.id === name);
    const data = await fs.readFile(path.join(sources, `${name}.dng`));
    assert.equal(entry.source, 'signature-edits');
    assert.equal(data.length, entry.bytes);
    assert.equal(digest(data), entry.sha256);
  }
  const start = performance.now();
  await fs.mkdir(output);
  const browser = await chromium.launch({ executablePath, headless: true });
  try {
    const runtime = {};
    const identities = {};
    for (const row of catalog.samples.filter(item => names.includes(item.id))) {
      identities[row.id] = { bytes: row.bytes, sha256: row.sha256, width: row.width, height: row.height };
    }
    const receipt = { url, browser: browser.version(), films, paper, disabled: effects, identities, files: {} };
    for (const round of ['a', 'b']) {
      const directory = path.join(output, round);
      await fs.mkdir(directory);
      const orderedNames = round === 'a' ? names : [...names].reverse();
      for (const name of orderedNames) {
        const context = await browser.newContext({ locale: 'en-US', acceptDownloads: true });
        await context.route('**/*', route => {
          const request = route.request();
          const permitted = new URL(request.url()).hostname === 'getnegs.com'
            && ['GET', 'HEAD'].includes(request.method());
          return permitted ? route.continue() : route.abort();
        });
        const page = await context.newPage();
        page.setDefaultTimeout(30000);
        page.on('response', response => {
          const location = new URL(response.url());
          if (/\.wasm$/u.test(location.pathname)) {
            runtime[location.pathname] = response.headers().etag ?? null;
          }
        });
        await page.goto(url, { waitUntil: 'load' });
        await page.getByRole('button', { name: 'Not now', exact: true }).click();
        await page.locator('#file').setInputFiles(path.resolve(sources, `${name}.dng`));
        await page.getByRole('button', { name: 'Crop', exact: true }).waitFor();
        await page.locator('#panes').getByRole('tab', { name: 'Lab' }).click();
        const orderedFilms = Object.entries(films);
        if (round === 'b') orderedFilms.reverse();
        for (const [role, film] of orderedFilms) {
          await page.locator('#film').selectOption(film, { force: true });
          await page.getByRole('button', { name: 'Reset Adjustments', exact: true }).click();
          await page.locator('#scan-film').uncheck();
          await page.locator('#paper').selectOption(paper, { force: true });
          for (const effect of effects) {
            await page.getByLabel(effect, { exact: true }).uncheck();
          }
          const panels = await page.locator('.scroll input, .scroll select').evaluateAll(controls =>
            controls.filter(control => control.id !== 'film' && control.type !== 'file' && control.type !== 'search')
              .map(control => ({
                id: control.id,
                type: control.type,
                value: control.value,
                checked: control.checked ?? null,
                label: control.getAttribute('aria-label') ?? control.getAttribute('title'),
                group: control.closest('details')?.querySelector('summary span')?.textContent?.trim() ?? null,
                nearby: control.closest('label')?.innerText?.trim() ?? null,
              }))
          );
          assert.equal(await page.locator('#film').inputValue(), film);
          assert.equal(await page.locator('#paper').inputValue(), paper);
          await page.getByText('Developing', { exact: true }).waitFor({ state: 'hidden' });

          const [download] = await Promise.all([
            page.waitForEvent('download', { timeout: 30000 }),
            page.getByRole('button', { name: 'Export', exact: true }).click(),
          ]);
          assert.equal(download.suggestedFilename(), `${name}-${film}.jpg`);
          const filename = `${name}-${role}.jpg`;
          const file = path.join(directory, filename);
          await download.saveAs(file);
          const bytes = await fs.readFile(file);
          assert.equal(bytes.readUInt16BE(0), 0xffd8);
          const hash = digest(bytes);
          if (round === 'a') receipt.files[filename] = { bytes: bytes.length, sha256: hash, settings: panels };
          else {
            receipt.files[filename].reverseSha256 = hash;
            receipt.files[filename].settingsReverse = panels;
          }
          console.log(round, filename, hash);
        }
        await context.close();
      }
    }
    receipt.runtime = runtime;
    receipt.seconds = (performance.now() - start) / 1000;
    await fs.writeFile(path.join(output, 'render-receipt.json'), JSON.stringify(receipt, null, 2) + '\n');
    for (const [filename, entry] of Object.entries(receipt.files)) {
      assert.equal(entry.reverseSha256, entry.sha256, filename);
    }
  } catch (error) {
    console.error(error);
    throw error;
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
