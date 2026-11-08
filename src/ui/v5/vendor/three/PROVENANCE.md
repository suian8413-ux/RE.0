# Three.js 本地化交付清单（V5 M1）

**交付日期**：2026-11-08
**目标**：消除 V4 的 unpkg CDN 运行时依赖，V5 三维视口完全离线可用。
**版本**：`three@0.160.0` —— 与 V4.3.1 `src/ui/teeth_viewer_web.html:1789-1790` 的 importmap 完全一致，避免行为差异。
**许可**：MIT（three.js 项目，https://github.com/mrdoob/three.js/blob/master/LICENSE）
**获取方式**：`curl -sSfL https://unpkg.com/three@0.160.0/...`（一次性下载，运行时不再访问外网）
**交付方式**：浏览器原生 ES module + importmap，**不引入 npm / webpack / vite 构建链**，不新增后端路由（复用 V5 现有 `/v5/<path:filename>` 静态规则）。

---

## 文件清单与 SHA-256

| 文件 | 字节 | SHA-256 | 来源 URL |
|---|---:|---|---|
| `three.module.js` | 1,272,972 | `76dea8151bc9352aef3528b4262e249b2604f62543828328db978d060d61a495` | `https://unpkg.com/three@0.160.0/build/three.module.js` |
| `addons/controls/TrackballControls.js` | 17,409 | `413ed6a4fe187db7622717222318adba7c98866398aa3d49755ff1c01f5bcacc` | `https://unpkg.com/three@0.160.0/examples/jsm/controls/TrackballControls.js` |
| `addons/loaders/GLTFLoader.js` | 108,522 | `d073b438e6a07e1359741dd5d6c76c953420cc0d4fd84eb1bdde94315540e6a3` | `https://unpkg.com/three@0.160.0/examples/jsm/loaders/GLTFLoader.js` |
| `addons/loaders/STLLoader.js` | 10,029 | `896d006a48b8f125385a485ccae154dadee801a953f0b45ceffe7ddd8a29ca93` | `https://unpkg.com/three@0.160.0/examples/jsm/loaders/STLLoader.js` |
| `addons/loaders/OBJLoader.js` | 21,175 | `022e0334f837c60506276e136faf3e54b21b20aea672eed4a0c50651d4fc0a5d` | `https://unpkg.com/three@0.160.0/examples/jsm/loaders/OBJLoader.js` |
| `addons/utils/BufferGeometryUtils.js` | 31,906 | `9be041e96308775d00e2695cc607645b9a9b64fd7c0e759dd8f7c00a8d92becb` | `https://unpkg.com/three@0.160.0/examples/jsm/utils/BufferGeometryUtils.js` |

合计 **1,460,013 字节 ≈ 1.39 MiB**。

### 依赖闭包核查

对 `addons/**` 全量 grep 相对 import：

```bash
grep -rhn "from '\./\|from '\.\./\|from \"\./\|from \"\.\./" addons/ | sort -u
# 68:import { toTrianglesDrawMode } from '../utils/BufferGeometryUtils.js';
```

**唯一相对依赖**是 GLTFLoader → `../utils/BufferGeometryUtils.js`，已一并交付。其余 addon 只 `import ... from 'three'`（由 importmap 解析到同目录 `three.module.js`）。闭包完整。

---

## importmap 契约

```html
<script type="importmap">
{
  "imports": {
    "three": "/v5/vendor/three/three.module.js",
    "three/addons/": "/v5/vendor/three/addons/"
  }
}
</script>
```

`import { TrackballControls } from 'three/addons/controls/TrackballControls.js'` → `/v5/vendor/three/addons/controls/TrackballControls.js`。

---

## 与 V4 的对应关系

| V4（`teeth_viewer_web.html`） | V5 本地文件 |
|---|---|
| `three` → unpkg `build/three.module.js` | `/v5/vendor/three/three.module.js` |
| `three/addons/` → unpkg `examples/jsm/` | `/v5/vendor/three/addons/` |
| `TrackballControls`（`:1797`） | `addons/controls/TrackballControls.js` |
| `GLTFLoader`（`:3487`、`:3589`、`:3948`） | `addons/loaders/GLTFLoader.js` |
| `STLLoader`（`:4207`） | `addons/loaders/STLLoader.js` |
| OBJ 本地预览 `parseObjText` | `addons/loaders/OBJLoader.js`（模块化解法） |

V4 结项报告 §8 把「three.js 本地化」列为未完成项；本交付在 V5 侧关闭该缺口，**V4 文件本身保持冻结未改**。

---

## 完整性复验命令

```bash
cd src/ui/v5/vendor/three
find . -type f -print0 | sort -z | xargs -0 sha256sum
```

输出应与上表逐行一致。M1 浏览器验收还会验证：页面加载时 6 个模块均返回 200、无 CDN 请求、无 404。

---

## 不引入的内容（明确边界）

- 不引入 npm 依赖、不生成 `package.json`、不引入打包器。
- 不修改 V4 `src/ui/teeth_viewer_web.html`（§12.3 保护）。
- 不修改任何后端路由；静态文件由 `v5_agent_api.py:338` 现有 `send_from_directory` 提供。
- 不加载任何外网资源；离线环境下视口仍可渲染。
