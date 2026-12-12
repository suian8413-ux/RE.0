/**
 * RE.0 V5 三维医学影像视口核心（M1）
 *
 * 迁移自 V4.3.1 `src/ui/teeth_viewer_web.html` 的成熟三维能力，改为可复用 ES module。
 * V4 文件保持冻结，本模块不复制其单文件结构。
 *
 * 设计契约（见 docs/migration/v4_to_v5/m1_design_decisions.md）：
 *  - 前端不拼路径：只接受 manifest 中后端给定的完整 URL。
 *  - 每个对象独立状态；任一失败整体不得报成功。
 *  - 不读写任务状态、不新增状态通道（D-1 / D-2 裁定）。
 *  - 不接触 /output/ 正式产物（B-3）。
 *
 * 能力：GLB/STL/OBJ 真实加载、旋转缩放平移、视角重置、多对象、
 *       对象选择/显隐/聚焦、线框、自动旋转、截图、完整资源释放。
 */
import * as THREE from '/v5/vendor/three/three.module.js';
import { TrackballControls } from 'three/addons/controls/TrackballControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';

const AUTO_ROTATE_DPS = 9.0;              // 与 V4 MAIN_AUTO_ROTATE_DPS 一致
const OBJECT_SPACING = 2.9;
const OBJECT_TARGET_SIZE = 2.4;
const FIT_MARGIN = 1.2;
const SELECT_EMISSIVE = new THREE.Color('#ffffff');

function nowSeconds() {
  return performance.now() / 1000;
}

function disposeMaterial(mat) {
  if (!mat) return;
  const list = Array.isArray(mat) ? mat : [mat];
  list.forEach((m) => {
    Object.values(m).forEach((v) => {
      if (v && v.isTexture && typeof v.dispose === 'function') v.dispose();
    });
    m.dispose?.();
  });
}

function collectMeshes(root) {
  const out = [];
  root.traverse((o) => { if (o.isMesh) out.push(o); });
  return out;
}

/** 返回对象自身 geometry 的三角形总数（真实几何，非伪造计数）。 */
function countTriangles(root) {
  return collectMeshes(root).reduce((sum, mesh) => {
    const g = mesh.geometry;
    if (!g) return sum;
    if (g.index) return sum + g.index.count / 3;
    if (g.attributes?.position) return sum + g.attributes.position.count / 3;
    return sum;
  }, 0);
}

export function createViewport({ container, onState = () => {}, onError = () => {} }) {
  if (!container) throw new Error('createViewport: container 不能为空');

  const width = Math.max(1, container.clientWidth || 800);
  const height = Math.max(1, container.clientHeight || 500);

  const renderer = new THREE.WebGLRenderer({
    antialias: true,
    alpha: false,
    preserveDrawingBuffer: true,   // 截图需要
  });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(width, height, false);
  renderer.setClearColor(0x0f3d33, 1);
  renderer.domElement.id = 're0ViewportCanvas';
  renderer.domElement.setAttribute('data-testid', 'viewport-canvas');
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#0f3d33');

  const camera = new THREE.PerspectiveCamera(45, width / height, 0.01, 2000);
  camera.position.set(0, 1.6, 14);

  const controls = new TrackballControls(camera, renderer.domElement);
  controls.rotateSpeed = 3.2;
  controls.zoomSpeed = 1.2;
  controls.panSpeed = 0.8;
  controls.staticMoving = false;
  controls.dynamicDampingFactor = 0.15;
  controls.target.set(0, 0, 0);

  scene.add(new THREE.AmbientLight(0xffffff, 1.5));
  const key = new THREE.DirectionalLight(0xffffff, 2.2);
  key.position.set(6, 10, 8);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0x8ee7d5, 1.0);
  fill.position.set(-8, -3, -6);
  scene.add(fill);

  const root = new THREE.Group();
  root.name = 're0-viewport-root';
  scene.add(root);

  /** @type {Map<string, object>} */
  const objects = new Map();
  let selectedId = null;
  let wireframe = false;
  let autoRotate = false;
  let phase = 'idle';
  let manifestUrl = null;
  let disposed = false;
  let frameId = 0;
  let lastFrameTime = nowSeconds();
  let loadToken = 0;

  function emit(extra = {}) {
    // 先渲染再上报，保证 trianglesRendered 是真实当帧值而不是上一帧的 0。
    if (!disposed) renderFrame();
    const states = [...objects.values()];
    onState({
      phase,
      manifestUrl,
      total: states.length,
      loaded: states.filter(o => o.state === 'loaded').length,
      failed: states.filter(o => o.state === 'error').length,
      objects: states.map(o => ({
        id: o.id, name: o.name, state: o.state, visible: o.visible,
        triangles: o.triangles, format: o.format, error: o.error || null,
      })),
      selectedId, wireframe, autoRotate,
      trianglesRendered: renderer.info.render.triangles,
      ...extra,
    });
  }

  /**
   * 把加载到的内容包进独立 Group，归一化尺寸并并排布置。
   * 关键：GLB 根节点常自带 scale/position/rotation，绝不能直接覆盖它，
   * 否则包围盒已含该变换、再赋值会造成二次变换导致模型几乎不可见。
   * 用外层 centering / scaler 两级 Group 完成居中与缩放，content 自身变换保持不动。
   */
  function wrapContent(content, index, total, color) {
    const box = new THREE.Box3().setFromObject(content);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z) || 1;
    const scale = OBJECT_TARGET_SIZE / maxDim;

    const centering = new THREE.Group();
    centering.add(content);
    centering.position.set(-center.x, -center.y, -center.z);
    const scaler = new THREE.Group();
    scaler.scale.setScalar(scale);
    scaler.add(centering);

    const wrapper = new THREE.Group();
    wrapper.name = `re0-object-${index}`;
    wrapper.add(scaler);
    wrapper.position.x = (index - (total - 1) / 2) * OBJECT_SPACING;
    wrapper.updateMatrixWorld(true);

    // 分色：克隆材质后着色，保留贴图，记录原色供取消选择时恢复。
    const meshes = collectMeshes(content);
    meshes.forEach((mesh) => {
      const src = mesh.material;
      const clone = (Array.isArray(src) ? src : [src]).map((m) => {
        const c = (m || new THREE.MeshStandardMaterial()).clone();
        c.color = new THREE.Color(color || '#14b8a6');
        c.wireframe = wireframe;
        c.userData.__re0BaseColor = c.color.clone();
        c.userData.__re0BaseEmissive = c.emissive ? c.emissive.clone() : new THREE.Color(0x000000);
        c.needsUpdate = true;
        return c;
      });
      mesh.material = Array.isArray(src) ? clone : clone[0];
      mesh.castShadow = false;
      mesh.receiveShadow = false;
      // 不 dispose 原材质：clone 与其共享 texture 对象，提前释放会让 GLB 贴图失效。
      // 统一在 viewport.dispose() 中释放（three.js dispose 幂等）。
    });

    return { wrapper, meshes, triangles: countTriangles(content) };
  }

  async function loadOne(spec) {
    let content;
    const fmt = (spec.format || '').toLowerCase();
    if (fmt === 'glb' || fmt === 'gltf') {
      const gltf = await new GLTFLoader().loadAsync(spec.url);
      content = gltf.scene || gltf.scenes?.[0];
      if (!content) throw new Error('GLB 中无 scene');
    } else if (fmt === 'stl') {
      const geometry = await new STLLoader().loadAsync(spec.url);
      if (!geometry.attributes?.position) throw new Error('STL 无顶点数据');
      geometry.computeVertexNormals();
      content = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial());
    } else if (fmt === 'obj') {
      content = await new OBJLoader().loadAsync(spec.url);
    } else {
      throw new Error(`不支持的格式：${spec.format}`);
    }
    return content;
  }

  function clearObjects() {
    objects.forEach((o) => {
      if (o.wrapper) {
        root.remove(o.wrapper);
        collectMeshes(o.wrapper).forEach((m) => {
          m.geometry?.dispose?.();
          disposeMaterial(m.material);
        });
      }
    });
    objects.clear();
    selectedId = null;
  }

  /**
   * 加载对象清单。URL 全部来自 spec，前端零拼接。
   * @returns {Promise<{phase:string, loaded:number, failed:number, total:number}>}
   */
  async function loadObjects(specs, { url = null } = {}) {
    if (disposed) throw new Error('viewport 已释放');
    const token = ++loadToken;
    manifestUrl = url;
    clearObjects();
    phase = 'loading';
    emit();

    const list = Array.isArray(specs) ? specs : [];
    list.forEach((spec) => {
      if (!spec?.url) throw new Error('manifest 对象缺少 url（前端不拼路径）');
      objects.set(spec.id, {
        id: spec.id, name: spec.name || spec.id, url: spec.url,
        format: spec.format, color: spec.color, fdi: spec.fdi ?? null,
        state: 'pending', visible: true, triangles: 0, error: null,
        wrapper: null, meshes: [],
      });
    });
    emit();

    const contents = await Promise.all(list.map(async (spec, i) => {
      const rec = objects.get(spec.id);
      try {
        const content = await loadOne(spec);
        return { spec, i, content, rec };
      } catch (err) {
        rec.state = 'error';
        rec.error = String(err?.message || err);
        onError({ id: spec.id, url: spec.url, error: rec.error });
        return { spec, i, content: null, rec };
      }
    }));

    if (token !== loadToken || disposed) return { phase, loaded: 0, failed: 0, total: list.length };

    contents.forEach(({ spec, i, content, rec }) => {
      if (!content) return;
      const { wrapper, meshes, triangles } = wrapContent(content, i, list.length, spec.color);
      root.add(wrapper);
      Object.assign(rec, { wrapper, meshes, triangles, state: 'loaded' });
    });

    const loaded = [...objects.values()].filter(o => o.state === 'loaded').length;
    const failed = [...objects.values()].filter(o => o.state === 'error').length;
    // 关键：任一失败，整体绝不报 ready。
    // 但「清单为空」不是失败：这个病例确实没有可用单牙产物，报 error 会让
    // 「没检出牙」显示成「系统坏了」。空清单回到 idle（空态），由调用方
    // 用 total=0 自行给出原因。
    if (list.length === 0) {
      phase = 'idle';
    } else {
      phase = failed === 0 && loaded > 0 ? 'ready' : (loaded > 0 ? 'partial' : 'error');
    }
    if (loaded > 0) fitCameraToScene();
    emit();
    renderFrame();
    return { phase, loaded, failed, total: list.length };
  }

  /** 从后端给定 URL 拉 manifest，再逐项加载。 */
  async function loadManifest(url) {
    if (!url) throw new Error('loadManifest 需要完整 URL');
    phase = 'loading';
    manifestUrl = url;
    emit();
    const res = await fetch(url, { cache: 'no-store' });
    if (!res.ok) throw new Error(`manifest HTTP ${res.status}: ${url}`);
    const data = await res.json();
    if (data?.schema !== 're0.viewport.manifest/v1') {
      throw new Error(`manifest schema 不符：${data?.schema}`);
    }
    return loadObjects(data.objects, { url });
  }

  function fitCameraToScene() {
    const box = new THREE.Box3().setFromObject(root);
    if (box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z, 0.001);
    const fov = camera.fov * Math.PI / 180;
    const distance = (maxDim / 2) / Math.tan(fov / 2) * FIT_MARGIN;
    controls.target.copy(center);
    camera.position.set(center.x, center.y + maxDim * 0.12, center.z + distance);
    camera.near = Math.max(0.01, distance / 100);
    camera.far = distance * 100;
    camera.updateProjectionMatrix();
    camera.lookAt(center);
    controls.update();
  }

  function resetView() { if (!disposed) { fitCameraToScene(); renderFrame(); } }

  function setWireframe(flag) {
    wireframe = !!flag;
    objects.forEach((o) => o.meshes.forEach((m) => {
      (Array.isArray(m.material) ? m.material : [m.material]).forEach((mat) => {
        if (mat) { mat.wireframe = wireframe; mat.needsUpdate = true; }
      });
    }));
    renderFrame();
    emit();
    return wireframe;
  }

  function setAutoRotate(flag) { autoRotate = !!flag; emit(); return autoRotate; }

  function applySelection() {
    objects.forEach((o) => {
      const on = o.id === selectedId;
      o.meshes.forEach((m) => {
        (Array.isArray(m.material) ? m.material : [m.material]).forEach((mat) => {
          if (!mat) return;
          if (on && mat.emissive) {
            mat.emissive.copy(SELECT_EMISSIVE);
            mat.emissiveIntensity = 0.42;
          } else if (mat.emissive) {
            mat.emissive.copy(mat.userData?.__re0BaseEmissive || new THREE.Color(0x000000));
            mat.emissiveIntensity = 1;
          }
        });
      });
    });
  }

  function selectObject(id) {
    if (id !== null && !objects.has(id)) return false;
    selectedId = id;
    applySelection();
    renderFrame();
    emit();
    return true;
  }

  function setObjectVisible(id, visible) {
    const rec = objects.get(id);
    if (!rec?.wrapper) return false;
    rec.visible = !!visible;
    rec.wrapper.visible = rec.visible;
    renderFrame();
    emit();
    return true;
  }

  function focusObject(id) {
    const rec = objects.get(id);
    if (!rec?.wrapper) return false;
    const box = new THREE.Box3().setFromObject(rec.wrapper);
    if (box.isEmpty()) return false;
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const d = Math.max(size.x, size.y, size.z, 0.5) * 2.4;
    controls.target.copy(center);
    camera.position.set(center.x, center.y + d * 0.18, center.z + d);
    camera.lookAt(center);
    controls.update();
    selectedId = id;
    applySelection();
    renderFrame();
    emit();
    return true;
  }

  function screenshot() {
    renderFrame();
    return renderer.domElement.toDataURL('image/png');
  }

  function getObjectList() {
    return [...objects.values()].map(o => ({
      id: o.id, name: o.name, state: o.state, visible: o.visible,
      triangles: o.triangles, format: o.format, fdi: o.fdi,
      // M4-D：url 是后端 manifest 签发的受控端点（/api/v5/artifacts/<aid>/file），
      // 原样透传给 UI 作下载地址；前端不拼路径。
      url: o.url || '',
    }));
  }

  /**
   * 每个对象在屏幕上的投影包围盒（像素）。
   * 用于验收「对象真实可见」——存在 geometry 但投影面积过小等同于看不见。
   */
  function getObjectScreenBoxes() {
    const w = renderer.domElement.width;
    const h = renderer.domElement.height;
    camera.updateMatrixWorld(true);
    return [...objects.values()].map((o) => {
      if (!o.wrapper) return { id: o.id, area: 0, width: 0, height: 0 };
      const box = new THREE.Box3().setFromObject(o.wrapper);
      let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
      for (const x of [box.min.x, box.max.x]) {
        for (const y of [box.min.y, box.max.y]) {
          for (const z of [box.min.z, box.max.z]) {
            const v = new THREE.Vector3(x, y, z).project(camera);
            const px = (v.x + 1) / 2 * w;
            const py = (1 - v.y) / 2 * h;
            minX = Math.min(minX, px); maxX = Math.max(maxX, px);
            minY = Math.min(minY, py); maxY = Math.max(maxY, py);
          }
        }
      }
      return {
        id: o.id, x: minX, y: minY,
        width: maxX - minX, height: maxY - minY,
        area: (maxX - minX) * (maxY - minY),
      };
    });
  }

  function getState() {
    return {
      phase, manifestUrl, total: objects.size,
      loaded: [...objects.values()].filter(o => o.state === 'loaded').length,
      failed: [...objects.values()].filter(o => o.state === 'error').length,
      objects: getObjectList(), selectedId, wireframe, autoRotate,
      trianglesRendered: renderer.info.render.triangles,
      camera: { x: camera.position.x, y: camera.position.y, z: camera.position.z },
      target: { x: controls.target.x, y: controls.target.y, z: controls.target.z },
      canvas: { width: renderer.domElement.width, height: renderer.domElement.height },
      disposed,
    };
  }

  function renderFrame() {
    if (disposed) return;
    renderer.render(scene, camera);
  }

  function animate() {
    if (disposed) return;
    frameId = requestAnimationFrame(animate);
    const t = nowSeconds();
    const dt = Math.min(0.1, t - lastFrameTime);
    lastFrameTime = t;
    if (autoRotate) {
      const offset = camera.position.clone().sub(controls.target);
      offset.applyAxisAngle(new THREE.Vector3(0, 1, 0), AUTO_ROTATE_DPS * Math.PI / 180 * dt);
      camera.position.copy(controls.target).add(offset);
      camera.lookAt(controls.target);
    }
    controls.update();
    renderFrame();
  }

  function handleResize() {
    if (disposed) return;
    const w = Math.max(1, container.clientWidth || width);
    const h = Math.max(1, container.clientHeight || height);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    controls.handleResize?.();
    renderFrame();
  }

  const resizeObserver = typeof ResizeObserver !== 'undefined'
    ? new ResizeObserver(handleResize) : null;
  resizeObserver?.observe(container);
  window.addEventListener('resize', handleResize);

  function dispose() {
    if (disposed) return;
    disposed = true;
    cancelAnimationFrame(frameId);
    resizeObserver?.disconnect();
    window.removeEventListener('resize', handleResize);
    controls.dispose?.();
    clearObjects();
    scene.traverse((o) => {
      if (o.isMesh) { o.geometry?.dispose?.(); disposeMaterial(o.material); }
    });
    renderer.dispose();
    renderer.forceContextLoss?.();
    renderer.domElement.remove();
  }

  animate();
  emit();

  return {
    loadManifest, loadObjects, resetView, setWireframe, setAutoRotate,
    selectObject, setObjectVisible, focusObject, screenshot,
    getObjectList, getObjectScreenBoxes, getState, dispose, render: renderFrame,
    // 只读引用，供真实浏览器验收断言（不是伪造状态）
    _internals: { renderer, scene, camera, controls, root },
  };
}
