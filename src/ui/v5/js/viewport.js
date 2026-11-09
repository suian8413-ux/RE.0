// RE.0 三维视口：真实 STL 逐牙模型 + 轨道操作 + 牙位选择/隔离。
// Three.js 0.160.0 已本地 vendor（/v5/vendor/three），不依赖外网 CDN。
import * as THREE from 'three';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { TrackballControls } from 'three/addons/controls/TrackballControls.js';

function toothColor(index, total) {
  // 基于牙位序号生成可区分且低刺激的色相；深色视口下保持足够明度。
  const hue = (168 + index * (300 / Math.max(total, 1))) % 360;
  return new THREE.Color(`hsl(${hue.toFixed(1)}, 46%, 62%)`);
}

export function toothColorCss(index, total) {
  const hue = (168 + index * (300 / Math.max(total, 1))) % 360;
  return `hsl(${hue.toFixed(1)}, 46%, 62%)`;
}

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

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(38, 1, 0.1, 5000);
    this.camera.position.set(0, 0, 120);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;
    this.renderer.domElement.className = 'vp-canvas';
    container.appendChild(this.renderer.domElement);

    this.controls = new TrackballControls(this.camera, this.renderer.domElement);
    this.controls.rotateSpeed = 2.4;
    this.controls.zoomSpeed = 1.1;
    this.controls.panSpeed = 0.7;
    this.controls.staticMoving = false;
    this.controls.dynamicDampingFactor = 0.12;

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
    this._onClick = e => this.pick(e);
    this._onMove = e => this.hover(e);
    this.observer = new ResizeObserver(this._onResize);
    this.observer.observe(container);
    this.renderer.domElement.addEventListener('click', this._onClick);
    this.renderer.domElement.addEventListener('pointermove', this._onMove);

    this.resize();
    this._tick = this.render.bind(this);
    this.renderer.setAnimationLoop(this._tick);
  }

  resize() {
    const w = this.container.clientWidth || 1;
    const h = this.container.clientHeight || 1;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.controls.handleResize?.();
  }

  render() {
    if (this.disposed) return;
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  async loadSample(sampleId, teeth) {
    this.clear();
    const list = (teeth || []).map(t => ({
      fdi: Number((String(t.name || '').match(/(\d+)/) || [])[1] || 0),
      url: `/output/${encodeURIComponent(sampleId)}/${String(t.name || '').replace(/\.glb$/i, '.stl')}`,
      name: t.name,
    })).filter(t => t.fdi && t.url.endsWith('.stl'));

    if (!list.length) throw new Error('该病例没有可加载的 STL 产物');

    const sorted = [...list].sort((a, b) => a.fdi - b.fdi);
    let loaded = 0;
    for (const t of sorted) {
      if (this.disposed) return;
      try {
        const geometry = await this.loader.loadAsync(t.url);
        geometry.computeVertexNormals();
        geometry.computeBoundingBox();
        const material = new THREE.MeshStandardMaterial({
          color: toothColor(sorted.indexOf(t), sorted.length),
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
        this.onError({ fdi: t.fdi, message: '模型加载失败' });
      }
      loaded += 1;
      this.onProgress({ loaded, total: sorted.length, fdi: t.fdi });
    }
    if (!this.meshes.size) throw new Error('全部牙位模型加载失败');
    this.fit();
    return this.meshes.size;
  }

  clear() {
    for (const mesh of this.meshes.values()) {
      this.group.remove(mesh);
      mesh.geometry.dispose();
      mesh.material.dispose();
    }
    this.meshes.clear();
    this.selected = null;
    this.onSelect(null);
  }

  fit() {
    if (!this.meshes.size) return;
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

  resetView() { this.fit(); }

  isolate(fdi) {
    for (const [id, mesh] of this.meshes) mesh.visible = fdi == null ? true : id === fdi;
    if (fdi != null) this.select(fdi);
    else this.select(null);
  }

  showAll() { for (const mesh of this.meshes.values()) mesh.visible = true; }

  setToothVisible(fdi, visible) {
    const mesh = this.meshes.get(Number(fdi));
    if (mesh) mesh.visible = visible;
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
  }

  setWireframe(on) {
    this.wireframe = !!on;
    for (const mesh of this.meshes.values()) mesh.material.wireframe = this.wireframe;
  }

  snapshot() {
    this.renderer.render(this.scene, this.camera);
    return this.renderer.domElement.toDataURL('image/png');
  }

  pick(event) {
    if (!this.meshes.size) return;
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const hits = this.raycaster.intersectObjects([...this.meshes.values()].filter(m => m.visible));
    this.select(hits.length ? hits[0].object.userData.fdi : null);
  }

  hover(event) {
    if (!this.meshes.size) return;
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const hits = this.raycaster.intersectObjects([...this.meshes.values()].filter(m => m.visible));
    this.renderer.domElement.style.cursor = hits.length ? 'pointer' : 'grab';
  }

  dispose() {
    this.disposed = true;
    this.renderer.setAnimationLoop(null);
    this.observer.disconnect();
    this.renderer.domElement.removeEventListener('click', this._onClick);
    this.renderer.domElement.removeEventListener('pointermove', this._onMove);
    this.clear();
    this.controls.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}

export function supportsWebGL() {
  try {
    const c = document.createElement('canvas');
    return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl')));
  } catch { return false; }
}
