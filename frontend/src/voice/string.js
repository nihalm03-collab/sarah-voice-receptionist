// A smile-shaped line made of a few vibrating modes. Pluck it, or drive it with a voice level (0..1).
export class Str {
  constructor(cv, sag = 0.12, color = '236,208,138') { this.cv = cv; this.sag = sag; this.col = color; this.a = [0, 0, 0, 0, 0]; this.v = [0, 0, 0, 0, 0]; this.drive = 0; this.t = 0; }
  size() { const r = devicePixelRatio || 1, b = this.cv.getBoundingClientRect(); this.W = b.width; this.H = b.height; this.cv.width = b.width * r; this.cv.height = b.height * r; this.x = this.cv.getContext('2d'); this.x.setTransform(r, 0, 0, r, 0, 0); }
  y(u) { let s = this.H / 2 + this.sag * this.H * (Math.sin(Math.PI * u) - 0.5); this.a.forEach((a, n) => { s += a * Math.sin((n + 1) * Math.PI * u); }); return s; }
  pluck(u, amp) { this.a.forEach((_, n) => { this.a[n] += amp * Math.sin((n + 1) * Math.PI * u) / Math.pow(n + 1, 0.8); this.v[n] = 0; }); }
  step(dt) {
    this.t += dt;
    this.a.forEach((a, n) => {
      const k = n + 1;
      if (this.drive > 0) { this.a[n] += (this.drive * 34 * Math.sin(this.t * (4 + 2.3 * k) + k * 1.7) / k - a) * 0.22; this.v[n] = 0; }
      else { const w = 5.5 * k; this.v[n] += (-w * w * a - (2 + 0.9 * k) * this.v[n]) * dt; this.a[n] += this.v[n] * dt; }
    });
  }
  draw() {
    if (!this.W || !this.x) return;
    const x = this.x, c = this.col, g = x.createLinearGradient(0, 0, this.W, 0);
    [[0, 0], [0.2, 1], [0.8, 1], [1, 0]].forEach(([o, al]) => g.addColorStop(o, `rgba(${c},${al})`));
    x.clearRect(0, 0, this.W, this.H); x.beginPath();
    for (let i = 0; i <= 120; i++) { const u = i / 120; if (i) x.lineTo(u * this.W, this.y(u)); else x.moveTo(0, this.y(0)); }
    x.strokeStyle = g; x.lineWidth = 2.6; x.shadowColor = `rgba(${c},.8)`; x.shadowBlur = 14; x.stroke();
  }
}
export function loop(fn) { let id, last = performance.now(); const f = (n) => { fn(Math.min(0.05, (n - last) / 1000)); last = n; id = requestAnimationFrame(f); }; id = requestAnimationFrame(f); return () => cancelAnimationFrame(id); }
