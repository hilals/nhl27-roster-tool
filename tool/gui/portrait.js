// RGBA (512x340) -> DXT5 (BC3) .dds with a full mip chain, exactly the layout the patched emulator wants for user/portrait_override/<player id>.dds
(function (root) {
  const W = 512, H = 340;

  function mipChain(rgba, w, h) {            // alpha-weighted 2x2 box filter; levels until 1x1 (340 -> 10 levels)
    const out = [{ w, h, d: rgba }];
    while (w > 1 || h > 1) {
      const nw = Math.max(1, w >> 1), nh = Math.max(1, h >> 1), src = out[out.length - 1].d, d = new Uint8ClampedArray(nw * nh * 4);
      for (let y = 0; y < nh; y++) for (let x = 0; x < nw; x++) {
        let r = 0, g = 0, b = 0, a = 0;
        for (let dy = 0; dy < 2; dy++) for (let dx = 0; dx < 2; dx++) {
          const sx = Math.min(w - 1, 2 * x + dx), sy = Math.min(h - 1, 2 * y + dy), i = (sy * w + sx) * 4, al = src[i + 3];
          r += src[i] * al; g += src[i + 1] * al; b += src[i + 2] * al; a += al;
        }
        const o = (y * nw + x) * 4;
        if (a > 0) { d[o] = r / a; d[o + 1] = g / a; d[o + 2] = b / a; d[o + 3] = a / 4; }
        else { const i = (Math.min(h - 1, 2 * y) * w + Math.min(w - 1, 2 * x)) * 4; d[o] = src[i]; d[o + 1] = src[i + 1]; d[o + 2] = src[i + 2]; d[o + 3] = 0; }
      }
      out.push({ w: nw, h: nh, d }); w = nw; h = nh;
    }
    return out;
  }

  const q565 = (r, g, b) => ((Math.round(r * 31 / 255) << 11) | (Math.round(g * 63 / 255) << 5) | Math.round(b * 31 / 255));
  const d565 = c => { const r = (c >> 11) & 31, g = (c >> 5) & 63, b = c & 31; return [(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)]; };

  function encodeBlock(px, out, o) {          // px: 16 x [r,g,b,a]
    // ---- alpha (8-value mode)
    let amax = 0, amin = 255;
    for (const p of px) { if (p[3] > amax) amax = p[3]; if (p[3] < amin) amin = p[3]; }
    let a0 = amax, a1 = amin; const al = [a0, a1];
    if (a0 > a1) for (let i = 1; i <= 6; i++) al.push(Math.round(((7 - i) * a0 + i * a1) / 7));
    else { a0 = a1 = amax; }
    let abits = 0n;
    for (let i = 0; i < 16; i++) {
      let best = 0, bd = 1e9;
      if (amax !== amin) for (let k = 0; k < 8; k++) { const dd = Math.abs(px[i][3] - al[k]); if (dd < bd) { bd = dd; best = k; } }
      abits |= BigInt(best) << BigInt(3 * i);
    }
    out[o] = a0; out[o + 1] = a1;
    for (let i = 0; i < 6; i++) out[o + 2 + i] = Number((abits >> BigInt(8 * i)) & 255n);
    // ---- colour: endpoints along the principal axis of the visible pixels
    let vis = px.filter(p => p[3] > 8); if (!vis.length) vis = px;
    const n = vis.length; let mr = 0, mg = 0, mb = 0;
    for (const p of vis) { mr += p[0]; mg += p[1]; mb += p[2]; } mr /= n; mg /= n; mb /= n;
    let cxx = 0, cxy = 0, cxz = 0, cyy = 0, cyz = 0, czz = 0;
    for (const p of vis) { const x = p[0] - mr, y = p[1] - mg, z = p[2] - mb; cxx += x * x; cxy += x * y; cxz += x * z; cyy += y * y; cyz += y * z; czz += z * z; }
    let v = [1, 1, 1];
    for (let it = 0; it < 6; it++) {
      const nx = cxx * v[0] + cxy * v[1] + cxz * v[2], ny = cxy * v[0] + cyy * v[1] + cyz * v[2], nz = cxz * v[0] + cyz * v[1] + czz * v[2];
      const l = Math.hypot(nx, ny, nz) || 1; v = [nx / l, ny / l, nz / l];
    }
    let tmin = 1e9, tmax = -1e9;
    for (const p of vis) { const t = (p[0] - mr) * v[0] + (p[1] - mg) * v[1] + (p[2] - mb) * v[2]; if (t < tmin) tmin = t; if (t > tmax) tmax = t; }
    const clamp = x => Math.max(0, Math.min(255, x));
    const e0 = [clamp(mr + v[0] * tmax), clamp(mg + v[1] * tmax), clamp(mb + v[2] * tmax)], e1 = [clamp(mr + v[0] * tmin), clamp(mg + v[1] * tmin), clamp(mb + v[2] * tmin)];
    let c0 = q565(...e0), c1 = q565(...e1);
    const pal = [d565(c0), d565(c1)];
    pal.push(pal[0].map((x, k) => Math.round((2 * x + pal[1][k]) / 3)), pal[0].map((x, k) => Math.round((x + 2 * pal[1][k]) / 3)));
    let cbits = 0;
    if (c0 !== c1) for (let i = 0; i < 16; i++) {
      let best = 0, bd = 1e18;
      for (let k = 0; k < 4; k++) { const dd = (px[i][0] - pal[k][0]) ** 2 + (px[i][1] - pal[k][1]) ** 2 + (px[i][2] - pal[k][2]) ** 2; if (dd < bd) { bd = dd; best = k; } }
      cbits |= best << (2 * i);
    }
    // BC3 colour block is always 4-colour mode, so c0 < c1 is fine
    out[o + 8] = c0 & 255; out[o + 9] = c0 >> 8; out[o + 10] = c1 & 255; out[o + 11] = c1 >> 8;
    out[o + 12] = cbits & 255; out[o + 13] = (cbits >> 8) & 255; out[o + 14] = (cbits >> 16) & 255; out[o + 15] = (cbits >>> 24) & 255;
  }

  function encodeLevel(L) {
    const bw = Math.ceil(L.w / 4), bh = Math.ceil(L.h / 4), out = new Uint8Array(bw * bh * 16), px = new Array(16);
    for (let by = 0; by < bh; by++) for (let bx = 0; bx < bw; bx++) {
      for (let j = 0; j < 4; j++) for (let i = 0; i < 4; i++) {
        const x = Math.min(L.w - 1, bx * 4 + i), y = Math.min(L.h - 1, by * 4 + j), k = (y * L.w + x) * 4;
        px[j * 4 + i] = [L.d[k], L.d[k + 1], L.d[k + 2], L.d[k + 3]];
      }
      encodeBlock(px, out, (by * bw + bx) * 16);
    }
    return out;
  }

  function toDDS(rgba) {                      // rgba: Uint8ClampedArray of 512*340*4 (straight alpha)
    if (rgba.length !== W * H * 4) throw new Error('image must be 512x340');
    const lv = mipChain(rgba, W, H).map(encodeLevel), total = lv.reduce((s, x) => s + x.length, 0);
    const buf = new Uint8Array(128 + total), dv = new DataView(buf.buffer);
    buf.set([0x44, 0x44, 0x53, 0x20]);
    const set = (off, v) => dv.setUint32(off, v, true);
    set(4, 124); set(8, 0x000A1007); set(12, H); set(16, W); set(20, lv[0].length); set(28, lv.length);
    set(76, 32); set(80, 4); buf.set([0x44, 0x58, 0x54, 0x35], 84); set(108, 0x401008);
    let p = 128; for (const x of lv) { buf.set(x, p); p += x.length; }
    return buf;
  }

  const api = { W, H, toDDS, mipChain };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.Portrait = api;
})(typeof window !== 'undefined' ? window : globalThis);
