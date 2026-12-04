// Browser regression for the local, two-case reference intent review.
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {createHash} = require('node:crypto');

async function labels(page) {
  for (const image of await page.locator('#pictures img').all()) {
    await image.evaluate(node => node.decode());
  }
  return page.locator('#pictures figcaption').allTextContents();
}

async function exportAnswers(page) {
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', {name: '导出已保存的回答'}).click(),
  ]);
  return JSON.parse(await fs.readFile(await download.path(), 'utf8'));
}

async function verifyCase(page, notes, scores) {
  assert.deepEqual(await labels(page), ['目标原图', '参考成片']);
  await page.getByRole('button', {name: '查看大图 目标原图'}).click();
  assert.ok(await page.getByRole('dialog').isVisible());
  assert.equal(await page.locator('#detail-image').getAttribute('alt'), '目标原图');
  await page.keyboard.press('Escape');
  assert.ok(!(await page.getByRole('dialog').isVisible()));
  await page.locator('#prefer').fill(notes[0]);
  await page.locator('#protect').fill(notes[1]);
  await page.getByRole('button', {name: '保存并看参考原片'}).click();
  assert.deepEqual(await labels(page), ['目标原图', '参考原片', '参考成片']);
  assert.ok((await page.locator('#intent').textContent()).includes(notes[0]));
  const part = await exportAnswers(page);
  assert.equal(part.answers.at(-1).initial.transfer, notes[0]);
  assert.equal(part.answers.at(-1).after_reference_original, undefined);
  await page.locator('#changed').selectOption(notes[2]);
  await page.locator('#reason').fill(notes[3]);
  await page.getByRole('button', {name: '保存并看成片'}).click();
  assert.deepEqual(await labels(page), ['目标原图', '参考成片', '结果一', '结果二']);
  if (notes[3]) assert.ok((await page.locator('#intent').textContent()).includes(notes[3]));
  await page.locator('#carried').selectOption(scores[0]);
  await page.locator('#preserved').selectOption(scores[1]);
  await page.locator('#observed').fill(scores[2]);
}

async function main() {
  const [directory, executablePath, playwrightModule, evidence] = process.argv.slice(2).map(item => path.resolve(item));
  const {chromium} = require(playwrightModule);
  const uri = pathToFileURL(path.join(directory, '看图复核.html')).href;
  const manifest = await fs.readFile(path.join(directory, '本机对照身份.json'));
  const material = createHash('sha256').update(manifest).digest('hex');
  const browser = await chromium.launch({executablePath});
  try {
    const requests = [];
    const errors = [];
    const first = await browser.newContext({acceptDownloads: true, viewport: {width: 1280, height: 900}});
    try {
      const page = await first.newPage();
      page.on('request', request => {
        if (/^https?:/i.test(request.url())) requests.push(request.url());
      });
      page.on('pageerror', error => errors.push(String(error)));
      await page.goto(uri);
      assert.ok(await page.locator('#download').isDisabled());
      await fs.mkdir(evidence);
      await page.screenshot({path: path.join(evidence, 'first-step.png'), fullPage: true});
      await page.locator('#prefer').fill('  ');
      await page.locator('#protect').fill('  ');
      await page.locator('#continue').click();
      assert.deepEqual(await labels(page), ['目标原图', '参考成片']);
      await verifyCase(page, ['TEST 暖色', 'TEST 保留浅墙', 'yes', 'TEST 看清调色方向'],
        ['both', 'unsure', 'TEST 结果区别']);
      await page.screenshot({path: path.join(evidence, 'compare-step.png'), fullPage: true});
      await page.locator('#continue').click();
      await page.setViewportSize({width: 390, height: 844});
      await verifyCase(page, ['TEST 不知道', 'TEST 皮肤', 'unsure', ''],
        ['neither', 'result2', '']);
      const result1 = await page.getByRole('button', {name: '查看大图 结果一'}).boundingBox();
      const result2 = await page.getByRole('button', {name: '查看大图 结果二'}).boundingBox();
      assert.equal(result1.y, result2.y);
      assert.ok(result1.x < result2.x && result2.x + result2.width <= 390);
      await page.locator('#continue').click();
      const final = await exportAnswers(page);
      assert.equal(final.completed_cases, 2);
      assert.equal(final.material_sha256, material);
      assert.deepEqual(final.answers[0].initial, {transfer: 'TEST 暖色', preserve: 'TEST 保留浅墙'});
      assert.deepEqual(final.answers[0].after_reference_original, {changed: 'yes', reason: 'TEST 看清调色方向'});
      assert.deepEqual(final.answers[0].rendered, {transfer: 'both', preserve: 'unsure', note: 'TEST 结果区别'});
      assert.deepEqual(final.answers[1].rendered, {transfer: 'neither', preserve: 'result2', note: ''});
      assert.equal(requests.length, 0);
      assert.equal(errors.length, 0);
    } finally {
      await first.close();
    }
    const clean = await browser.newPage();
    await clean.goto(uri);
    assert.ok(await clean.locator('#download').isDisabled());
    assert.deepEqual(await labels(clean), ['目标原图', '参考成片']);
    await fs.writeFile(path.join(evidence, 'browser-result.json'), JSON.stringify({
      material_sha256: material, browser: browser.version(), cases: 2,
      initialized_empty: true, reveal_order_verified: true, whitespace_rejected: true,
      partial_export_verified: true, final_export_verified: true, large_image_verified: true, mobile_comparison_verified: true,
      preserves_both_neither_unsure: true, fresh_context_empty: true,
      external_requests: requests.length, page_errors: errors.length, scope: 'automated test',
    }, null, 2) + '\n', 'utf8');
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  process.stderr.write(String(error) + '\n');
  process.exitCode = 1;
});
