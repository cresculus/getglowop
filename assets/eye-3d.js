import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.169.0/build/three.module.js";

(function initGlowEye3D() {
  var host = document.getElementById("eye3dStage");
  if (!host) return;

  var fallbackImg = host.querySelector(".eye-stage-img");
  var reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
  } catch (e) {
    return; // keep fallback image
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.12;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  var canvas = renderer.domElement;
  canvas.className = "eye-3d-canvas";
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "Interactive 3D glowing GLOW Ops eyeball — move pointer or drag to rotate");
  host.appendChild(canvas);
  if (fallbackImg) fallbackImg.style.display = "none";

  var scene = new THREE.Scene();
  var camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
  camera.position.set(0, 0, 5.2);

  // Studio lighting for luxurious 3D volume + catchlights
  scene.add(new THREE.AmbientLight(0xdfffa0, 0.45));

  var keyLight = new THREE.DirectionalLight(0xffffff, 2.2);
  keyLight.position.set(3.2, 4.2, 5.0);
  scene.add(keyLight);

  var rimLight = new THREE.PointLight(0xbff747, 5.5, 14, 1.5);
  rimLight.position.set(-3.4, -2.2, 2.5);
  scene.add(rimLight);

  var topRim = new THREE.PointLight(0xd9ff7a, 3.2, 12, 1.6);
  topRim.position.set(0, 3.8, -2.5);
  scene.add(topRim);

  var fillLight = new THREE.DirectionalLight(0x8fd62a, 0.8);
  fillLight.position.set(-4, 1, 3);
  scene.add(fillLight);

  // Build procedural high-res iris texture (emerald + glowing lime fibers)
  function makeIrisTexture() {
    var size = 512;
    var c = document.createElement("canvas");
    c.width = size;
    c.height = size;
    var ctx = c.getContext("2d");
    var cx = size / 2;
    var cy = size / 2;
    var r = size / 2;

    var grad = ctx.createRadialGradient(cx, cy, r * 0.18, cx, cy, r);
    grad.addColorStop(0.0, "#0b1409");
    grad.addColorStop(0.28, "#1b3d0b");
    grad.addColorStop(0.52, "#5ba815");
    grad.addColorStop(0.78, "#9de62e");
    grad.addColorStop(0.92, "#35660c");
    grad.addColorStop(1.0, "#0d1a07");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);

    // Radial iris fibers
    for (var i = 0; i < 240; i++) {
      var a = (i / 240) * Math.PI * 2;
      var inner = r * (0.28 + (i % 5) * 0.02);
      var outer = r * (0.86 + (i % 3) * 0.03);
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * inner, cy + Math.sin(a) * inner);
      ctx.lineTo(cx + Math.cos(a + 0.015) * outer, cy + Math.sin(a + 0.015) * outer);
      ctx.strokeStyle = i % 2 === 0 ? "rgba(210, 255, 110, 0.28)" : "rgba(18, 42, 8, 0.34)";
      ctx.lineWidth = i % 3 === 0 ? 2.2 : 1.1;
      ctx.stroke();
    }

    var tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }

  // Build procedural subtle glowing lime sclera texture
  function makeScleraTexture() {
    var size = 512;
    var c = document.createElement("canvas");
    c.width = size;
    c.height = size;
    var ctx = c.getContext("2d");
    var grad = ctx.createLinearGradient(0, 0, 0, size);
    grad.addColorStop(0, "#b8f23d");
    grad.addColorStop(0.5, "#9fe024");
    grad.addColorStop(1, "#7ab812");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);

    var tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }

  // Eyeball group (rotates as a unit)
  var eyeGroup = new THREE.Group();
  scene.add(eyeGroup);

  var R = 1.42;

  // 1. Main glowing lime eyeball sphere
  var scleraGeo = new THREE.SphereGeometry(R, 72, 72);
  var scleraMat = new THREE.MeshPhysicalMaterial({
    map: makeScleraTexture(),
    color: 0xaef032,
    emissive: 0x3b6e08,
    emissiveIntensity: 0.55,
    roughness: 0.22,
    metalness: 0.06,
    clearcoat: 1.0,
    clearcoatRoughness: 0.08,
  });
  var scleraMesh = new THREE.Mesh(scleraGeo, scleraMat);
  eyeGroup.add(scleraMesh);

  // 2. Crisp luminous white ring framing the iris (brand signature)
  var ringGeo = new THREE.TorusGeometry(0.62, 0.082, 32, 96);
  var ringMat = new THREE.MeshPhysicalMaterial({
    color: 0xffffff,
    emissive: 0xeaffc4,
    emissiveIntensity: 0.32,
    roughness: 0.14,
    clearcoat: 1.0,
    clearcoatRoughness: 0.05,
  });
  var ringMesh = new THREE.Mesh(ringGeo, ringMat);
  ringMesh.position.z = R * 0.875;
  eyeGroup.add(ringMesh);

  // 3. Textured emerald-lime iris disc
  var irisGeo = new THREE.CircleGeometry(0.56, 72);
  var irisMat = new THREE.MeshPhysicalMaterial({
    map: makeIrisTexture(),
    emissive: 0x2d5c07,
    emissiveIntensity: 0.45,
    roughness: 0.28,
    metalness: 0.1,
    clearcoat: 0.8,
    clearcoatRoughness: 0.1,
  });
  var irisMesh = new THREE.Mesh(irisGeo, irisMat);
  irisMesh.position.z = R * 0.895;
  eyeGroup.add(irisMesh);

  // 4. Deep obsidian pupil
  var pupilGeo = new THREE.SphereGeometry(0.27, 48, 32);
  var pupilMat = new THREE.MeshPhysicalMaterial({
    color: 0x050a0c,
    roughness: 0.06,
    metalness: 0.15,
    clearcoat: 1.0,
    clearcoatRoughness: 0.03,
  });
  var pupilMesh = new THREE.Mesh(pupilGeo, pupilMat);
  pupilMesh.scale.set(1, 1, 0.35);
  pupilMesh.position.z = R * 0.905;
  eyeGroup.add(pupilMesh);

  // 5. Crisp specular catchlight sphere on the cornea
  var glintGeo = new THREE.SphereGeometry(0.075, 24, 24);
  var glintMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  var glintMesh = new THREE.Mesh(glintGeo, glintMat);
  glintMesh.position.set(-0.12, 0.13, R * 0.975);
  eyeGroup.add(glintMesh);

  // 6. Glossy transparent cornea dome over the front of the eye
  var corneaGeo = new THREE.SphereGeometry(0.68, 48, 32, 0, Math.PI * 2, 0, Math.PI * 0.45);
  var corneaMat = new THREE.MeshPhysicalMaterial({
    color: 0xffffff,
    transparent: true,
    opacity: 0.18,
    roughness: 0.03,
    metalness: 0.0,
    clearcoat: 1.0,
    clearcoatRoughness: 0.02,
    depthWrite: false,
  });
  var corneaMesh = new THREE.Mesh(corneaGeo, corneaMat);
  corneaMesh.rotation.x = Math.PI / 2;
  corneaMesh.position.z = R * 0.72;
  eyeGroup.add(corneaMesh);

  // Interaction state: cursor tracking + intuitive drag-to-orbit
  var targetRotX = 0;
  var targetRotY = 0;
  var dragRotX = 0;
  var dragRotY = 0;
  var isDragging = false;
  var lastX = 0;
  var lastY = 0;
  var dragReleaseTime = 0;

  var stage = host.closest(".eye-stage") || host;

  function onPointerMove(e) {
    if (isDragging) {
      var dx = e.clientX - lastX;
      var dy = e.clientY - lastY;
      lastX = e.clientX;
      lastY = e.clientY;
      dragRotY += dx * 0.011;
      dragRotX += dy * 0.011;
      dragRotX = Math.max(-1.4, Math.min(1.4, dragRotX));
      return;
    }
    var rect = stage.getBoundingClientRect();
    var nx = ((e.clientX - rect.left) / Math.max(rect.width, 1)) * 2 - 1;
    var ny = ((e.clientY - rect.top) / Math.max(rect.height, 1)) * 2 - 1;
    nx = Math.max(-1, Math.min(1, nx));
    ny = Math.max(-1, Math.min(1, ny));
    targetRotY = nx * 0.52;
    targetRotX = ny * 0.42;
  }

  canvas.addEventListener("pointerdown", function (e) {
    isDragging = true;
    lastX = e.clientX;
    lastY = e.clientY;
    dragRotY = eyeGroup.rotation.y;
    dragRotX = eyeGroup.rotation.x;
    canvas.setPointerCapture && canvas.setPointerCapture(e.pointerId);
    canvas.classList.add("is-dragging");
  });

  window.addEventListener("pointermove", onPointerMove, { passive: true });

  function endDrag() {
    if (!isDragging) return;
    isDragging = false;
    dragReleaseTime = performance.now();
    canvas.classList.remove("is-dragging");
  }
  window.addEventListener("pointerup", endDrag);
  window.addEventListener("pointercancel", endDrag);

  function resize() {
    var w = host.clientWidth || 380;
    var h = host.clientHeight || 380;
    var size = Math.max(240, Math.min(w, h, 500));
    renderer.setSize(size, size, false);
    camera.aspect = 1;
    camera.updateProjectionMatrix();
  }
  resize();
  window.addEventListener("resize", resize);

  var clock = new THREE.Clock();
  function animate() {
    requestAnimationFrame(animate);
    var t = clock.getElapsedTime();

    if (isDragging) {
      eyeGroup.rotation.y += (dragRotY - eyeGroup.rotation.y) * 0.22;
      eyeGroup.rotation.x += (dragRotX - eyeGroup.rotation.x) * 0.22;
    } else {
      // After dragging, smoothly spring back to cursor tracking
      var sinceRelease = performance.now() - dragReleaseTime;
      var ease = sinceRelease < 1200 ? 0.06 : 0.09;
      var idleY = reducedMotion ? 0 : Math.sin(t * 0.85) * 0.045;
      var idleX = reducedMotion ? 0 : Math.cos(t * 0.65) * 0.03;
      eyeGroup.rotation.y += (targetRotY + idleY - eyeGroup.rotation.y) * ease;
      eyeGroup.rotation.x += (targetRotX + idleX - eyeGroup.rotation.x) * ease;
    }

    if (!reducedMotion) {
      eyeGroup.position.y = Math.sin(t * 1.4) * 0.055;
      rimLight.intensity = 5.2 + Math.sin(t * 2.0) * 0.7;
    }

    renderer.render(scene, camera);
  }
  animate();
})();
