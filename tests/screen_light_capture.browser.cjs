const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs/promises");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { setTimeout: delay } = require("node:timers/promises");

const [browser, output] = process.argv.slice(2);
assert(browser && output, "Usage: node tests/screen_light_capture.browser.cjs EDGE_EXE NEW_OUTPUT_DIR");

async function waitFor(read, timeout = 5000) {
    const limit = Date.now() + timeout;
    do {
        try {
            const value = await read();
            if (value) return value;
        } catch (error) {
            if (error.code !== "ENOENT" && !(error instanceof TypeError)) throw error;
        }
        await delay(50);
    } while (Date.now() < limit);
    throw new Error("Timed out waiting for browser state");
}

async function main() {
    const pagePath = path.resolve("experimental/adaptive-reference-20261113/screen-light-capture.html");
    await fs.access(pagePath);
    await fs.mkdir(output);
    const profile = path.resolve(output, "browser-profile");
    const child = spawn(browser, [
        "--headless=new", "--no-first-run", "--disable-background-networking",
        "--remote-debugging-port=0", "--window-size=800,600",
        "--force-color-profile=srgb", "--user-data-dir=" + profile, "about:blank",
    ], { stdio: "ignore" });
    let socket;

    try {
        const portFile = await waitFor(() => fs.readFile(path.join(profile, "DevToolsActivePort"), "utf8"));
        const targets = await (await fetch("http://127.0.0.1:" + portFile.split("\n")[0] + "/json/list")).json();
        socket = new WebSocket(targets.find((target) => target.type === "page").webSocketDebuggerUrl);
        await new Promise((resolve, reject) => {
            socket.addEventListener("open", resolve, { once: true });
            socket.addEventListener("error", reject, { once: true });
        });
        const pending = new Map();
        let commandId = 0;
        socket.addEventListener("message", (event) => {
            const reply = JSON.parse(event.data);
            const request = pending.get(reply.id);
            if (!request) return;
            pending.delete(reply.id);
            if (reply.error) request.reject(new Error(reply.error.message));
            else request.resolve(reply.result);
        });
        function send(method, params = {}) {
            return new Promise((resolve, reject) => {
                const id = ++commandId;
                pending.set(id, { resolve, reject });
                socket.send(JSON.stringify({ id, method, params }));
            });
        }
        async function evalPage(expression) {
            const result = await send("Runtime.evaluate", {
                expression, awaitPromise: true, userGesture: true, returnByValue: true,
            });
            assert(!result.exceptionDetails, result.exceptionDetails?.text);
            return result.result.value;
        }
        await send("Page.navigate", { url: pathToFileURL(pagePath).href });
        await waitFor(() => evalPage("document.readyState === 'complete' && Boolean(document.querySelector('#start'))"));
        await send("Page.bringToFront");
        await send("Emulation.setFocusEmulationEnabled", { enabled: true });
        await evalPage("document.querySelector('#start').click()");

        const expected = [
            ["settling", "rgb(224, 224, 224)", 0],
            ["A", "rgb(224, 224, 224)", 3000],
            ["B", "rgb(244, 221, 185)", 7000],
            ["A2", "rgb(224, 224, 224)", 11000],
        ];
        for (const [phase, color] of expected) {
            const state = await waitFor(() => evalPage(`(() => {
              const light = document.querySelector("#light");
              return light.dataset.phase === ${JSON.stringify(phase)} && {
                color: getComputedStyle(light).backgroundColor,
                fullscreen: document.fullscreenElement === light,
                workspaceHidden: document.querySelector("#setup").hidden
              };
            })()`), 5500);
            assert.deepEqual(state, { color, fullscreen: true, workspaceHidden: true });
            const shot = await send("Page.captureScreenshot", { format: "png" });
            await fs.writeFile(path.join(output, phase + ".png"), Buffer.from(shot.data, "base64"));
        }
        const readReport = () => evalPage("JSON.parse(document.querySelector('#receipt').textContent || 'null')");
        const report = await waitFor(readReport, 5500);
        assert.equal(report.outcome, "complete");
        assert.deepEqual(report.phases.map((phase) => phase.name), expected.map(([phase]) => phase));
        for (const [index, [, , elapsed]] of expected.entries()) {
            assert(Math.abs(report.phases[index].elapsedMs - elapsed) < 400, "Transition timing differs");
        }
        assert(Math.abs(report.elapsedMs - 15000) < 400, "Completion timing differs");
        await waitFor(() => evalPage("document.fullscreenElement === null"));
        await evalPage("document.querySelector('#start').click()");
        await waitFor(() => evalPage("document.fullscreenElement !== null"));
        await evalPage("document.exitFullscreen()");
        const aborted = await waitFor(readReport);
        assert.equal(aborted.outcome, "interrupted");
        assert.deepEqual(aborted.phases.map((phase) => phase.name), ["settling"]);
        await delay(3300);
        assert.deepEqual(await readReport(), aborted);
        assert(await evalPage("!document.querySelector('#start').disabled"));
        await fs.writeFile(path.join(output, "report.json"), JSON.stringify({ report, aborted }, null, 2) + "\n");
        console.log("Verified full-screen colors, the complete 15-second sequence, exit, and clean restart");
    } finally {
        socket?.close();
        child.kill();
    }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
