const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { performance } = require('node:perf_hooks');

const films = { before: 'kodak_portra_400', after: 'kodak_ektar_100' };
const paper = 'kodak_portra_endura';
const effects = ['Lens Diffusion', 'Grain', 'Halation', 'DIR Couplers', 'Print Diffusion', 'Glare'];
const url = 'https://getnegs.com/try/';
const digest = bytes => createHash('sha256').update(bytes).digest('hex');

async function main() {
  const [sources, output, playwright, executablePath, ...flags] = process.argv.slice(2);
  if (!sources || !output || !playwright || !executablePath) {
    throw new Error('Usage: node export_negs_same_exposure.cjs SOURCES OUTPUT PLAYWRIGHT EDGE [--chart] [--manual-exposure]');
  }
  const supported = ['--chart', '--manual-exposure'];
  assert.ok(flags.every(flag => supported.includes(flag)), 'Unknown export mode');
  const chart = flags.includes('--chart');
  const manualExposure = flags.includes('--manual-exposure');
  const names = chart ? ['chart'] : ['DSC_2498', 'IMG_0316', 'IMG_4416'];
  const extension = chart ? 'png' : 'dng';
  const sourceType = chart ? 'generated-srgb-chart' : 'signature-edits';
  const { chromium } = require(path.resolve(playwright));
  const catalog = JSON.parse(await fs.readFile(path.join(sources, 'catalog.json'), 'utf8'));
  for (const name of names) {
    const entry = catalog.samples.find(row => row.id === name);
    const data = await fs.readFile(path.join(sources, `${name}.${extension}`));
    assert.equal(entry.source, sourceType);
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
    const receipt = { url, browser: browser.version(), films, paper, disabled: effects, manualExposure, identities, files: {} };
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
        await page.locator('#file').setInputFiles(path.resolve(sources, `${name}.${extension}`));
        await page.getByRole('button', { name: 'Crop', exact: true }).waitFor();
        await page.locator('#panes').getByRole('tab', { name: 'Lab' }).click();
        const orderedFilms = Object.entries(films);
        if (round === 'b') orderedFilms.reverse();
        for (const [role, film] of orderedFilms) {
          await page.locator('#film').selectOption(film, { force: true });
          await page.getByRole('button', { name: 'Reset Adjustments', exact: true }).click();
          if (manualExposure) {
            await page.locator('#panes').getByRole('tab', { name: 'Prep' }).click();
            if (!chart) {
              const match = page.locator('label').filter({ hasText: /^Match camera brightness/u })
                .locator('input[type=checkbox]');
              await match.uncheck();
              assert.equal(await match.isChecked(), false);
            }
            const auto = page.locator('label').filter({ hasText: /^Auto exposure/u }).locator('input[type=checkbox]');
            await auto.uncheck();
            assert.equal(await auto.isChecked(), false);
            await page.locator('#panes').getByRole('tab', { name: 'Lab' }).click();
          }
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
          if (chart) {
            const [lut] = await Promise.all([
              page.waitForEvent('download', { timeout: 30000 }),
              (async () => {
                await page.getByRole('button', { name: 'More', exact: true }).click();
                await page.locator('#export-lut').click();
              })(),
            ]);
            assert.ok(lut.suggestedFilename().endsWith('.cube'), lut.suggestedFilename());
            const nameOnDisk = `chart-${role}.cube`;
            const fileOnDisk = path.join(directory, nameOnDisk);
            await lut.saveAs(fileOnDisk);
            const lutBytes = await fs.readFile(fileOnDisk);
            const lutHash = digest(lutBytes);
            if (round === 'a') receipt.files[nameOnDisk] = { bytes: lutBytes.length, sha256: lutHash };
            else receipt.files[nameOnDisk].reverseSha256 = lutHash;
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
