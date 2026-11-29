import {
  BufferAttribute,
  BufferGeometry,
  Color,
  PerspectiveCamera,
  Points,
  PointsMaterial,
  Scene,
  WebGLRenderer,
} from "three";

const TAU = 2 * Math.PI;
const CAMERA_X = [0, -0.7, 0.35, 0];
const CAMERA_Y = [0.15, 0.4, 0, -0.25];

function shapes(count: number) {
  const result = Array.from({ length: 4 }, () => new Float32Array(count * 3));
  let seed = 18;
  const random = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 2 ** 32;
  };
  for (let index = 0; index < count; index++) {
    const a = random();
    const b = random();
    const c = random();
    const row = Math.floor(b * 31);
    const x = (a - 0.5) * 5.9 * (row % 5 === 0 ? 0.66 : 1);
    const y = (row / 31 - 0.5) * 6.1;
    const breakLine = 0.24 * Math.sin(y * 3.2) + 0.12 * y;
    const shard = x >= breakLine ? 1 : -1;
    const angle = a * TAU;
    const radius = b < 0.48 ? 2.58 + c * 0.3 : 1.98 + c * 0.11;
    const ring = Math.floor(b * 8);
    const waveRadius = 0.34 + ring * 0.48 + 0.19 * c;
    const check = b > 0.73;
    const checkX = a < 0.38 ? -1.05 + a * 1.65 : -0.42 + (a - 0.38) * 2.55;
    const checkY = a < 0.38 ? 0.14 - a * 1.6 : -0.47 + (a - 0.38) * 2.34;
    result[0].set([x + y * 0.17, y, (c - 0.5) * 0.38], index * 3);
    result[1].set([x + shard * (0.64 + c * 0.45), y + shard * 0.3, shard * (c - 0.5) * 2], index * 3);
    result[2].set(check
      ? [checkX + (c - 0.5) * 0.23, checkY + (c - 0.5) * 0.25, 0.15 * c]
      : [radius * Math.cos(angle), radius * Math.sin(angle), (c - 0.5) * 0.34], index * 3);
    result[3].set([
      waveRadius * Math.cos(angle),
      waveRadius * Math.sin(angle) * 0.75,
      0.5 * Math.sin(waveRadius * 2.4 + angle) + c * 0.42,
    ], index * 3);
  }
  return result;
}

export function createHomeParticles(canvas: HTMLCanvasElement, count: number) {
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: false, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, count > 2500 ? 1.5 : 1));
  const scene = new Scene();
  const camera = new PerspectiveCamera(39, 1, 0.1, 70);
  const states = shapes(count);
  const positions = new Float32Array(states[0]);
  const geometry = new BufferGeometry();
  const attribute = new BufferAttribute(positions, 3);
  geometry.setAttribute("position", attribute);
  const colors = ["#98abff", "#ff623f", "#7cf5c2", "#e7fff6"].map((color) => new Color(color));
  const material = new PointsMaterial({ color: colors[0], size: 0.045, transparent: true, opacity: 0.83 });
  const points = new Points(geometry, material);
  points.frustumCulled = false;
  scene.add(points);

  function resize() {
    const width = Math.max(canvas.clientWidth, 1);
    const height = Math.max(canvas.clientHeight, 1);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
  }

  function render(progress: number, pointerX: number, pointerY: number) {
    const phase = Math.min(3, Math.max(0, progress * 3.24 - 0.08));
    const from = Math.floor(phase);
    const to = Math.min(from + 1, 3);
    const step = phase - from;
    const mix = step * step * (3 - 2 * step);
    const start = states[from];
    const end = states[to];
    for (let offset = 0; offset < positions.length; offset++) {
      positions[offset] = start[offset] + (end[offset] - start[offset]) * mix;
    }
    attribute.needsUpdate = true;
    material.color.copy(colors[from]).lerp(colors[to], mix);
    camera.position.set(
      CAMERA_X[from] + (CAMERA_X[to] - CAMERA_X[from]) * mix + pointerX * 1.2,
      CAMERA_Y[from] + (CAMERA_Y[to] - CAMERA_Y[from]) * mix + pointerY * 1.2,
      Math.max(12, 10.5 / camera.aspect),
    );
    camera.lookAt(0, 0, 0);
    points.rotation.y = -0.16 + progress * 0.45;
    renderer.render(scene, camera);
  }

  return {
    resize,
    render,
    dispose() {
      geometry.dispose();
      material.dispose();
      renderer.dispose();
    },
  };
}
