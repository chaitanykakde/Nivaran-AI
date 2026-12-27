import sharp from "sharp";
import { readdir, readFile, writeFile, mkdir } from "node:fs/promises";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import path from "node:path";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const source = path.join(root, "public/images"),
  out = path.join(source, "optimized");
await mkdir(out, { recursive: true });
const manifest = {};
let originals = 0,
  optimized = 0;
for (const file of (await readdir(source))
  .filter((f) => /\.(png|jpg)$/.test(f))
  .sort()) {
  const input = await readFile(path.join(source, file));
  const meta = await sharp(input).metadata();
  const emblem = file.includes("emblem");
  const widths = emblem
    ? [64, 128, 256]
    : [640, 1280, 1920].filter((w) => w <= meta.width);
  if (!widths.length) widths.push(meta.width);
  const variants = [];
  for (const width of widths) {
    const data = await sharp(input)
      .rotate()
      .resize({ width, withoutEnlargement: true })
      .webp({ quality: emblem ? 86 : 78, effort: 5 })
      .toBuffer();
    const hash = createHash("sha256").update(data).digest("hex").slice(0, 12);
    const name = `${path.parse(file).name}-${width}-${hash}.webp`;
    await writeFile(path.join(out, name), data);
    variants.push({ src: `/images/optimized/${name}`, width });
    if (width === widths.at(-1)) optimized += data.length;
  }
  originals += input.length;
  manifest[`/images/${file}`] = {
    src: variants.at(-1).src,
    srcSet: variants.map((v) => `${v.src} ${v.width}w`).join(", "),
  };
}
await writeFile(
  path.join(root, "src/image-assets.json"),
  JSON.stringify(manifest, null, 2) + "\n",
);
await sharp(path.join(source, "nwcmc-emblem.png"))
  .resize({ width: 48 })
  .webp({ quality: 85 })
  .toFile(path.join(root, "public/favicon.webp"));
console.log(
  `Image delivery: ${(originals / 1024).toFixed(0)} KB originals → ${(optimized / 1024).toFixed(0)} KB largest WebP variants (${Math.round((1 - optimized / originals) * 100)}% smaller).`,
);
