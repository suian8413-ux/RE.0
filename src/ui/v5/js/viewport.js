// RE.0 三维视口：真实 STL 逐牙模型 + 轨道操作 + 牙位选择/隔离。
// Three.js 0.160.0 已本地 vendor（/v5/vendor/three），不依赖外网 CDN。
//
// RE0-V5-FRONTEND-PERFORMANCE-ARCHITECTURE-001 优化：
//   1. three 动态 import：只有真正创建视口时才加载/解析 1.21MB 模块；
//      非 3D 路径（进入页面但未选病例）零 Three 成本。
//   2. 按需渲染循环：无交互 2.6s 后停帧；交互/加载/选中/改线框时唤醒；
//      页面隐藏（document.hidden）时跳过渲染不推进空闲计时。
//   3. hover raycast 50ms 节流（原先每次 pointermove 全量拾取）。
//   4. dispose() 强制释放 WebGL 上下文（SPA 反复进出三维页的上下文预算）。
//   对外 API 不变：new ToothViewport(host, opts) / loadSample / select /
//   isolate / showAll / setToothVisible / setWireframe / resetView / snapshot /
//   clear / dispose；supportsWebGL / toothColorCss 纯函数保持同步。

let enginePromise = null;

/** 引擎单飞：全部实例共享一次 three 加载。 */
function loadEngine() {
  if (!enginePromise) {
    enginePromise = Promise.all([
      import('three'),
      import('three/addons/loaders/STLLoader.js'),
      import('three/addons/controls/TrackballControls.js'),
    ]).then(([THREE, { STLLoader }, { TrackballControls }]) => ({ THREE, STLLoader, TrackballControls }))
      .catch(e => { enginePromise = null; throw e; });
  }
  return enginePromise;
}

export function toothColorCss(index, total) {
  const hue = (168 + index * (300 / Math.max(total, 1))) % 360;
  return `hsl(${hue.toFixed(1)}, 46%, 62%)`;
}

const IDLE_MS = 2600;
const HOVER_MIN_MS = 50;

export class ToothViewport {
  constructor(container, { onSelect = () => {}, onProgress = () => {}, onError = () => {} } = {}) {
    this.container = container;
    this.onSelect = onSelect;
    this.onProgress = onProgress;
    this.onError = onError;
    this.meshes = new Map();
    this.selected = null;
    this.wireframe = false;
    this.disposed = false;
    // 单次加载序号：快速换病例时旧 loadSample 的 await 返回后必须早退，
    // 否则会把旧 STL 加进新病例的 meshes 并回写旧进度。
    this._loadSeq = 0;

    // 引擎惰性初始化：constructor 立即返回，渲染器在首个 loadSample 前就绪。
    this.renderer = null;
    this._pendingSize = null;
    this._ready = this._initEngine();
  }

  async _initEngine() {
    const { THREE, STLLoader, TrackballControls } = await loadEngine();
    if (this.disposed) return;
    this.THREE = THREE;

    const toothColor = (index, total) => {
      const hue = (168 + index * (300 / Math.max(total, 1))) % 360;
      return new THREE.Color(`hsl(${hue.toFixed(1)}, 46%, 62%)`);
    };
    this._toothColor = toothColor;

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(38, 1, 0.1, 5000);
    this.camera.position.set(0, 0, 120);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;
    this.renderer.domElement.className = 'vp-canvas';
    this.container.appendChild(this.renderer.domElement);

    this.controls = new TrackballControls(this.camera, this.renderer.domElement);
    this.controls.rotateSpeed = 2.4;
    this.controls.zoomSpeed = 1.1;
    this.controls.panSpeed = 0.7;
    this.controls.staticMoving = false;
    this.controls.dynamicDampingFactor = 0.12;
    this.controls.addEventListener('change', () => this._wake());

    this.scene.add(new THREE.HemisphereLight(0xbfe6dd, 0x18242a, 1.25));
    const key = new THREE.DirectionalLight(0xffffff, 1.75);
    key.position.set(60, 90, 80);
    this.scene.add(key);
    const rim = new THREE.DirectionalLight(0x7fd6ff, 0.85);
    rim.position.set(-80, -30, -60);
    this.scene.add(rim);
    const fill = new THREE.DirectionalLight(0xffe6c8, 0.45);
    fill.position.set(-40, 40, -30);
    this.scene.add(fill);

    this.group = new THREE.Group();
    this.scene.add(this.group);

    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this.loader = new STLLoader();

    this._onResize = () => this.resize();
    this._onClick = e => { this._wake(); this.pick(e); };
    this._onMove = e => { this._wake(1200); this.hover(e); };
    this.observer = new ResizeObserver(this._onResize);
    this.observer.observe(this.container);
    this.renderer.domElement.addEventListener('click', this._onClick);
    this.renderer.domElement.addEventListener('pointermove', this._onMove);

    this._loopActive = false;
    this._idleUntil = 0;
    this._lastHover = 0;
    this._tick = this.render.bind(this);

    this.resize();
    if (this._pendingSize) { this._applySize(this._pendingSize); this._pendingSize = null; }
    this._wake();
  }

  _applySize({ w, h }) {
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.controls.handleResize?.();
  }

  resize() {
    if (this.disposed) return;   // P2-V1：SPA 离场后 fullscreenchange 兜底回调仍可能到达
    const w = this.container.clientWidth || 1;
    const h = this.container.clientHeight || 1;
    if (!this.renderer) { this._pendingSize = { w, h }; return; }
    this._applySize({ w, h });
    this._wake(1200);
  }

  /** 唤醒渲染循环 ms 毫秒；空闲后自动停帧（无模型空转即消失）。 */
  _wake(ms = IDLE_MS) {
    if (this.disposed || !this.renderer) return;
    this._idleUntil = performance.now() + ms;
    if (!this._loopActive) {
      this._loopActive = true;
      this.renderer.setAnimationLoop(this._tick);
    }
  }

  render() {
    if (this.disposed || !this.renderer) return;
    if (document.hidden) return;   // 页面不可见：跳过渲染，空闲停帧逻辑照常生效
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
    if (performance.now() > this._idleUntil && this._loopActive) {
      this._loopActive = false;
      this.renderer.setAnimationLoop(null);
    }
  }

  /** 确保引擎就绪（loadSample / snapshot 前调用）。 */
  async ensureEngine() {
    if (!this.disposed) await this._ready;
    return this.renderer;
  }

  async loadSample(sampleId, teeth) {
    const seq = ++this._loadSeq;
    await this.ensureEngine();
    if (this.disposed || seq !== this._loadSeq) return 0;
    this.clear();
    const { THREE } = this;
    const list = (teeth || []).map(t => ({
      fdi: Number((String(t.name || '').match(/(\d+)/) || [])[1] || 0),
      url: `/output/${encodeURIComponent(sampleId)}/${String(t.name || '').replace(/\.glb$/i, '.stl')}`,
      name: t.name,
    })).filter(t => t.fdi && t.url.endsWith('.stl'));

    if (!list.length) throw new Error('该病例没有可加载的 STL 产物');

    const sorted = [...list].sort((a, b) => a.fdi - b.fdi);
    let loaded = 0;
    for (const t of sorted) {
      if (this.disposed || seq !== this._loadSeq) return 0;
      try {
        const geometry = await this.loader.loadAsync(t.url);
        if (this.disposed || seq !== this._loadSeq) {
          geometry.dispose?.();
          return 0;
        }
        geometry.computeVertexNormals();
        geometry.computeBoundingBox();
        const material = new THREE.MeshStandardMaterial({
          color: this._toothColor(sorted.indexOf(t), sorted.length),
          roughness: 0.58,
          metalness: 0.06,
          wireframe: this.wireframe,
        });
        const mesh = new THREE.Mesh(geometry, material);
        mesh.userData.fdi = t.fdi;
        mesh.name = `tooth_${t.fdi}`;
        this.group.add(mesh);
        this.meshes.set(t.fdi, mesh);
      } catch (e) {
        if (seq !== this._loadSeq) return 0;
        this.onError({ fdi: t.fdi, message: '模型加载失败' });
      }
      if (seq !== this._loadSeq) return 0;
      loaded += 1;
      this.onProgress({ loaded, total: sorted.length, fdi: t.fdi });
      this._wake();   // 加载期间持续渲染
    }
    if (seq !== this._loadSeq) return 0;
    if (!this.meshes.size) throw new Error('全部牙位模型加载失败');
    this.fit();
    return this.meshes.size;
  }

  clear() {
    for (const mesh of this.meshes.values()) {
      this.group?.remove(mesh);
      mesh.geometry.dispose();
      mesh.material.dispose();
    }
    this.meshes.clear();
    this.selected = null;
    this.onSelect(null);
  }

  fit() {
    if (!this.meshes.size || !this.renderer) return;
    const { THREE } = this;
    const box = new THREE.Box3();
    for (const mesh of this.meshes.values()) box.expandByObject(mesh);
    if (box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z);
    const dist = (maxDim / 2) / Math.tan((this.camera.fov * Math.PI) / 360) * 1.35;
    const dir = new THREE.Vector3(0.42, 0.36, 1).normalize();
    this.camera.position.copy(center.clone().add(dir.multiplyScalar(dist)));
    this.camera.near = Math.max(dist / 500, 0.01);
    this.camera.far = dist * 20;
    this.camera.updateProjectionMatrix();
    this.controls.target.copy(center);
    this.controls.update();
  }

  resetView() { this.fit(); this._wake(); }

  isolate(fdi) {
    for (const [id, mesh] of this.meshes) mesh.visible = fdi == null ? true : id === fdi;
    if (fdi != null) this.select(fdi);
    else this.select(null);
    this._wake();
  }

  showAll() { for (const mesh of this.meshes.values()) mesh.visible = true; this._wake(); }

  setToothVisible(fdi, visible) {
    const mesh = this.meshes.get(Number(fdi));
    if (mesh) { mesh.visible = visible; this._wake(); }
  }

  select(fdi) {
    this.selected = fdi;
    for (const [id, mesh] of this.meshes) {
      const isSel = id === fdi;
      mesh.material.emissive.setHex(isSel ? 0x2f7f6f : 0x000000);
      mesh.material.emissiveIntensity = isSel ? 0.55 : 0;
      mesh.material.opacity = fdi == null ? 1 : (isSel ? 1 : 0.34);
      mesh.material.transparent = fdi != null;
      mesh.material.needsUpdate = true;
    }
    this.onSelect(fdi, this.meshes.get(fdi) || null);
    this._wake();
  }

  setWireframe(on) {
    this.wireframe = !!on;
    for (const mesh of this.meshes.values()) mesh.material.wireframe = this.wireframe;
    this._wake();
  }

  snapshot() {
    if (!this.renderer) return '';
    this.renderer.render(this.scene, this.camera);
    return this.renderer.domElement.toDataURL('image/png');
  }

  pick(event) {
    if (!this.meshes.size || !this.renderer) return;
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const hits = this.raycaster.intersectObjects([...this.meshes.values()].filter(m => m.visible));
    this.select(hits.length ? hits[0].object.userData.fdi : null);
  }

  hover(event) {
    if (!this.meshes.size || !this.renderer) return;
    const now = performance.now();
    if (now - this._lastHover < HOVER_MIN_MS) return;
    this._lastHover = now;
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const hits = this.raycaster.intersectObjects([...this.meshes.values()].filter(m => m.visible));
    this.renderer.domElement.style.cursor = hits.length ? 'pointer' : 'grab';
  }

  dispose() {
    this.disposed = true;
    if (this.renderer) {
      this.renderer.setAnimationLoop(null);
      this.renderer.domElement.removeEventListener('click', this._onClick);
      this.renderer.domElement.removeEventListener('pointermove', this._onMove);
      // 释放 WebGL 上下文配额：SPA 下同一文档会反复创建/销毁视口。
      this.renderer.dispose();
      this.renderer.forceContextLoss?.();
      this.renderer.domElement.remove();
    }
    this.observer?.disconnect();
    this.clear();
    this.controls?.dispose();
  }
}

// 流畅度专项：探测结果按会话缓存。原实现每次 mount 都创建一个临时 canvas
// 并调用 getContext('webgl2')，有头 Edge 实测单次 150–200ms，连续切页时
// 直接落在三维页的长任务里。探测上下文创建后立即释放，不占 WebGL 配额。
let webglSupport = null;
export function supportsWebGL() {
  if (webglSupport !== null) return webglSupport;
  try {
    const c = document.createElement('canvas');
    const gl = c.getContext('webgl2') || c.getContext('webgl');
    webglSupport = !!(window.WebGLRenderingContext && gl);
    try { gl?.getExtension('WEBGL_lose_context')?.loseContext(); } catch { /* 释放失败不影响探测结论 */ }
    return webglSupport;
  } catch { webglSupport = false; return false; }
}
