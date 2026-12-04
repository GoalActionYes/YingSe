import {readFileSync} from "node:fs";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {stdout} from "node:process";

const [source, stops] = process.argv.slice(2);
const exposures = stops.split(",").map(Number);
if (!exposures.length || exposures.length > 33 || exposures.some(ev => !Number.isFinite(ev) || Math.abs(ev) > 2)) {
    throw new RangeError("Unexpected exposure grid");
}
const {renderImage} = await import(pathToFileURL(resolve(source, "src/render.ts")).href);

// Publication-era defaults, with the photographer's max-exposure and shoulder overrides.
const settings = {
    monochrome: false,
    vividness: 1.3,
    inset: [0.25, 0.25, 0.175],
    tilt: [0.25, -0.25, -0.25],
    camera: {minExposure: -10, maxExposure: 0.75},
    display: {minExposure: -10, maxExposure: 0},
    middleGray: 0.18,
    contrast: 1.5,
    toe: 0,
    shoulder: 1,
};
const rgb = readFileSync(0);
if (!rgb.length || rgb.length % 3) {
    throw new RangeError("Expected an RGB8 stream");
}

const inverseGamma = Float32Array.from({length: 256}, (_, value) => {
    const x = value / 255;
    return x >= 0.04045 ? ((x + 0.055) / 1.055) ** 2.4 : x / 12.92;
});
const linear = Float32Array.from(rgb, value => inverseGamma[value]);
for (const ev of exposures) {
    const gain = 2 ** ev;
    const scene = Float32Array.from(linear, value => value * gain);
    renderImage(scene, settings);
    const result = Buffer.allocUnsafe(scene.length);
    for (let i = 0; i < scene.length; i++) {
        const x = scene[i];
        if (!Number.isFinite(x) || x < -1e-6 || x > 1 + 1e-6) {
            throw new RangeError("Author renderer returned an invalid channel");
        }
        const display = x >= 0.0031308 ? 1.055 * x ** (1 / 2.4) - 0.055 : 12.92 * x;
        result[i] = Math.max(0, Math.min(255, Math.round(display * 255)));
    }
    if (!stdout.write(result)) {
        await new Promise(resolve => stdout.once("drain", resolve));
    }
}
