/* 3D WebGL Spatial Acoustic Harmonic Field (custom GLSL shaders + resize/reduced-motion aware) */

(function () {
  "use strict";

  const canvas = document.getElementById("acousticCanvas");
  if (!canvas) return;

  const reducedMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
  let state = {
    mode: 0.0, // 0 = idle, 1 = listening, 2 = correcting/confirming
    energy: 0.15,
    targetEnergy: 0.15,
    primaryRgb: [1.0, 0.33, 0.0],
    secondaryRgb: [0.06, 0.72, 0.51],
  };

  window.SutraAcousticScene = {
    setMode(modeName) {
      if (modeName === "listening") {
        state.mode = 1.0;
        state.targetEnergy = 0.85;
      } else if (modeName === "confirming") {
        state.mode = 2.0;
        state.targetEnergy = 0.55;
      } else {
        state.mode = 0.0;
        state.targetEnergy = 0.16;
      }
    },
    setEnergy(val) {
      state.targetEnergy = Math.max(0.08, Math.min(1.0, val));
    },
    setThemeColors(theme) {
      if (theme === "luminary-gallery") {
        state.primaryRgb = [0.76, 0.25, 0.05];
        state.secondaryRgb = [0.02, 0.47, 0.34];
      } else if (theme === "saffron-brass") {
        state.primaryRgb = [0.83, 0.69, 0.22];
        state.secondaryRgb = [0.2, 0.83, 0.6];
      } else {
        state.primaryRgb = [1.0, 0.33, 0.0];
        state.secondaryRgb = [0.06, 0.72, 0.51];
      }
    },
  };

  const gl = canvas.getContext("webgl2", { alpha: true, antialias: true }) ||
             canvas.getContext("webgl", { alpha: true, antialias: true });

  function syncSize() {
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.floor(rect.width * dpr));
    const h = Math.max(1, Math.floor(rect.height * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      if (gl) gl.viewport(0, 0, w, h);
    }
  }

  window.addEventListener("resize", syncSize);
  if (typeof ResizeObserver !== "undefined") {
    new ResizeObserver(syncSize).observe(canvas);
  }
  syncSize();

  if (!gl) {
    // Clean geometric 2D harmonic ribbon fallback if WebGL is disabled.
    const ctx = canvas.getContext("2d");
    let t = 0;
    function drawFallback() {
      syncSize();
      if (ctx) {
        const w = canvas.width;
        const h = canvas.height;
        ctx.clearRect(0, 0, w, h);
        state.energy += (state.targetEnergy - state.energy) * 0.08;
        ctx.strokeStyle = `rgba(255, 85, 0, ${0.28 + state.energy * 0.35})`;
        ctx.lineWidth = 2;
        for (let ring = 0; ring < 3; ring++) {
          ctx.beginPath();
          for (let x = 0; x <= w; x += 8) {
            const norm = x / Math.max(1, w);
            const y = h * 0.52 + Math.sin(norm * 8 + t + ring * 0.9) * (18 + state.energy * 38);
            if (x === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
          }
          ctx.stroke();
        }
      }
      if (!reducedMotionQuery.matches) {
        t += 0.03;
        requestAnimationFrame(drawFallback);
      }
    }
    drawFallback();
    return;
  }

  const vsSource = `
    attribute vec3 aPos;
    attribute vec3 aNormal;
    uniform float uTime;
    uniform float uEnergy;
    uniform float uAspect;
    varying vec3 vNormal;
    varying float vDisp;
    void main() {
      float wave = sin(aPos.x * 3.8 + uTime * 2.1) * cos(aPos.y * 3.4 - uTime * 1.7);
      float disp = wave * (0.045 + uEnergy * 0.16);
      vec3 displaced = aPos + aNormal * disp;
      float rot = uTime * 0.28;
      float c = cos(rot);
      float s = sin(rot);
      vec3 rotated = vec3(
        displaced.x * c - displaced.z * s,
        displaced.y * 0.92 + displaced.z * 0.18,
        displaced.x * s + displaced.z * c
      );
      rotated.x = rotated.x / max(0.8, uAspect * 0.72) + 0.38;
      rotated.z -= 1.65;
      vNormal = normalize(vec3(
        aNormal.x * c - aNormal.z * s,
        aNormal.y,
        aNormal.x * s + aNormal.z * c
      ));
      vDisp = disp;
      gl_Position = vec4(rotated.xy / -rotated.z * 1.55, rotated.z * 0.15, 1.0);
    }
  `;

  const fsSource = `
    precision mediump float;
    uniform vec3 uPrimary;
    uniform vec3 uSecondary;
    uniform float uMode;
    uniform float uEnergy;
    varying vec3 vNormal;
    varying float vDisp;
    void main() {
      vec3 DirectionalLight = normalize(vec3(0.65, 0.85, 0.72));
      float diff = max(dot(normalize(vNormal), DirectionalLight), 0.0);
      float fresnel = pow(1.0 - max(dot(normalize(vNormal), vec3(0.0, 0.0, 1.0)), 0.0), 2.4);
      vec3 baseTone = mix(uPrimary, uSecondary, smoothstep(0.0, 2.0, uMode) * 0.65 + fresnel * 0.35);
      vec3 lit = baseTone * (0.16 + diff * 0.45 + fresnel * (0.55 + uEnergy * 0.45));
      float alpha = clamp(0.18 + fresnel * 0.52 + abs(vDisp) * 1.1, 0.12, 0.72);
      gl_FragColor = vec4(lit, alpha);
    }
  `;

  function compileShader(type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    return sh;
  }

  const prog = gl.createProgram();
  gl.attachShader(prog, compileShader(gl.VERTEX_SHADER, vsSource));
  gl.attachShader(prog, compileShader(gl.FRAGMENT_SHADER, fsSource));
  gl.linkProgram(prog);
  gl.useProgram(prog);

  // Build parametric 3D acoustic torus-ribbon lattice
  const positions = [];
  const normals = [];
  const uSegs = 64;
  const vSegs = 28;
  const R = 0.56;
  const r = 0.19;

  for (let i = 0; i < uSegs; i++) {
    const u0 = (i / uSegs) * Math.PI * 2;
    const u1 = ((i + 1) / uSegs) * Math.PI * 2;
    for (let j = 0; j < vSegs; j++) {
      const v0 = (j / vSegs) * Math.PI * 2;
      const v1 = ((j + 1) / vSegs) * Math.PI * 2;
      const pts = [
        [u0, v0], [u1, v0], [u1, v1],
        [u0, v0], [u1, v1], [u0, v1],
      ];
      for (const [u, v] of pts) {
        const nx = Math.cos(v) * Math.cos(u);
        const ny = Math.sin(v);
        const nz = Math.cos(v) * Math.sin(u);
        positions.push((R + r * Math.cos(v)) * Math.cos(u), r * Math.sin(v), (R + r * Math.cos(v)) * Math.sin(u));
        normals.push(nx, ny, nz);
      }
    }
  }

  const posBuf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, posBuf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(positions), gl.STATIC_DRAW);
  const aPos = gl.getAttribLocation(prog, "aPos");
  gl.enableVertexAttribArray(aPos);
  gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 0, 0);

  const normBuf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, normBuf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(normals), gl.STATIC_DRAW);
  const aNormal = gl.getAttribLocation(prog, "aNormal");
  gl.enableVertexAttribArray(aNormal);
  gl.vertexAttribPointer(aNormal, 3, gl.FLOAT, false, 0, 0);

  const uTime = gl.getUniformLocation(prog, "uTime");
  const uEnergy = gl.getUniformLocation(prog, "uEnergy");
  const uAspect = gl.getUniformLocation(prog, "uAspect");
  const uPrimary = gl.getUniformLocation(prog, "uPrimary");
  const uSecondary = gl.getUniformLocation(prog, "uSecondary");
  const uMode = gl.getUniformLocation(prog, "uMode");

  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

  const vertCount = positions.length / 3;
  let startMs = performance.now();

  function renderFrame(nowMs) {
    syncSize();
    state.energy += (state.targetEnergy - state.energy) * 0.08;
    const elapsed = (nowMs - startMs) * 0.001;
    const aspect = canvas.width / Math.max(1, canvas.height);

    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

    gl.uniform1f(uTime, reducedMotionQuery.matches ? 0.5 : elapsed);
    gl.uniform1f(uEnergy, state.energy);
    gl.uniform1f(uAspect, aspect);
    gl.uniform1f(uMode, state.mode);
    gl.uniform3fv(uPrimary, state.primaryRgb);
    gl.uniform3fv(uSecondary, state.secondaryRgb);

    gl.drawArrays(gl.LINES, 0, vertCount);
    if (!reducedMotionQuery.matches) {
      requestAnimationFrame(renderFrame);
    }
  }

  requestAnimationFrame(renderFrame);
})();
