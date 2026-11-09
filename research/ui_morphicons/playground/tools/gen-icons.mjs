// 生成 js/icons.js：从 ../icons-lucide/*.svg（lucide-static@0.544.0 官方数据）
// 提取完整 SVG markup，写入 ESM 模块。
// 运行：node tools/gen-icons.mjs
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join, relative } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const srcDir = join(here, "..", "..", "icons-lucide");
const outFile = join(here, "..", "js", "icons.js");

const entries = [];
for (const f of readdirSync(srcDir).sort()) {
  if (!f.endsWith(".svg")) continue;
  let svg = readFileSync(join(srcDir, f), "utf8");
  // 去掉许可注释与多余空白（许可声明保留在本文件头部与本注释中）
  svg = svg.replace(/<!--[\s\S]*?-->/g, "").trim();
  svg = svg.replace(/>\s+</g, "><").replace(/\s*\n\s*/g, " ");
  entries.push(`  ${JSON.stringify(f.replace(/\.svg$/, ""))}: ${JSON.stringify(svg)},`);
}

const banner = `// RE.0 Morphicons Playground — 图标数据
// 来源：lucide-static@0.544.0 官方 SVG（https://unpkg.com/lucide-static@0.544.0/icons/）
// 许可证：ISC（Lucide）。使用 Morphicons svgToIcon 适配器在运行时转换为 IconNode。
// 本文件由 tools/gen-icons.mjs 生成，请勿手工编辑；重新生成：node tools/gen-icons.mjs
`;

writeFileSync(
  outFile,
  `${banner}// prettier-ignore\nexport const LUCIDE_SVG = {\n${entries.join("\n")}\n};\n`,
);
console.log(`OK: ${entries.length} icons -> ${relative(process.cwd(), outFile)}`);
