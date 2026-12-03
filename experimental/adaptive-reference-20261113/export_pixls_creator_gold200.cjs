const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { createHash } = require('node:crypto');

const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const url = 'https://getnegs.com/try/?backend=cpu&sw=0';
const stock = { film: 'kodak_gold_200', paper: 'kodak_ultra_endura' };
const whiteBalance = { mode: 'daylight', temperature: 5500, tint: 1 };

function checkCreatorSettings(state, recipe) {
  const params = state.params;
  assert.equal(params.io.scan_film, false);
  assert.equal(params.enlarger.illuminant, recipe.simulation.print_illuminant);
  for (const key of ['print_exposure', 'print_exposure_compensation']) {
    assert.equal(params.enlarger[key], recipe.simulation[key], key);
  }
  for (const key of ['y_filter_shift', 'm_filter_shift']) {
    assert.equal(params.enlarger[key], recipe.simulation['print_' + key], key);
  }
  for (const key of ['preflash_exposure', 'preflash_y_filter_shift', 'preflash_m_filter_shift']) {
    assert.equal(params.enlarger[key], recipe.preflashing[key], key);
  }
  for (const key of ['auto_exposure', 'auto_exposure_method', 'exposure_compensation_ev', 'film_format_mm']) {
    assert.equal(params.camera[key], recipe.camera[key], key);
  }
  assert.deepEqual(params.film_render.base, recipe.film_base);
  assert.equal(params.scanner.white_correction, recipe.scanner.white_correction);
  assert.equal(params.film_render.grain.active, recipe.grain.active);
  assert.equal(params.settings.rgb_to_raw_method, recipe.input_image.rgb_to_raw_method);
}

async function renderPhoto(browser, rawFile, order, recipeText, out, evidence) {
  const context = await browser.newContext({ locale: 'en-US', serviceWorkers: 'block' });
  try {
    await context.route('**/*', route => {
      const request = route.request();
      return !request.postData() && ['GET', 'HEAD'].includes(request.method())
        && new URL(request.url()).hostname === 'getnegs.com' ? route.continue() : route.abort();
    });
    const page = await context.newPage();
    page.on('response', response => {
      const uri = new URL(response.url());
      if (!/\.(wasm|js)$/u.test(uri.pathname)) return;
      const etag = response.headers().etag ?? null;
      if (Object.hasOwn(evidence.runtime, uri.pathname) && evidence.runtime[uri.pathname] !== etag) {
        evidence.runtimeChanges.push(uri.pathname);
      }
      evidence.runtime[uri.pathname] = etag;
    });
    await page.goto(url, { waitUntil: 'load', timeout: 30000 });
    await page.waitForFunction(() => /threads?/u.test(document.querySelector('#engine-info').textContent), null, {timeout: 30000});
    const dismiss = page.getByRole('button', { name: 'Not now', exact: true });
    if (await dismiss.isVisible()) await dismiss.click();
    await page.locator('#file').setInputFiles(path.resolve(rawFile));
    await page.waitForFunction(() => !!globalThis.negs.source()?.current, null, {timeout: 45000});
    await page.evaluate(() => { negs.setMatch(false); negs.setPreviews(false); });
    const name = path.parse(rawFile).name;
    const runs = {};
    for (const phase of order) {
      if (phase === 'on') {
        const passed = await page.evaluate(text => negs.applyPreset(text, 'Creator Gold 200'), recipeText);
        assert.ok(passed, await page.locator('#message').innerText());
      } else {
        await page.evaluate(({stock, whiteBalance}) => {
          negs.start(stock.film, stock.paper, {'io.raw_white_balance': whiteBalance});
        }, { stock, whiteBalance });
      }
      await page.waitForFunction(() => {
        const source = negs.source();
        return source?.current && source.wb.mode === 'daylight' && negs.idle();
      }, null, {timeout: 90000});
      const capture = await page.evaluate(async () => {
        const shot = await negs.read(1024);
        return { width: shot.width, height: shot.height, rgba: new Uint8Array(shot.rgba).toBase64(),
          state: negs.state(), source: negs.source(), engine: document.querySelector('#engine-info').textContent };
      });
      assert.equal(capture.source.raw, true, name);
      assert.deepEqual(capture.source.wb, whiteBalance);
      assert.equal(capture.state.film, stock.film);
      assert.equal(capture.state.paper, stock.paper);
      assert.equal(capture.state.match, null);
      if (phase === 'on') checkCreatorSettings(capture.state, JSON.parse(recipeText));
      const rgba = Buffer.from(capture.rgba, 'base64');
      assert.equal(rgba.length, capture.width * capture.height * 4);
      assert.equal(Math.max(capture.width, capture.height), 1024);
      const filename = name + '-' + phase + '.rgba';
      await fs.writeFile(path.join(out, filename), rgba, {flag:'wx'});
      delete capture.rgba;
      runs[phase] = { ...capture, file: filename, sha256: digest(rgba) };
      console.log(name, phase, capture.width, capture.height);
    }
    return runs;
  } finally {
    await context.close();
  }
}

async function main() {
  const [sources, output, playwright, executablePath] = process.argv.slice(2);
  const manifest = JSON.parse(await fs.readFile(path.join(sources, 'sources.json'), 'utf8'));
  const rawFiles = manifest.filter(row => row.key !== 'presets');
  assert.deepEqual(rawFiles.map(row => row.key), ['home', 'statue']);
  for (const row of rawFiles) {
    const input = await fs.readFile(path.join(sources, row.file));
    assert.equal(input.length, row.bytes);
    assert.equal(digest(input), row.sha256);
  }
  const recipeText = await fs.readFile(path.join(sources, 'creator-gold200.json'), 'utf8');
  assert.equal(digest(recipeText), 'ada2ec3c80958e04b96a6813fc35b19b220fb6c35ac6e1db4fd4072fa6136d2e');
  const { chromium } = require(path.resolve(playwright));
  const browser = await chromium.launch({ executablePath, headless: true });
  const evidence = { url, browser: browser.version(), recipe: digest(recipeText), runtime: {}, runtimeChanges: [], rounds: {} };
  try {
    await fs.mkdir(output);
    for (const reverse of [false, true]) {
      const key = reverse ? 'b' : 'a';
      const folder = path.join(output, key);
      await fs.mkdir(folder);
      evidence.rounds[key] = {};
      const order = reverse ? ['on', 'off'] : ['off', 'on'];
      for (const row of reverse ? [...rawFiles].reverse() : rawFiles) {
        evidence.rounds[key][row.key] = await renderPhoto(browser, path.join(sources, row.file), order, recipeText, folder, evidence);
      }
    }
    assert.deepEqual(evidence.runtimeChanges, []);
    await fs.writeFile(path.join(output, 'receipt.json'), JSON.stringify(evidence, null, 2) + '\n', {flag:'wx'});
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
