
/* Use Lumière's published, offline export path with two fixed research RAWs. */
const { createHash } = require('node:crypto');
const { createServer } = require('node:http');
const { readFile, mkdir, writeFile } = require('node:fs/promises');
const path = require('node:path');

const TOOL = {
    '/': ['index.html', 'text/html', '2733df868e1d2f763671e6d59cf85ae4771403be777de1cb46516e544782ece0'],
    '/assets/index-DDKDQ902.js': ['assets/index-DDKDQ902.js', 'text/javascript',
        '6ea6dc6432999ac5762bfccb7d5e2881f0c6a1cf95ec0ef47967af7c95251945'],
    '/assets/index-DkyP1XVT.css': ['assets/index-DkyP1XVT.css', 'text/css',
        'a0b480d44a8ce2dd3c1817d79c68c045ee896ddf6c8a2aa216265d20562f2e9d'],
    '/assets/rawcore_bg-B3qNBzjh.wasm': ['assets/rawcore_bg-B3qNBzjh.wasm', 'application/wasm',
        '7a776cb2c015d2a30b95920c46054fbd44de038c71562e94f00fb1839f931009'],
};
const PORTRAITS = {
    home: ['home.ARW', 'dd5c2d43dda3aca84db1420e9ad403904d737e498e45da6f7904487d45839044'],
    statue: ['statue.NEF', '3b86ca1cb99687a76266010619ec9d21a945ffc0551ef550f9e74ac3396f8e77'],
};
const STATES = { clean: null, portra: 'kodak-portra-400', velvia: 'fuji-velvia-50' };

function digest(bytes) {
    return createHash('sha256').update(bytes).digest('hex');
}

async function load(dir, filename, hash) {
    const data = await readFile(path.join(dir, filename));
    if (digest(data) !== hash) throw new Error('Frozen file changed: ' + filename);
    return data;
}

async function startServer(toolDir, sourceDir) {
    const files = {};
    for (const [url, [name, type, hash]] of Object.entries(TOOL)) {
        files[url] = [type, await load(toolDir, name, hash)];
    }
    for (const [name, [filename, hash]] of Object.entries(PORTRAITS)) {
        files['/photo/' + filename] = ['application/octet-stream', await load(sourceDir, filename, hash)];
    }
    const server = createServer((req, res) => {
        const file = files[req.url];
        if (!file || req.method !== 'GET') return res.writeHead(404).end();
        const [type, content] = file;
        res.writeHead(200, {'content-type': type, 'content-length': content.length}).end(content);
    });
    await new Promise((resolve, reject) => {
        server.once('error', reject);
        server.listen(0, '127.0.0.1', resolve);
    });
    return [server, 'http://127.0.0.1:' + server.address().port];
}

function observePreDisplay() {
    const api = WebGL2RenderingContext.prototype;
    const shaderSource = api.shaderSource;
    const readPixels = api.readPixels;
    const marker = 'vec3 c = uCsc * max(t.rgb, 0.0);';
    window.yingseDecode = null;
    api.shaderSource = function(shader, source) {
        if (source.includes(marker)) {
            source = source.replace(marker, marker +
                ' if (uProof == 0 && uDither == 0.0) { o = vec4(c, t.a); return; }');
        }
        return shaderSource.call(this, shader, source);
    };
    api.readPixels = function(x, y, width, height, format, type, values, ...tail) {
        const result = readPixels.call(this, x, y, width, height, format, type, values, ...tail);
        if (window.yingseDecode && width === 733 && values instanceof Float32Array &&
            format === this.RGBA && type === this.FLOAT && values.length >= width * height * 4) {
            window.yingseDecode.push({height, values: values.slice(0, width * height * 4)});
        }
        return result;
    };
}
async function shots(page, filename, decisions, output, name, overrides, mode) {
    await page.evaluate(async source => {
        window.__lum_ready = false;
        await window.__lum.loadUrl('/photo/' + source);
    }, filename);
    await page.waitForFunction(() => window.__lum_ready === true, null, {timeout: 65000});
    await page.waitForTimeout(800);
    const opening = await page.evaluate(() => window.__lum.getState());
    const frames = {};
    for (const [label, stock, offset] of decisions) {
        const result = await page.evaluate(async ({opening, stock, offset, overrides, mode}) => {
            const api = window.__lum;
            api.patch({...opening, ...overrides, filmStockId: stock, grainSeed: 314159,
                exposureEv: opening.exposureEv + offset});
            await new Promise(resolve => setTimeout(resolve, 400));
            if (mode === 'pre-display') window.yingseDecode = [];
            const blob = await api.exportBlob({format: mode === 'png8' ? 'png8' : 'png16', quality: 95, maxDim: 1100});
            const bmp = await createImageBitmap(blob);
            let payload = blob;
            if (mode === 'pre-display') {
                const chunks = window.yingseDecode;
                window.yingseDecode = null;
                if (bmp.width !== 733 || bmp.height !== 1100 ||
                    chunks.reduce((total, chunk) => total + chunk.height, 0) !== bmp.height) {
                    throw new Error('Unexpected floating-point export extent');
                }
                payload = new Blob(chunks.map(chunk => chunk.values));
            }
            const base64 = await new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = () => resolve(reader.result.split(',')[1]);
                reader.onerror = () => reject(reader.error);
                reader.readAsDataURL(payload);
            });
            return {base64, width: bmp.width, height: bmp.height, state: api.getState()};
        }, {opening, stock, offset, overrides, mode});
        if (result.state.filmStockId !== stock || result.state.exposureEv !== opening.exposureEv + offset
            || Object.entries(overrides).some(([key, value]) => result.state[key] !== value)) {
            throw new Error('Requested controls did not apply: ' + label);
        }
        const extension = mode === 'pre-display' ? '.rgba-f32' : '.png';
        const file = name + '-' + label + extension;
        const buffer = Buffer.from(result.base64, 'base64');
        await writeFile(path.join(output, file), buffer, {flag: 'wx'});
        frames[label] = {file, width: result.width, height: result.height, state: result.state,
            sha256: digest(buffer)};
    }
    return frames;
}

async function main() {
    const [toolDir, sourceDir, output, playwright, edge, ...flags] = process.argv.slice(2);
    const { chromium } = require(path.resolve(playwright));
    await mkdir(output);
    const [server, origin] = await startServer(toolDir, sourceDir);
    let browser;
    try {
        browser = await chromium.launch({executablePath: edge, headless: true,
            args: ['--disable-background-networking', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']});
        const ctx = await browser.newContext({serviceWorkers: 'block'});
        await ctx.route('**/*', route => {
            const url = new URL(route.request().url());
            return url.origin === origin && route.request().method() === 'GET' ? route.continue() : route.abort();
        });
        const page = await ctx.newPage();
        const mode = flags.includes('--pre-display') ? 'pre-display' : flags.includes('--native-16bit') ? 'png16' : 'png8';
        if (mode === 'pre-display') await page.addInitScript(observePreDisplay);
        page.on('pageerror', error => process.stderr.write(error.message + '\n'));
        await page.goto(origin + '/');
        await page.waitForFunction(() => !!window.__lum, null, {timeout: 15000});
        const photos = Object.entries(PORTRAITS);
        const levels = flags.includes('--coverage-bracket') ? [['low-', -1], ['', 0], ['high-', 1]] : [['', 0]];
        const decisions = levels.flatMap(([prefix, offset]) =>
            Object.entries(STATES).map(([label, stock]) => [prefix + label, stock, offset]));
        if (flags.includes('--reverse')) {
            photos.reverse();
            decisions.reverse();
        }
        const overrides = {};
        if (flags.includes('--no-grain')) overrides.grainAmount = 0;
        if (flags.includes('--no-halation')) overrides.halation = 0;
        const results = {};
        for (const [name, [filename]] of photos) {
            results[name] = await shots(page, filename, decisions, output, name, overrides, mode);
        }
        await writeFile(path.join(output, 'receipt.json'),
            JSON.stringify({tool: TOOL, source: PORTRAITS, photos: results}, null, 2) + '\n', {flag: 'wx'});
    } finally {
        if (browser) await browser.close();
        await new Promise(resolve => server.close(resolve));
    }
}

main().catch(error => {
    process.stderr.write(error.stack + '\n');
    process.exitCode = 1;
});
