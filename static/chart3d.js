/* Dependency-free 3D bar chart (canvas, perspective projection).
 *
 *   const chart = new Bars3D(canvas, tooltipEl);
 *   chart.setData({rows, cols, values, colorBy:'col'|'row', format: n => '...', unit: 'Sales'});
 *
 * Drag (mouse or touch) to rotate, wheel to zoom, hover a bar for its value.
 * It auto-rotates gently until the user interacts, and respects reduced motion.
 */
(function () {
  const PALETTE = ['#55e2d1', '#7795ff', '#a58aff', '#ffb86b', '#f17f9b', '#76c8ff', '#b9d47b', '#e1a6ff'];

  function shade(hex, f) {
    const n = parseInt(hex.slice(1), 16);
    const c = v => Math.max(0, Math.min(255, Math.round(v)));
    return `rgb(${c(((n >> 16) & 255) * f)},${c(((n >> 8) & 255) * f)},${c((n & 255) * f)})`;
  }

  function inside(poly, x, y) {
    let hit = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [xi, yi] = poly[i], [xj, yj] = poly[j];
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) hit = !hit;
    }
    return hit;
  }

  // convex hull (monotone chain): [{x,y}] -> [[x,y]]
  function hull(points) {
    const pts = points.map(p => [p.x, p.y]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    if (pts.length < 3) return pts;
    const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const half = list => {
      const out = [];
      for (const p of list) {
        while (out.length >= 2 && cross(out[out.length - 2], out[out.length - 1], p) <= 0) out.pop();
        out.push(p);
      }
      out.pop();
      return out;
    };
    return half(pts).concat(half(pts.slice().reverse()));
  }

  class Bars3D {
    constructor(canvas, tooltip) {
      this.canvas = canvas;
      this.ctx = canvas.getContext('2d');
      this.tip = tooltip;
      this.data = null;
      this.yaw = -0.62;
      this.pitch = 0.55;
      this.zoom = 1;
      this.drag = null;
      this.auto = !(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);
      this.hover = null;
      this.hits = [];
      this.progress = 1;
      this.raf = 0;
      this.last = 0;
      canvas.style.touchAction = 'pan-y';
      canvas.addEventListener('pointerdown', e => this.onDown(e));
      canvas.addEventListener('pointermove', e => this.onMove(e));
      canvas.addEventListener('pointerup', e => this.onUp(e));
      canvas.addEventListener('pointercancel', e => this.onUp(e));
      canvas.addEventListener('pointerleave', () => { if (!this.drag) this.setHover(null); });
      canvas.addEventListener('wheel', e => {
        e.preventDefault();
        this.zoom = Math.max(0.6, Math.min(1.8, this.zoom * (e.deltaY < 0 ? 1.08 : 0.92)));
        this.auto = false;
        this.kick();
      }, { passive: false });
      if (window.ResizeObserver) new ResizeObserver(() => this.kick()).observe(canvas.parentElement);
    }

    setData(data, animate = true) {
      this.data = data;
      this.max = Math.max(1e-9, ...data.values.flat());
      this.progress = animate ? 0 : 1;
      this.hover = null;
      if (this.tip) this.tip.hidden = true;
      this.kick();
    }

    colorOf(r, c) {
      return PALETTE[(this.data.colorBy === 'row' ? r : c) % PALETTE.length];
    }

    kick() {
      if (this.raf) return;
      this.last = performance.now();
      this.raf = requestAnimationFrame(t => this.frame(t));
    }

    frame(now) {
      this.raf = 0;
      const dt = Math.min(0.05, (now - this.last) / 1000);
      this.last = now;
      let again = false;
      if (this.progress < 1) { this.progress = Math.min(1, this.progress + dt / 0.9); again = true; }
      if (this.auto && !this.drag && !this.hover) { this.yaw += dt * 0.12; again = true; }
      this.draw();
      if (again && !document.hidden) this.raf = requestAnimationFrame(t => this.frame(t));
    }

    /* ---------- interaction ---------- */
    onDown(e) {
      this.drag = { x: e.clientX, y: e.clientY, yaw: this.yaw, pitch: this.pitch };
      this.canvas.setPointerCapture(e.pointerId);
      this.auto = false;
    }
    onMove(e) {
      const rect = this.canvas.getBoundingClientRect();
      if (this.drag) {
        this.yaw = this.drag.yaw + (e.clientX - this.drag.x) * 0.008;
        this.pitch = Math.max(0.15, Math.min(1.3, this.drag.pitch + (e.clientY - this.drag.y) * 0.006));
        this.kick();
      }
      this.pointer = { x: e.clientX - rect.left, y: e.clientY - rect.top };
      this.setHover(this.pick(this.pointer.x, this.pointer.y));
    }
    onUp(e) {
      try { this.canvas.releasePointerCapture(e.pointerId); } catch (_) { /* already released */ }
      this.drag = null;
    }
    pick(x, y) {
      for (let i = this.hits.length - 1; i >= 0; i--) if (inside(this.hits[i].poly, x, y)) return this.hits[i];
      return null;
    }
    setHover(hit) {
      const same = (!hit && !this.hover) || (hit && this.hover && hit.r === this.hover.r && hit.c === this.hover.c);
      if (!same) { this.hover = hit; this.kick(); }
      if (!this.tip) return;
      if (!hit) { this.tip.hidden = true; return; }
      const d = this.data;
      const value = d.values[hit.r][hit.c];
      const total = d.values.flat().reduce((a, b) => a + b, 0);
      this.tip.replaceChildren(
        Object.assign(document.createElement('b'), { textContent: `${d.rows[hit.r]} · ${d.cols[hit.c]}` }),
        Object.assign(document.createElement('span'), { textContent: `${d.unit || 'Value'}: ${d.format(value)}` }),
        Object.assign(document.createElement('em'), { textContent: total ? `${(value / total * 100).toFixed(1)}% of total` : '' })
      );
      this.tip.hidden = false;
      const w = this.canvas.clientWidth;
      this.tip.style.left = Math.min(w - 190, Math.max(4, this.pointer.x + 14)) + 'px';
      this.tip.style.top = Math.max(4, this.pointer.y - 12) + 'px';
    }

    /* ---------- rendering ---------- */
    draw() {
      const canvas = this.canvas, ctx = this.ctx, d = this.data;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const W = canvas.clientWidth, H = canvas.clientHeight;
      if (!W || !H || !d) return;
      if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
        canvas.width = Math.round(W * dpr);
        canvas.height = Math.round(H * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);

      const R = d.rows.length, C = d.cols.length;
      const gap = 0.3;                                   // empty fraction of each cell around a bar
      const spanX = C, spanZ = R;
      const maxH = Math.min(4, (spanX + spanZ) / 2 * 0.42);
      const radius = Math.hypot(spanX, spanZ) / 2;
      const dist = radius * 3;
      const cy = Math.cos(this.yaw), sy = Math.sin(this.yaw);
      const cp = Math.cos(this.pitch), sp = Math.sin(this.pitch);
      const x0 = -spanX / 2, z0 = -spanZ / 2;

      // world (x right, y up, z depth) -> unit-scale screen space. The camera looks down at the
      // floor by `pitch`; larger z2 means further from the viewer.
      const raw = (x, y, z) => {
        const x1 = x * cy - z * sy, z1 = x * sy + z * cy;
        const y2 = y * cp + z1 * sp, z2 = z1 * cp - y * sp;
        const persp = dist / (dist + z2);
        return { x: x1 * persp, y: y2 * persp, z: z2 };
      };
      // Auto-fit: scale and centre so the whole scene (floor + tallest bars) stays inside the
      // canvas at any rotation, leaving room for the axis labels.
      let lo = { x: Infinity, y: Infinity }, hi = { x: -Infinity, y: -Infinity };
      for (const x of [x0, x0 + spanX]) for (const z of [z0, z0 + spanZ]) for (const y of [0, maxH]) {
        const p = raw(x, y, z);
        lo = { x: Math.min(lo.x, p.x), y: Math.min(lo.y, p.y) };
        hi = { x: Math.max(hi.x, p.x), y: Math.max(hi.y, p.y) };
      }
      const padX = Math.min(90, W * 0.16), padTop = 22, padBottom = 40;
      const fit = Math.min((W - 2 * padX) / (hi.x - lo.x), (H - padTop - padBottom) / (hi.y - lo.y)) * this.zoom;
      const ox = W / 2 - ((lo.x + hi.x) / 2) * fit;
      const oy = padTop + (H - padTop - padBottom) / 2 + ((lo.y + hi.y) / 2) * fit;
      const P = (x, y, z) => {
        const p = raw(x, y, z);
        return { x: ox + p.x * fit, y: oy - p.y * fit, z: p.z };
      };

      // floor + grid
      const floor = [P(x0, 0, z0), P(x0 + spanX, 0, z0), P(x0 + spanX, 0, z0 + spanZ), P(x0, 0, z0 + spanZ)];
      ctx.beginPath();
      floor.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
      ctx.closePath();
      ctx.fillStyle = 'rgba(110,145,255,0.07)';
      ctx.fill();
      ctx.strokeStyle = 'rgba(140,165,215,0.3)';
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.strokeStyle = 'rgba(140,165,215,0.13)';
      ctx.beginPath();
      for (let i = 1; i < C; i++) { const a = P(x0 + i, 0, z0), b = P(x0 + i, 0, z0 + spanZ); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); }
      for (let j = 1; j < R; j++) { const a = P(x0, 0, z0 + j), b = P(x0 + spanX, 0, z0 + j); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); }
      ctx.stroke();

      // bars, far to near (painter's algorithm)
      const ease = 1 - Math.pow(1 - this.progress, 3);
      const bars = [];
      for (let r = 0; r < R; r++) for (let c = 0; c < C; c++) {
        const cx = x0 + c + 0.5, cz = z0 + r + 0.5;
        bars.push({ r, c, cx, cz, depth: P(cx, 0, cz).z });
      }
      bars.sort((a, b) => b.depth - a.depth);
      this.hits = [];
      const half = (1 - gap) / 2;
      const faceDefs = [  // corner indices into the 8-point box, outward normal, brightness
        [[0, 1, 5, 4], [0, 0, -1], 0.8],
        [[1, 2, 6, 5], [1, 0, 0], 0.62],
        [[2, 3, 7, 6], [0, 0, 1], 0.72],
        [[3, 0, 4, 7], [-1, 0, 0], 0.55],
        [[4, 5, 6, 7], [0, 1, 0], 1.12],
      ];

      for (const b of bars) {
        const h = Math.max(0.02, (d.values[b.r][b.c] / this.max) * maxH * ease);
        const hovered = this.hover && this.hover.r === b.r && this.hover.c === b.c;
        const base = this.colorOf(b.r, b.c);
        const xa = b.cx - half, xb = b.cx + half, za = b.cz - half, zb = b.cz + half;
        const box = [
          P(xa, 0, za), P(xb, 0, za), P(xb, 0, zb), P(xa, 0, zb),
          P(xa, h, za), P(xb, h, za), P(xb, h, zb), P(xa, h, zb),
        ];
        const used = [];
        for (const [idx, n, light] of faceDefs) {
          // outward normal in camera space; visible when it points toward the viewer (negative z)
          const z1 = n[0] * sy + n[2] * cy;
          const nz = z1 * cp - n[1] * sp;
          if (nz >= -1e-4) continue;
          const pts = idx.map(i => box[i]);
          used.push(...pts);
          ctx.beginPath();
          pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
          ctx.closePath();
          ctx.fillStyle = shade(base, light * (hovered ? 1.2 : 1));
          ctx.fill();
          ctx.strokeStyle = hovered ? 'rgba(255,255,255,0.85)' : 'rgba(8,13,24,0.55)';
          ctx.lineWidth = hovered ? 1.4 : 0.8;
          ctx.stroke();
        }
        if (used.length) this.hits.push({ r: b.r, c: b.c, poly: hull(used) });
      }

      // axis labels, placed outside the floor edges that face left/front on screen
      const fontPx = W < 520 ? 9.5 : 11;
      ctx.font = `${fontPx}px "DM Sans", sans-serif`;
      ctx.fillStyle = '#c3d0e8';
      ctx.strokeStyle = 'rgba(8,13,24,0.9)';   // dark halo keeps labels readable over bars
      ctx.lineWidth = 3;
      ctx.lineJoin = 'round';
      // draw a label unless it would overlap one already drawn (keeps small screens legible)
      const placed = [];
      const label = (text, x, y, align, baseline) => {
        const w = ctx.measureText(text).width;
        const left = align === 'right' ? x - w : align === 'center' ? x - w / 2 : x;
        const top = baseline === 'middle' ? y - fontPx / 2 : y;
        const rect = [left - 2, top - 1, left + w + 2, top + fontPx + 1];
        if (placed.some(q => rect[0] < q[2] && rect[2] > q[0] && rect[1] < q[3] && rect[3] > q[1])) return;
        placed.push(rect);
        ctx.textAlign = align; ctx.textBaseline = baseline;
        ctx.strokeText(text, x, y); ctx.fillText(text, x, y);
      };
      const leftSide = P(x0, 0, 0).x <= P(x0 + spanX, 0, 0).x ? -1 : 1;   // which x-edge is on the left
      const rowX = leftSide < 0 ? x0 - 0.3 : x0 + spanX + 0.3;
      for (let r = 0; r < R; r++) {
        const p = P(rowX, 0, z0 + r + 0.5);
        label(String(d.rows[r]), p.x, p.y, leftSide < 0 ? 'right' : 'left', 'middle');
      }
      const frontSide = P(0, 0, z0).z <= P(0, 0, z0 + spanZ).z ? -1 : 1;   // which z-edge is nearer
      const colZ = frontSide < 0 ? z0 - 0.3 : z0 + spanZ + 0.3;
      for (let c = 0; c < C; c++) {
        const p = P(x0 + c + 0.5, 0, colZ);
        label(String(d.cols[c]), p.x, p.y + 2, 'center', 'top');
      }
    }
  }

  window.Bars3D = Bars3D;
  window.BARS3D_PALETTE = PALETTE;
})();
