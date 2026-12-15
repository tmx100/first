// ========== 文化遗产虚拟展厅 · 双层天文馆 ==========
// 初始站在大厅一层底部；一层地面 + 二层夹层回廊都有展品；
// 点击展品时中央核心球发射一道光束指向该展品；
// 一层电梯可传送到二层，二层可传回一层。

// ---------- 1. 基础三件套 ----------
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x030812);
scene.fog = new THREE.Fog(0x030812, 45, 130);

const camera = new THREE.PerspectiveCamera(70, innerWidth / innerHeight, 0.1, 400);

// 电梯位置与楼层站位
const ELEV_X = 9, ELEV_Z = 9;                          // 电梯（在夹层环正下方）
const MEZZ_Y = 4.7;                                    // 二层夹层高度
const CAM_FLOOR1 = new THREE.Vector3(0, 1.6, 13);      // 初始：一层大厅底部，朝中心
// 两层出口都紧挨电梯（同一 x/z），落地后可立刻再按 E 返回
const CAM_ELEV1 = new THREE.Vector3(9.5, 1.6, 7);
const CAM_ELEV2 = new THREE.Vector3(9.5, MEZZ_Y + 1.6, 7);
const ELEV_RANGE = 3.2;   // 距电梯多近才允许按 E
let currentFloor = 1;

camera.position.copy(CAM_FLOOR1);

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
document.getElementById('canvas-container').appendChild(renderer.domElement);

// ---------- 2. 灯光 ----------
scene.add(new THREE.AmbientLight(0x93aecb, 0.75));
scene.add(new THREE.HemisphereLight(0xa8d8ff, 0x0a1420, 0.55));
const coreLight = new THREE.PointLight(0x7fd8ff, 2.2, 70, 2);
coreLight.position.set(0, 7, 0);
scene.add(coreLight);
const fillLight = new THREE.DirectionalLight(0xbfd8ff, 0.5);
fillLight.position.set(10, 20, 12);
scene.add(fillLight);

// ---------- 3. 大厅几何 ----------
const hall = new THREE.Group();
scene.add(hall);

const MAT = {
  floor: new THREE.MeshStandardMaterial({ color: 0x0a1826, roughness: 0.45, metalness: 0.35 }),
  wall:  new THREE.MeshStandardMaterial({ color: 0x0b1a2b, roughness: 0.75, metalness: 0.25, side: THREE.BackSide }),
  panel: new THREE.MeshStandardMaterial({ color: 0x152b40, roughness: 0.6, metalness: 0.4 }),
  trim:  new THREE.MeshStandardMaterial({ color: 0x2b4d68, roughness: 0.35, metalness: 0.75 }),
  cyan:  new THREE.MeshBasicMaterial({ color: 0x13afff }),
  dome:  new THREE.MeshStandardMaterial({ color: 0x050d18, roughness: 0.9, metalness: 0.1, side: THREE.BackSide }),
  water: new THREE.MeshStandardMaterial({ color: 0x03121e, roughness: 0.08, metalness: 0.6 }),
};
const HALL_R = 15;
const DOME_BASE_Y = 10, DOME_SPH_R = 17, DOME_CY = 2;
const DOME_THETA = Math.acos((DOME_BASE_Y - DOME_CY) / DOME_SPH_R);

// 地板 + 同心环纹
const floor = new THREE.Mesh(new THREE.CylinderGeometry(HALL_R, HALL_R, 0.3, 64), MAT.floor);
floor.position.y = -0.15; hall.add(floor);
[4, 8, 12, 14.5].forEach(r => {
  const ring = new THREE.Mesh(new THREE.TorusGeometry(r, 0.025, 6, 96), new THREE.MeshBasicMaterial({ color: 0x1b4763 }));
  ring.rotation.x = Math.PI / 2; ring.position.y = 0.01; hall.add(ring);
});

// 环形外墙 + 壁板 + 灯带
const wall = new THREE.Mesh(new THREE.CylinderGeometry(HALL_R + 0.4, HALL_R + 0.4, 10, 64, 1, true), MAT.wall);
wall.position.y = 5; hall.add(wall);
for (let i = 0; i < 48; i++) {
  const a = i / 48 * Math.PI * 2;
  const bay = new THREE.Mesh(new THREE.BoxGeometry(1.7, 8, 0.25), MAT.panel);
  bay.position.set(Math.cos(a) * (HALL_R + 0.15), 5, Math.sin(a) * (HALL_R + 0.15));
  bay.rotation.y = -a; hall.add(bay);
  if (i % 6 === 0) {
    const strip = new THREE.Mesh(new THREE.BoxGeometry(0.09, 7, 0.12), MAT.cyan);
    strip.position.set(Math.cos(a) * (HALL_R - 0.05), 5, Math.sin(a) * (HALL_R - 0.05));
    strip.rotation.y = -a; hall.add(strip);
  }
}

// 二层夹层回廊（悬浮步道）
const mezz = new THREE.Mesh(new THREE.RingGeometry(11, 14.8, 64),
  new THREE.MeshStandardMaterial({ color: 0x102438, roughness: 0.5, metalness: 0.5, side: THREE.DoubleSide }));
mezz.rotation.x = -Math.PI / 2; mezz.position.y = MEZZ_Y; hall.add(mezz);
[11, 14.8].forEach(r => {
  const rim = new THREE.Mesh(new THREE.TorusGeometry(r, 0.07, 8, 96), MAT.trim);
  rim.rotation.x = Math.PI / 2; rim.position.y = MEZZ_Y; hall.add(rim);
});
// 夹层栏杆
const rail = new THREE.Mesh(new THREE.TorusGeometry(11.05, 0.05, 6, 96), MAT.trim);
rail.rotation.x = Math.PI / 2; rail.position.y = MEZZ_Y + 1; hall.add(rail);

// 中央水池
const basin = new THREE.Mesh(new THREE.CylinderGeometry(2.2, 2.2, 0.2, 48), MAT.water);
basin.position.y = 0.05; hall.add(basin);
const basinRim = new THREE.Mesh(new THREE.TorusGeometry(2.2, 0.09, 8, 64), MAT.cyan);
basinRim.rotation.x = Math.PI / 2; basinRim.position.y = 0.16; hall.add(basinRim);

// 星空穹顶
const dome = new THREE.Mesh(new THREE.SphereGeometry(DOME_SPH_R, 64, 32, 0, Math.PI * 2, 0, DOME_THETA), MAT.dome);
dome.position.y = DOME_CY; hall.add(dome);
for (let i = 0; i < 32; i++) {
  const a = i / 32 * Math.PI * 2, pts = [];
  for (let j = 0; j <= 16; j++) {
    const th = j / 16 * DOME_THETA, r = DOME_SPH_R * Math.sin(th);
    pts.push(new THREE.Vector3(r * Math.cos(a), DOME_CY + DOME_SPH_R * Math.cos(th), r * Math.sin(a)));
  }
  hall.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 32, 0.06, 6, false), MAT.trim));
}
[0.45, 0.72, 0.95].forEach(f => {
  const th = DOME_THETA * f, r = DOME_SPH_R * Math.sin(th);
  const ring = new THREE.Mesh(new THREE.TorusGeometry(r, 0.06, 6, 96), MAT.trim);
  ring.rotation.x = Math.PI / 2; ring.position.y = DOME_CY + DOME_SPH_R * Math.cos(th); hall.add(ring);
});
const cap = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 1.6, 0.3, 32), MAT.trim);
cap.position.y = DOME_CY + DOME_SPH_R; hall.add(cap);

// 48 颗青色星星
const starPos = [];
for (let i = 0; i < 48; i++) {
  const a = Math.random() * Math.PI * 2;
  const th = 0.2 + Math.random() * (DOME_THETA - 0.25);
  const r = (DOME_SPH_R - 0.4) * Math.sin(th);
  starPos.push(r * Math.cos(a), DOME_CY + (DOME_SPH_R - 0.4) * Math.cos(th), r * Math.sin(a));
}
const starGeo = new THREE.BufferGeometry();
starGeo.setAttribute('position', new THREE.Float32BufferAttribute(starPos, 3));
const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({ color: 0x13afff, size: 0.42, transparent: true, opacity: 0.9 }));
hall.add(stars);

// 中央悬浮发光核心球（光束的发射源）
const CORE_POS = new THREE.Vector3(0, 7, 0);
const core = new THREE.Group();
core.add(new THREE.Mesh(new THREE.IcosahedronGeometry(1.1, 3),
  new THREE.MeshStandardMaterial({ color: 0xb0f3ff, emissive: 0x46cfff, emissiveIntensity: 1.5, roughness: 0.2 })));
const coreWire = new THREE.Mesh(new THREE.IcosahedronGeometry(1.55, 1),
  new THREE.MeshBasicMaterial({ color: 0x13afff, wireframe: true, transparent: true, opacity: 0.5 }));
core.add(coreWire);
core.position.copy(CORE_POS); hall.add(core);

// 8 台控制台
for (let i = 0; i < 8; i++) {
  const a = i / 8 * Math.PI * 2 + Math.PI / 8;
  const con = new THREE.Group();
  const base = new THREE.Mesh(new THREE.BoxGeometry(1.15, 0.75, 1.35), MAT.panel);
  base.position.y = 0.38; con.add(base);
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.95, 0.55), new THREE.MeshBasicMaterial({ color: 0xdff4ff }));
  screen.position.set(0, 0.78, 0.68); con.add(screen);
  const glow = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.04, 1.4), MAT.cyan);
  glow.position.y = 0.78; con.add(glow);
  con.position.set(9 * Math.cos(a), 0, 9 * Math.sin(a));
  con.rotation.y = -a + Math.PI / 2; hall.add(con);
}

// ---------- 4. 展品：一层 3 件 + 二层 3 件 ----------
const exhibits = [
  { name: '水月观音', desc: '十二世纪中国水月观音造像，姿态优雅，体现宋代佛教艺术的写实与内敛之美。观音半跏趺坐，神情宁静，是东方造像艺术中的杰作。',
    era: '12 世纪 · 宋', origin: '中国', file: 'models/water-moon-guanyin.glb', color: 0xd4a574 },
  { name: '鸮尊', desc: '商代青铜鸮形酒器，以猫头鹰为造型，纹饰繁复精美，兼具实用与祭祀功能，是青铜时代工艺的巅峰之作。',
    era: '商代', origin: '中国', file: 'models/owl-zun.glb', color: 0x8b7d5b },
  { name: '米洛的维纳斯', desc: '古希腊艺术的代表作，表现爱与美之女神阿佛洛狄忒。虽双臂残缺，却以其完美的比例与优雅的姿态闻名于世。',
    era: '古希腊 · 公元前2世纪', origin: '希腊', file: 'models/aphrodite-milos.glb', color: 0xe8dcc8 },
  { name: '坐姿观音菩萨', desc: '坐姿观音菩萨造像，面容慈祥，衣褶流畅，手印与坐姿庄严，传达出佛教艺术中慈悲与宁静的精神内涵。',
    era: '古代', origin: '中国', file: 'models/seated-guanyin.glb', color: 0xc9a227 },
  { name: '升鼎', desc: '中国古代青铜礼器，用于祭祀与宴飨。鼎身厚重，纹饰庄严，象征权力与礼制，是青铜文明的核心器物。',
    era: '古代中国', origin: '中国', file: 'models/shengding.glb', color: 0x7a6a48 },
  { name: '簋（青铜食器）', desc: '古代盛放食物的青铜礼器，与鼎配套使用。器身饰有精美纹样，反映了古代中国的礼乐制度与铸造工艺。',
    era: '古代中国', origin: '中国', file: 'models/gui-vessel.glb', color: 0x8f7d52 }
];
exhibits.forEach((item, i) => {
  const second = i >= 3;                 // 前 3 件一层，后 3 件二层
  item.floor = second ? 2 : 1;
  item.baseY = second ? MEZZ_Y : 0;      // 展台底部高度
  const k = i % 3;
  const a = second
    ? Math.PI + Math.PI / 3 + k * Math.PI * 2 / 3   // 二层：与一层错开 60°
    : Math.PI + k * Math.PI * 2 / 3;                // 一层
  const r = second ? 12.8 : 10;
  item.x = r * Math.cos(a);
  item.z = r * Math.sin(a);
});
function makeFallback(color) {
  return new THREE.Mesh(new THREE.CylinderGeometry(0.6, 0.7, 1.8, 16),
    new THREE.MeshStandardMaterial({ color: color, roughness: 0.5, metalness: 0.2 }));
}
const meshes = [];
const gltfLoader = new THREE.GLTFLoader();
exhibits.forEach(item => {
  const y = item.baseY;
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.95, 0.95, 0.9, 24),
    new THREE.MeshStandardMaterial({ color: 0xcfd7de, roughness: 0.6 }));
  base.position.set(item.x, y + 0.45, item.z); hall.add(base);
  const baseRing = new THREE.Mesh(new THREE.TorusGeometry(0.93, 0.04, 8, 40), MAT.cyan);
  baseRing.rotation.x = Math.PI / 2; baseRing.position.set(item.x, y + 0.91, item.z); hall.add(baseRing);
  const spot = new THREE.SpotLight(0xdff0ff, 1.3, 18, Math.PI / 7, 0.5);
  spot.position.set(item.x, y + 4.5, item.z + 0.5);
  spot.target.position.set(item.x, y + 1.5, item.z);
  hall.add(spot); hall.add(spot.target);
  const holder = new THREE.Group();
  holder.position.set(item.x, y + 1.7, item.z);
  const placeholder = makeFallback(item.color);
  holder.add(placeholder);
  holder.userData = item;
  hall.add(holder);
  meshes.push(holder);
  gltfLoader.load(item.file, gltf => {
    const model = gltf.scene;
    const box = new THREE.Box3().setFromObject(model);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const k = 2.4 / (Math.max(size.x, size.y, size.z) || 1);
    model.scale.setScalar(k);
    model.position.set(-center.x * k, -box.min.y * k, -center.z * k);
    holder.remove(placeholder);
    holder.add(model);
    item.model = model;
  }, undefined, err => console.warn('模型加载失败，使用占位几何体：' + item.name, err));
});

// ---------- 5. 电梯（一层可点击传送到二层）----------
const elevator = new THREE.Group();
elevator.position.set(ELEV_X, 0, ELEV_Z);
const eBase = new THREE.Mesh(new THREE.CylinderGeometry(1.35, 1.35, 0.18, 24), MAT.trim);
eBase.position.y = 0.09; elevator.add(eBase);
const eGlass = new THREE.Mesh(new THREE.CylinderGeometry(1.15, 1.15, 2.7, 24, 1, true),
  new THREE.MeshPhysicalMaterial({ color: 0x9fe0ff, transparent: true, opacity: 0.16, side: THREE.DoubleSide, metalness: 0.35, roughness: 0.15 }));
eGlass.position.y = 1.5; elevator.add(eGlass);
const eTop = new THREE.Mesh(new THREE.CylinderGeometry(1.35, 1.35, 0.18, 24), MAT.trim);
eTop.position.y = 2.92; elevator.add(eTop);
[0.2, 2.8].forEach(y => {
  const er = new THREE.Mesh(new THREE.TorusGeometry(1.17, 0.06, 8, 40), MAT.cyan);
  er.rotation.x = Math.PI / 2; er.position.y = y; elevator.add(er);
});
const ePillar = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 2.8, 8),
  new THREE.MeshBasicMaterial({ color: 0x13afff, transparent: true, opacity: 0.65 }));
ePillar.position.y = 1.5; elevator.add(ePillar);
elevator.userData = { elevator: true };
hall.add(elevator);
// 二层电梯出口标识
const eExit = new THREE.Group();
eExit.position.set(ELEV_X, MEZZ_Y, ELEV_Z);
const exPad = new THREE.Mesh(new THREE.CylinderGeometry(1.2, 1.2, 0.1, 24), MAT.trim);
eExit.add(exPad);
const exRing = new THREE.Mesh(new THREE.TorusGeometry(1.2, 0.07, 8, 40), MAT.cyan);
exRing.rotation.x = Math.PI / 2; exRing.position.y = 0.07; eExit.add(exRing);
hall.add(eExit);

// ---------- 6. 核心球 → 展品 光束 ----------
const beam = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.11, 1, 10),
  new THREE.MeshBasicMaterial({ color: 0x6fe9ff, transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false }));
beam.visible = false; hall.add(beam);
const beamDot = new THREE.Mesh(new THREE.SphereGeometry(0.17, 12, 12),
  new THREE.MeshBasicMaterial({ color: 0xffffff, blending: THREE.AdditiveBlending }));
beamDot.visible = false; hall.add(beamDot);
const beamFrom = new THREE.Vector3(), beamTo = new THREE.Vector3(), beamDir = new THREE.Vector3();
let beamLen = 0, beamGrow = 0, beamFlow = 0;
function fireBeam(item) {
  beamFrom.copy(CORE_POS);
  beamTo.set(item.x, item.baseY + 1.7, item.z);
  beamDir.subVectors(beamTo, beamFrom);
  beamLen = beamDir.length();
  beamDir.normalize();
  beam.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), beamDir);
  beam.scale.set(1, beamLen, 1);
  beam.visible = true;
  beamDot.visible = true;
  beamGrow = 0; beamFlow = 0;
}
function clearBeam() { beam.visible = false; beamDot.visible = false; }

// ---------- 7. 漂浮尘埃 ----------
const dustPos = [];
for (let i = 0; i < 300; i++) dustPos.push((Math.random() - .5) * 28, Math.random() * 9, (Math.random() - .5) * 28);
const dustGeo = new THREE.BufferGeometry();
dustGeo.setAttribute('position', new THREE.Float32BufferAttribute(dustPos, 3));
const dust = new THREE.Points(dustGeo, new THREE.PointsMaterial({ color: 0x9fd8ff, size: 0.06, transparent: true, opacity: 0.5 }));
hall.add(dust);

// ---------- 8. 键盘漫游 + 鼠标环视 + 电梯传送 ----------
const keys = {};
let yaw = 0, pitch = 0, dragging = false, lastX = 0, lastY = 0;
let movedWhileDragging = false;   // 区分「拖动环视」与「点击」：拖动过就不触发点击
const navTip = document.getElementById('nav-tip');
function useElevator() {
  // 必须先走到电梯旁；否则按 E 只提示，不传送
  const dElev = Math.hypot(camera.position.x - ELEV_X, camera.position.z - ELEV_Z);
  if (dElev > ELEV_RANGE) {
    if (navTip) {
      navTip.textContent = '先走到电梯旁（右前方玻璃舱）再按 E';
      clearTimeout(useElevator._t);
      useElevator._t = setTimeout(() => {
        if (navTip) navTip.textContent = currentFloor === 1
          ? '一层大厅 · WASD 移动 · 走到电梯旁按 E 上二层 · 点击展品查看详情'
          : '二层回廊 · 点击展品查看详情 · 在电梯旁按 E 返回一层';
      }, 1800);
    }
    return;
  }
  closeDetail();
  if (currentFloor === 1) {
    camera.position.copy(CAM_ELEV2);
    currentFloor = 2;
    if (navTip) navTip.textContent = '已到二层回廊 · 点击展品查看详情 · 在电梯旁按 E 返回一层';
  } else {
    camera.position.copy(CAM_ELEV1);
    currentFloor = 1;
    if (navTip) navTip.textContent = '已到一层大厅 · WASD 移动 · 走到电梯旁按 E 上二层';
  }
  // 面朝展厅中心
  yaw = Math.atan2(-camera.position.x, -camera.position.z);
  pitch = 0;
}
addEventListener('keydown', e => {
  keys[e.key.toLowerCase()] = true;
  if (e.key.toLowerCase() === 'e' && !e.repeat) useElevator();
});
addEventListener('keyup', e => keys[e.key.toLowerCase()] = false);
renderer.domElement.addEventListener('mousedown', e => {
  dragging = true; movedWhileDragging = false;
  lastX = e.clientX; lastY = e.clientY;
});
addEventListener('mouseup', () => dragging = false);
addEventListener('mousemove', e => {
  if (!dragging || detailOpen) return;
  const dx = e.clientX - lastX, dy = e.clientY - lastY;
  if (Math.abs(dx) + Math.abs(dy) > 2) movedWhileDragging = true;   // 超过阈值算拖动
  yaw -= dx * 0.003;
  pitch -= dy * 0.003;
  pitch = Math.max(-1, Math.min(1, pitch));
  lastX = e.clientX; lastY = e.clientY;
});

// ---------- 9. 点击展品 → 详情卡 + 3D 预览 + 光束 ----------
let detailOpen = false;
const view = document.getElementById('model-view');
const pScene = new THREE.Scene();
pScene.background = new THREE.Color(0x0a1420);
const pCamera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
pCamera.position.set(0, 0, 5.6);
pCamera.lookAt(0, 0, 0);
const pRenderer = new THREE.WebGLRenderer({ antialias: true });
pRenderer.setPixelRatio(Math.min(devicePixelRatio, 2));
view.appendChild(pRenderer.domElement);
pScene.add(new THREE.AmbientLight(0xffffff, 0.85));
const pKey = new THREE.DirectionalLight(0xffdca8, 1.5); pKey.position.set(3, 5, 4); pScene.add(pKey);
const pFill = new THREE.DirectionalLight(0x88bbff, 0.7); pFill.position.set(-3, 2, -2); pScene.add(pFill);
const pedestal = new THREE.Mesh(new THREE.CylinderGeometry(1.1, 1.2, 0.3, 32),
  new THREE.MeshStandardMaterial({ color: 0x50463c, roughness: 0.8 }));
pedestal.position.y = -0.15; pScene.add(pedestal);
const pedRing = new THREE.Mesh(new THREE.TorusGeometry(1.1, 0.03, 8, 48), new THREE.MeshBasicMaterial({ color: 0xd4af6a }));
pedRing.rotation.x = Math.PI / 2; pedRing.position.y = 0.01; pScene.add(pedRing);
let previewRoot = null, previewBaseY = 0, pRot = 0, pDrag = false, pLastX = 0;
pRenderer.domElement.addEventListener('mousedown', e => { pDrag = true; pLastX = e.clientX; });
addEventListener('mouseup', () => pDrag = false);
addEventListener('mousemove', e => { if (!pDrag || !detailOpen) return; pRot += (e.clientX - pLastX) * .012; pLastX = e.clientX; });
function sizePreview() {
  const w = view.clientWidth, h = view.clientHeight;
  if (w && h) { pCamera.aspect = w / h; pCamera.updateProjectionMatrix(); pRenderer.setSize(w, h); }
}
const raycaster = new THREE.Raycaster();
const mouse = new THREE.Vector2();
renderer.domElement.addEventListener('click', e => {
  if (detailOpen) return;
  if (movedWhileDragging) { movedWhileDragging = false; return; }   // 拖动环视松手，不算点击
  mouse.x = (e.clientX / innerWidth) * 2 - 1;
  mouse.y = -(e.clientY / innerHeight) * 2 + 1;
  raycaster.setFromCamera(mouse, camera);
  const hits = raycaster.intersectObjects(meshes, true);   // 只检测展品，电梯不再点击传送
  if (!hits.length) return;
  // 展品：详情 + 光束
  let obj = hits[0].object;
  while (obj && meshes.indexOf(obj) === -1) obj = obj.parent;
  if (!obj) return;
  const item = obj.userData;
  if (!item || !item.name || !item.desc) return;
  document.getElementById('info-name').textContent = item.name;
  document.getElementById('info-desc').textContent = item.desc;
  document.getElementById('info-meta').innerHTML = '年代：' + item.era + '<br>来源：' + item.origin;
  document.getElementById('detail-card').style.display = 'flex';
  if (!cardPlaced) centerCard();
  detailOpen = true;
  fireBeam(item);
  if (previewRoot) pScene.remove(previewRoot);
  previewRoot = new THREE.Group();
  const inner = item.model ? item.model.clone(true) : makeFallback(item.color);
  previewRoot.add(inner);
  previewRoot.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(inner);
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  inner.position.sub(center);
  previewRoot.scale.setScalar(1.5);
  previewBaseY = 0;
  const bottomY = -(size.y / 2) * 1.5;
  pedestal.position.y = bottomY - 0.15;
  pedRing.position.y = bottomY + 0.01;
  pScene.add(previewRoot);
  pRot = 0;
  sizePreview();
});
function closeDetail() {
  document.getElementById('detail-card').style.display = 'none';
  detailOpen = false;
  clearBeam();
}
document.getElementById('close-btn').onclick = closeDetail;

// 详情卡拖动：按住右侧文字区或边框可移动，左侧模型区留给旋转预览
const card = document.getElementById('detail-card');
let cardPlaced = false, cardDrag = false, cardSX = 0, cardSY = 0, cardOX = 0, cardOY = 0;
function centerCard() {
  card.style.left = Math.max(0, (innerWidth - card.offsetWidth) / 2) + 'px';
  card.style.top = Math.max(0, (innerHeight - card.offsetHeight) / 2) + 'px';
  cardPlaced = true;
}
card.addEventListener('mousedown', e => {
  if (e.target.closest('#model-view') || e.target.closest('button')) return;
  if (!cardPlaced) centerCard();
  cardDrag = true;
  card.classList.add('dragging');
  cardSX = e.clientX; cardSY = e.clientY;
  cardOX = card.offsetLeft; cardOY = card.offsetTop;
});
addEventListener('mousemove', e => {
  if (!cardDrag) return;
  const x = Math.max(0, Math.min(innerWidth - card.offsetWidth, cardOX + e.clientX - cardSX));
  const y = Math.max(0, Math.min(innerHeight - card.offsetHeight, cardOY + e.clientY - cardSY));
  card.style.left = x + 'px';
  card.style.top = y + 'px';
});
addEventListener('mouseup', () => {
  if (cardDrag) { cardDrag = false; card.classList.remove('dragging'); }
});

// ---------- 10. 访客身份 ----------
const savedName = localStorage.getItem('visitorName');
if (savedName) {
  document.getElementById('enter-box').style.display = 'none';
} else {
  document.getElementById('enter-btn').onclick = () => {
    const name = document.getElementById('visitor-name').value || '匿名访客';
    localStorage.setItem('visitorName', name);
    document.getElementById('enter-box').style.display = 'none';
  };
}

// ---------- 11. 动画循环 ----------
const clock = new THREE.Clock();
function animate() {
  requestAnimationFrame(animate);
  const t = clock.getElapsedTime();
  const speed = 0.22;
  const fx = -Math.sin(yaw), fz = -Math.cos(yaw);
  const rx = Math.cos(yaw), rz = -Math.sin(yaw);
  if (keys['w'] || keys['arrowup']) { camera.position.x += fx * speed; camera.position.z += fz * speed; }
  if (keys['s'] || keys['arrowdown']) { camera.position.x -= fx * speed; camera.position.z -= fz * speed; }
  if (keys['a']) { camera.position.x -= rx * speed; camera.position.z -= rz * speed; }
  if (keys['d']) { camera.position.x += rx * speed; camera.position.z += rz * speed; }
  // 楼层边界：一层限外圈；二层限制走在夹层环上
  const dist = Math.hypot(camera.position.x, camera.position.z);
  if (currentFloor === 2 && dist < 11.2) {
    camera.position.x = camera.position.x / (dist || 1) * 11.2;
    camera.position.z = camera.position.z / (dist || 1) * 11.2;
  }
  const dist2 = Math.hypot(camera.position.x, camera.position.z);
  if (dist2 > 14.5) {
    camera.position.x = camera.position.x / dist2 * 14.5;
    camera.position.z = camera.position.z / dist2 * 14.5;
  }
  camera.position.y = currentFloor === 2 ? MEZZ_Y + 1.6 : 1.6;
  camera.rotation.set(pitch, yaw, 0, 'YXZ');
  // 展品缓慢旋转
  meshes.forEach((h, i) => { h.rotation.y += .004 * (i % 2 ? 1 : -1); });
  core.rotation.y += 0.002;
  coreWire.rotation.x += 0.001;
  ePillar.material.opacity = 0.45 + Math.sin(t * 3) * 0.2;
  dust.rotation.y = t * .01;
  stars.material.opacity = 0.7 + Math.sin(t * 2) * 0.2;
  // 光束：先伸出，再让光点沿线流动
  if (beam.visible) {
    beamGrow = Math.min(1, beamGrow + 0.05);
    beam.scale.y = beamLen * beamGrow;
    beam.position.copy(beamFrom).addScaledVector(beamDir, beamLen * beamGrow / 2);
    beam.material.opacity = 0.6 + Math.sin(t * 8) * 0.25;
    beamFlow = (beamFlow + 0.012) % 1;
    beamDot.position.copy(beamFrom).addScaledVector(beamDir, beamLen * beamFlow);
    coreLight.intensity = 2.2 + 0.8 * Math.sin(t * 8);
  } else {
    coreLight.intensity = 2.2;
  }
  if (detailOpen && previewRoot) previewRoot.rotation.y = previewBaseY + pRot;
  renderer.render(scene, camera);
  if (detailOpen) pRenderer.render(pScene, pCamera);
}
animate();
addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
  sizePreview();
});
