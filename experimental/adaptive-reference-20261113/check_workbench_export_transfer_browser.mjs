import { spawn } from 'node:child_process';
import { createReadStream } from 'node:fs';
import { readFile, stat, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { join, resolve } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';

const [chrome, input, dataArg] = process.argv.slice(2);
const data = resolve(dataArg);
const base = resolve(input);
const server = createServer(async (req, res) => {
    const name = req.url.slice(1);
    if (name === '') {
        res.writeHead(200, { 'Content-Type': 'text/html' });
        res.end('<!doctype html><meta charset="utf-8"><title>Export color check</title>');
        return;
    }
    if (!/^(?:0804|1831)-(?:0|80)(?:-explicit|-preview|-srgb-tag)?\.(?:mp4|png)$/.test(name)) {
        res.writeHead(404).end();
        return;
    }
    const path = join(base, name);
    const { size } = await stat(path);
    const type = name.endsWith('.png') ? 'image/png' : 'video/mp4';
    const range = /^bytes=(\d+)-(\d*)$/.exec(req.headers.range ?? '');
    const start = range ? Number(range[1]) : 0;
    const end = range && range[2] ? Math.min(Number(range[2]), size - 1) : size - 1;
    if (start > end) {
        res.writeHead(416, { 'Content-Range': `bytes */${size}` }).end();
        return;
    }
    res.writeHead(range ? 206 : 200, {
        'Content-Type': type, 'Content-Length': end - start + 1, 'Accept-Ranges': 'bytes',
        ...(range && { 'Content-Range': `bytes ${start}-${end}/${size}` }),
    });
    createReadStream(path, { start, end }).pipe(res);
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const child = spawn(chrome, ['--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--remote-debugging-port=0', `--user-data-dir=${data}`, `http://127.0.0.1:${server.address().port}/`],
    { stdio: 'ignore', windowsHide: true });

async function target() {
    for (let attempts = 0; attempts < 100; attempts++) {
        try {
            const port = (await readFile(join(data, 'DevToolsActivePort'), 'utf8')).split(/\s/)[0];
            const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
            const page = pages.find(p => p.url.startsWith(`http://127.0.0.1:${server.address().port}`));
            if (page) return page.webSocketDebuggerUrl;
        } catch (error) {
            if (!['ENOENT', 'EPERM'].includes(error.code) && !(error instanceof TypeError)) throw error;
        }
        await delay(100);
    }
    throw new Error('Chrome did not open the test origin');
}

async function capture() {
    function event(element, name) {
        return new Promise((resolve, reject) => {
            element.addEventListener(name, resolve, { once: true });
            element.addEventListener('error', () => reject(new Error(`Media error for ${element.src}`)), { once: true });
        });
    }
    function rgb(element, width, height) {
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const context = canvas.getContext('2d', { colorSpace: 'srgb' });
        context.drawImage(element, 0, 0);
        return context.getImageData(0, 0, width, height).data;
    }
    const rows = {};
    for (const id of ['0804-0', '0804-80', '1831-0', '1831-80']) {
        const image = new Image();
        image.src = `${id}-preview.png`;
        await image.decode();
        const { naturalWidth: w, naturalHeight: h } = image;
        const expected = rgb(image, w, h);
        rows[id] = {};
        for (const suffix of ['', '-srgb-tag', '-explicit']) {
            const video = document.createElement('video');
            video.muted = true;
            const loaded = event(video, 'loadeddata');
            video.src = `${id}${suffix}.mp4`;
            await loaded;
            const sought = event(video, 'seeked');
            video.currentTime = 1;
            await sought;
            if (video.videoWidth !== w || video.videoHeight !== h) throw new Error('Frame dimensions changed');
            const actual = rgb(video, w, h);
            let absolute = 0, signed = 0;
            for (let p = 0; p < actual.length; p += 4) {
                for (let channel = 0; channel < 3; channel++) {
                    const delta = actual[p + channel] - expected[p + channel];
                    absolute += Math.abs(delta);
                    signed += delta;
                }
            }
            rows[id][suffix || 'legacy'] = { mae: absolute / (w * h * 3), delta: signed / (w * h * 3) };
            video.removeAttribute('src');
            video.load();
        }
    }
    return { browser: navigator.userAgent, rows };
}

let socket;
try {
    socket = new WebSocket(await target());
    const result = await new Promise((resolve, reject) => {
        const timeout = setTimeout(() => reject(new Error('Canvas sampling timed out')), 40000);
        socket.addEventListener('error', () => { clearTimeout(timeout); reject(new Error('Chrome connection failed')); });
        socket.addEventListener('message', ({ data }) => {
            const reply = JSON.parse(data);
            if (reply.id !== 1) return;
            clearTimeout(timeout);
            if (reply.error || reply.result.exceptionDetails) {
                reject(new Error(JSON.stringify(reply.error ?? reply.result.exceptionDetails)));
            } else {
                resolve(reply.result.result.value);
            }
        });
        socket.addEventListener('open', () => socket.send(JSON.stringify({
            id: 1, method: 'Runtime.evaluate', params: {
                expression: `(${capture})()`, awaitPromise: true, returnByValue: true,
            },
        })));
    });
    await writeFile(join(base, 'chrome.json'), JSON.stringify(result, null, 2) + '\n', { flag: 'wx' });
    console.log(JSON.stringify(result));
} finally {
    socket?.close();
    child.kill();
    server.close();
}
