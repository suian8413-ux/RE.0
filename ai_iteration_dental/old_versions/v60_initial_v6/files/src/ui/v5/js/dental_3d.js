// -*- coding: utf-8 -*-
// RE.0 V5 · 牙科三维视图（P7）
//
// 纪律：
//   1. 只加载真实病例的口扫网格与单牙分割网格，全部来自受控只读 API；
//   2. 不生成修复体几何；补牙预览是 L1 方案级示意（高亮/标记/标签），
//      明确标注「非 CAD / 非临床设计结果」；
//   3. 缺牙空间位只有 position_estimate.center_mm 存在时才放置标记，
//      并标注为弓曲线插值；没有空间数据就不放任何几何；
//   4. 复用项目已有 three@0.160 本地 vendor 与 TrackballControls。
import * as THREE from 'three';
import { TrackballControls } from 'three/addons/controls/TrackballControls.js';
import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';

const CACHE = new Map();       // 网格几何缓存：模型文件不可变
let SYNCING = false;

const TYPE_COLOR = {
  NATURAL: '#8aa79b', FILLING: '#b46a1c', CROWN: '#6a5bc0',
  BRIDGE: '#b55277', IMPLANT: '#256fc4', INLAY_ONLAY: '#0d8571',
  OTHER: '#60726a', UNKNOWN: '#8b9992',
};

function json(url) {
  return fetch(url).then(r => r.json()).then(d => {
    if (!d || d.ok === false) throw new Error(d?.error || `读取失败：${url}`);
    return d;
  });
}

async function loadGeometries(key, url, format) {
  if (CACHE.has(key)) return CACHE.get(key);
  let geometries = [];
  if (format === 'stl') {
    const buf = await fetch(url).then(r => {
      if (!r.ok) throw new Error(`STL 加载失败 ${r.status}`);
      return r.arrayBuffer();
    });
    geometries = [new STLLoader().parse(buf)];
  } else if (format === 'glb') {
    const gltf = await new GLTFLoader().loadAsync(url);
    gltf.scene.updateMatrixWorld(true);
    gltf.scene.traverse(o => {
      if (!o.isMesh) return;
      const g = o.geometry.clone();
      g.applyMatrix4(o.matrixWorld);
      geometries.push(g);
    });
  } else if (format === 'obj') {
    const obj = await new OBJLoader().loadAsync(url);
    obj.updateMatrixWorld(true);
    obj.traverse(o => {
      if (!o.isMesh) return;
      const g = o.geometry.clone();
      g.applyMatrix4(o.matrixWorld);
      geometries.push(g);
    });
  } else {
    throw new Error(`不支持的网格格式：${format}`);
  }
  if (!geometries.length) throw new Error(`${format} 中没有可显示网格`);
  CACHE.set(key, geometries);
  return geometries;
}

function labelSprite(text, color = '#0d8571') {
  const canvas = document.createElement('canvas');
  canvas.width = 640; canvas.height = 128;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = 'rgba(255,255,255,.94)';
  ctx.strokeStyle = color; ctx.lineWidth = 5;
  ctx.beginPath(); ctx.roundRect(4, 8, 632, 112, 24); ctx.fill(); ctx.stroke();
  ctx.fillStyle = color;
  ctx.font = 'bold 42px sans-serif';
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.fillText(String(text).slice(0, 34), 320, 66);
  const texture = new THREE.CanvasTexture(canvas);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, depthTest: false }));
  sprite.scale.set(34, 6.8, 1);
  return sprite;
}

function centerOf(object) {
  const box = new THREE.Box3().setFromObject(object);
  return { center: box.getCenter(new THREE.Vector3()), radius: Math.max(box.getSize(new THREE.Vector3()).length() / 2, 1) };
}

export class Dental3DView {
  constructor(container, { label = '三维模型', toothClick = null } = {}) {
    this.container = container;
    this.label = label;
    this.toothClick = toothClick;
    this.sampleId = null;
    this.teeth = new Map();
    this.rawGroup = null;
    this.markerGroup = new THREE.Group();
    this.previewGroup = new THREE.Group();
    this.markerInfo = [];
    this.peer = null;
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color('#eef3f0');
    this.camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100000);
    this.camera.position.set(180, 120, 240);
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.domElement.className = 'd3d-canvas';
    container.appendChild(this.renderer.domElement);
    this.controls = new TrackballControls(this.camera, this.renderer.domElement);
    this.controls.rotateSpeed = 3.2;
    this.controls.zoomSpeed = 1.1;
    this.controls.panSpeed = 0.8;
    this.controls.dynamicDampingFactor = 0.16;
    this.scene.add(this.markerGroup, this.previewGroup);

    const hemi = new THREE.HemisphereLight(0xffffff, 0x9fb2a8, 2.1);
    const key = new THREE.DirectionalLight(0xffffff, 2.0);
    key.position.set(120, 200, 160);
    const fill = new THREE.DirectionalLight(0xcfe8df, 0.9);
    fill.position.set(-140, -60, -120);
    this.scene.add(hemi, key, fill);
    this.grid = new THREE.GridHelper(400, 20, 0xcbd8d1, 0xdde6e1);
    this.grid.material.transparent = true;
    this.grid.material.opacity = 0.5;
    this.scene.add(this.grid);

    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this.dom = this.renderer.domElement;
    this._onClick = ev => {
      if (!this.teeth.size) return;
      const r = this.dom.getBoundingClientRect();
      this.pointer.x = ((ev.clientX - r.left) / r.width) * 2 - 1;
      this.pointer.y = -((ev.clientY - r.top) / r.height) * 2 + 1;
      this.raycaster.setFromCamera(this.pointer, this.camera);
      const hits = this.raycaster.intersectObjects([...this.teeth.values()], false);
      if (hits.length && this.toothClick) this.toothClick(Number(hits[0].object.userData.fdi));
    };
    this.dom.addEventListener('click', this._onClick);
    this._resize = () => {
      const w = Math.max(container.clientWidth, 320);
      const h = Math.max(container.clientHeight, 260);
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(w, h, false);
    };
    this.resizeObserver = new ResizeObserver(this._resize);
    this.resizeObserver.observe(container);
    this._resize();
    this.controls.addEventListener('change', () => this._broadcast());
    this._loop = () => {
      if (this._disposed) return;
      this.controls.update();
      this.renderer.render(this.scene, this.camera);
      requestAnimationFrame(this._loop);
    };
    this._loop();
  }

  _broadcast() {
    if (!this.peer || SYNCING) return;
    SYNCING = true;
    try {
      this.peer.camera.position.copy(this.camera.position);
      this.peer.camera.quaternion.copy(this.camera.quaternion);
      this.peer.camera.zoom = this.camera.zoom;
      this.peer.camera.updateProjectionMatrix();
      this.peer.controls.target.copy(this.controls.target);
      this.peer.controls.update();
    } finally { SYNCING = false; }
  }

  syncWith(other) { this.peer = other; if (other) other.peer = this; }

  clear() {
    for (const g of [this.rawGroup, ...this.teeth.values()]) {
      if (!g) continue;
      this.scene.remove(g);
      g.traverse?.(o => { if (o.isMesh && o.material) o.material.dispose?.(); });
    }
    this.markerGroup.clear();
    this.previewGroup.clear();
    this.teeth.clear();
    this.markerInfo = [];
    this.rawGroup = null;
  }

  async loadSample(sampleId, { fdis = [], raw = true } = {}) {
    this.clear();
    this.sampleId = sampleId;
    if (raw) {
      const info = await json(`/api/v5/samples/${encodeURIComponent(sampleId)}/raw-model-info`);
      const geometries = await loadGeometries(`${sampleId}:raw`, info.url, info.format);
      const group = new THREE.Group();
      geometries.forEach(g => group.add(new THREE.Mesh(g, new THREE.MeshStandardMaterial({
        color: '#b8c8c0', roughness: 0.86, metalness: 0.02,
        transparent: true, opacity: 0.62, side: THREE.DoubleSide,
      }))));
      group.userData.raw = true;
      this.rawGroup = group;
      this.scene.add(group);
      this.fitAll();
    }
    if (fdis.length) {
      const info = await json(`/api/v5/samples/${encodeURIComponent(sampleId)}/tooth-model-info?fdis=${fdis.join(',')}`);
      await Promise.all(Object.values(info.models || {}).map(async m => {
        const geometries = await loadGeometries(`${sampleId}:${m.fdi}:${m.format}`, m.url, m.format);
        const group = new THREE.Group();
        geometries.forEach(g => group.add(new THREE.Mesh(g, new THREE.MeshStandardMaterial({
          color: '#79b9a6', roughness: 0.58, metalness: 0.06,
          transparent: true, opacity: 0.94,
        }))));
        group.userData.fdi = m.fdi;
        group.traverse(o => { if (o.isMesh) o.userData.fdi = m.fdi; });
        this.teeth.set(Number(m.fdi), group);
        this.scene.add(group);
      }));
    }
    return { raw: !!this.rawGroup, teeth: this.teeth.size };
  }

  fitAll() {
    const objs = [this.rawGroup, ...this.teeth.values()].filter(Boolean);
    if (!objs.length) return;
    const { center, radius } = centerOf(objs[0]);
    this.camera.position.set(center.x + radius * 1.5, center.y + radius * 0.9,
                             center.z + radius * 2.2);
    this.controls.target.copy(center);
    this.camera.near = Math.max(radius / 1000, 0.01);
    this.camera.far = radius * 30;
    this.camera.updateProjectionMatrix();
    this.controls.update();
  }

  focusFdi(fdi) {
    const obj = this.teeth.get(Number(fdi));
    if (!obj) return false;
    const { center, radius } = centerOf(obj);
    this.controls.target.copy(center);
    const dir = this.camera.position.clone().sub(center).normalize();
    this.camera.position.copy(center.clone().add(dir.multiplyScalar(Math.max(radius * 4, 8))));
    this.controls.update();
    return true;
  }

  highlight(fdi, color = '#0d8571') {
    for (const [key, obj] of this.teeth) {
      obj.traverse(o => {
        if (!o.isMesh || !o.material) return;
        o.material.emissive = new THREE.Color(key === Number(fdi) ? color : '#000000');
        o.material.emissiveIntensity = key === Number(fdi) ? 0.75 : 0;
        o.material.color.set(key === Number(fdi) ? color : '#79b9a6');
      });
    }
    this.markerGroup.children.forEach(o => {
      if (o.userData?.fdi != null) o.scale.setScalar(o.userData.fdi === Number(fdi) ? 1.35 : 1);
    });
  }

  setFindings(findings = [], show = true) {
    this.markerGroup.clear();
    this.markerInfo = [];
    if (!show) return this.markerInfo;
    for (const f of findings) {
      if (!['MISSING', 'SUSPECTED_MISSING', 'UNDETERMINED'].includes(f.state)) continue;
      const pe = f.position_estimate;
      const c = pe?.center_mm;
      if (!Array.isArray(c) || c.length !== 3) {
        this.markerInfo.push({ fdi: f.fdi, state: f.state, placed: false });
        continue;                                  // 无空间估计 → 不放置几何
      }
      const color = f.state === 'MISSING' ? '#b83730' : f.state === 'SUSPECTED_MISSING' ? '#b46a1c' : '#60726a';
      const sphere = new THREE.Mesh(
        new THREE.SphereGeometry(2.2, 20, 14),
        new THREE.MeshStandardMaterial({ color, transparent: true, opacity: 0.72 }));
      sphere.position.set(Number(c[0]), Number(c[1]), Number(c[2]));
      sphere.userData = { fdi: f.fdi, estimate: true };
      this.markerGroup.add(sphere);
      const label = labelSprite(`FDI ${f.fdi} ${f.state === 'MISSING' ? '缺牙' : f.state === 'SUSPECTED_MISSING' ? '疑似缺牙' : '待确认'}（插值位置）`, color);
      label.position.set(Number(c[0]), Number(c[1]) + 7, Number(c[2]));
      this.markerGroup.add(label);
      this.markerInfo.push({ fdi: f.fdi, state: f.state, placed: true,
                             center: c, method: pe.method || 'arch_interpolation' });
    }
    return this.markerInfo;
  }

  setPlanPreview(record, enabled = true) {
    this.previewGroup.clear();
    if (!enabled || !record) return { active: false, reason: '未选择方案' };
    const fdi = Number(record.fdi);
    const color = TYPE_COLOR[record.restoration_type] || '#b46a1c';
    const obj = this.teeth.get(fdi);
    if (obj) {
      obj.traverse(o => {
        if (!o.isMesh) return;
        const shell = new THREE.Mesh(o.geometry, new THREE.MeshStandardMaterial({
          color, wireframe: true, transparent: true, opacity: 0.82,
          emissive: new THREE.Color(color), emissiveIntensity: 0.25,
        }));
        shell.scale.setScalar(1.035);
        this.previewGroup.add(shell);
      });
      const { center } = centerOf(obj);
      const label = labelSprite(`FDI ${fdi} · ${record.restoration_type || '方案'} · 方案级示意`, color);
      label.position.copy(center.clone().add(new THREE.Vector3(0, 14, 0)));
      this.previewGroup.add(label);
      return { active: true, level: 'L1', geometryGenerated: false, placed: true };
    }
    const mark = this.markerInfo.find(m => m.fdi === fdi);
    if (!mark?.placed || !Array.isArray(mark.center)) {
      return { active: false, level: 'L1', geometryGenerated: false, placed: false,
               reason: '该牙位没有单牙网格，也没有空间估计——不生成任何示意几何' };
    }
    // 缺牙位：只在插值位置显示方案标记，绝不放修复体几何。
    const shell = new THREE.Mesh(
      new THREE.SphereGeometry(3.1, 20, 14),
      new THREE.MeshBasicMaterial({ color, wireframe: true, transparent: true, opacity: 0.8 }));
    shell.position.set(...mark.center);
    this.previewGroup.add(shell);
    const label = labelSprite(`FDI ${fdi} · ${record.restoration_type || '方案'} · L1 方案标记`, color);
    label.position.set(mark.center[0], mark.center[1] + 9, mark.center[2]);
    this.previewGroup.add(label);
    return { active: true, level: 'L1', geometryGenerated: false, placed: true,
             reason: '仅插值位置方案标记，非修复体几何' };
  }

  snapshot() {
    this.renderer.render(this.scene, this.camera);
    return this.renderer.domElement.toDataURL('image/png');
  }

  dispose() {
    this._disposed = true;
    this.resizeObserver.disconnect();
    this.dom.removeEventListener('click', this._onClick);
    this.controls.dispose();
    this.clear();
    this.renderer.dispose();
    this.dom.remove();
  }
}
