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
    return;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  var canvas = renderer.domElement;
  canvas.className = "eye-3d-canvas";
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "Interactive 3D glowing GLOW Ops eyeball — move pointer or drag to rotate");
  host.appendChild(canvas);
  if (fallbackImg) fallbackImg.style.display = "none";

  var scene = new THREE.Scene();
  // Pull camera back so the eyeball has generous breathing room and never clips at the canvas edges
  var camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
  camera.position.set(0, 0, 6.2);

  // Soft luxury studio lighting (clean catchlights, smooth falloff, zero harsh hotspots)
  scene.add(new THREE.AmbientLight(0xdfffa8, 0.38));

  var keyLight = new THREE.DirectionalLight(0xffffff, 2.0);
  keyLight.position.set(3.2, 4.2, 5.6);
  scene.add(keyLight);

  var softFill = new THREE.DirectionalLight(0xc8ff6b, 0.75);
  softFill.position.set(-4.0, -1.5, 3.2);
  scene.add(softFill);

  var rimLight = new THREE.PointLight(0xbff747, 4.8, 16, 1.5);
  rimLight.position.set(-3.2, -2.6, 2.4);
  scene.add(rimLight);

  var topRim = new THREE.PointLight(0xe2ff99, 2.6, 14, 1.6);
  topRim.position.set(0.5, 4.0, -2.0);
  scene.add(topRim);

  // Build silky, refined spherical eyeball textures (color + emissive)
  function buildEyeTextures() {
    var W = 1024;
    var H = 1024;

    var colorCanvas = document.createElement("canvas");
    colorCanvas.width = W;
    colorCanvas.height = H;
    var cCtx = colorCanvas.getContext("2d");

    var emCanvas = document.createElement("canvas");
    emCanvas.width = W;
    emCanvas.height = H;
    var eCtx = emCanvas.getContext("2d");

    // Smooth, balanced luxury proportions:
    // 0.000 - 0.062 : Deep obsidian pupil
    // 0.062 - 0.155 : Silky emerald-to-lime iris
    // 0.155 - 0.166 : Soft dark limbal edge
    // 0.166 - 0.208 : Clean luminous white ring
    // 0.208 - 1.000 : Rich glowing lime outer sphere
    var cGrad = cCtx.createLinearGradient(0, 0, 0, H);
    cGrad.addColorStop(0.000, "#030608");
    cGrad.addColorStop(0.060, "#050a0d");
    cGrad.addColorStop(0.068, "#183b08");
    cGrad.addColorStop(0.098, "#4d9c14");
    cGrad.addColorStop(0.132, "#8ee024");
    cGrad.addColorStop(0.154, "#2d6009");
    cGrad.addColorStop(0.164, "#142904");
    cGrad.addColorStop(0.169, "#f8fbf6");
    cGrad.addColorStop(0.206, "#ffffff");
    cGrad.addColorStop(0.214, "#85c717");
    cGrad.addColorStop(0.290, "#acec2f");
    cGrad.addColorStop(0.650, "#8fd11d");
    cGrad.addColorStop(1.000, "#55820a");
    cCtx.fillStyle = cGrad;
    cCtx.fillRect(0, 0, W, H);

    // Subtle, silky iris texture (soft low-contrast fibers instead of harsh lines)
    var irisTop = H * 0.066;
    var irisBot = H * 0.160;
    for (var i = 0; i < 180; i++) {
      var x = (i / 180) * W;
      var w = (i % 3 === 0) ? 4.5 : 2.2;
      cCtx.fillStyle = (i % 2 === 0) ? "rgba(225, 255, 145, 0.09)" : "rgba(12, 34, 5, 0.10)";
      cCtx.fillRect(x, irisTop, w, irisBot - irisTop);
    }

    // Emissive map: pupil stays deep black, iris & lime sclera glow smoothly
    var eGrad = eCtx.createLinearGradient(0, 0, 0, H);
    eGrad.addColorStop(0.000, "#000000");
    eGrad.addColorStop(0.064, "#000000");
    eGrad.addColorStop(0.092, "#244c06");
    eGrad.addColorStop(0.134, "#579e12");
    eGrad.addColorStop(0.162, "#122603");
    eGrad.addColorStop(0.170, "#35402e");
    eGrad.addColorStop(0.208, "#35402e");
    eGrad.addColorStop(0.218, "#2c5407");
    eGrad.addColorStop(0.680, "#234205");
    eGrad.addColorStop(1.000, "#122402");
    eCtx.fillStyle = eGrad;
    eCtx.fillRect(0, 0, W, H);

    var colorTex = new THREE.CanvasTexture(colorCanvas);
    colorTex.colorSpace = THREE.SRGBColorSpace;
    colorTex.anisotropy = renderer.capabilities.getMaxAnisotropy();

    var emTex = new THREE.CanvasTexture(emCanvas);
    emTex.colorSpace = THREE.SRGBColorSpace;

    return { colorTex: colorTex, emTex: emTex };
  }

  var textures = buildEyeTextures();

  // Eyeball group (subtle oblique organic form, rotates smoothly as a unit)
  var eyeGroup = new THREE.Group();
  eyeGroup.scale.set(1.03, 0.96, 1.0);
  eyeGroup.rotation.z = -0.04;
  scene.add(eyeGroup);

  var R = 1.42;

  // Seamless glossy 3D eyeball sphere (North Pole rotated to face +Z toward viewer)
  var sphereGeo = new THREE.SphereGeometry(R, 96, 96);
  var sphereMat = new THREE.MeshPhysicalMaterial({
    map: textures.colorTex,
    emissive: 0xffffff,
    emissiveMap: textures.emTex,
    emissiveIntensity: 0.68,
    roughness: 0.14,
    metalness: 0.04,
    clearcoat: 1.0,
    clearcoatRoughness: 0.05,
  });
  var eyeballMesh = new THREE.Mesh(sphereGeo, sphereMat);
  eyeballMesh.rotation.x = Math.PI / 2;
  eyeGroup.add(eyeballMesh);

  // Interaction state: intuitive cursor tracking + 360° drag-to-orbit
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
      dragRotX = Math.max(-1.45, Math.min(1.45, dragRotX));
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
    var w = host.clientWidth || 420;
    var h = host.clientHeight || 420;
    var size = Math.max(260, Math.min(w, h, 520));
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
      var sinceRelease = performance.now() - dragReleaseTime;
      var ease = sinceRelease < 1200 ? 0.06 : 0.09;
      var idleY = reducedMotion ? 0 : Math.sin(t * 0.85) * 0.04;
      var idleX = reducedMotion ? 0 : Math.cos(t * 0.65) * 0.025;
      eyeGroup.rotation.y += (targetRotY + idleY - eyeGroup.rotation.y) * ease;
      eyeGroup.rotation.x += (targetRotX + idleX - eyeGroup.rotation.x) * ease;
    }

    if (!reducedMotion) {
      eyeGroup.position.y = Math.sin(t * 1.4) * 0.05;
      rimLight.intensity = 4.6 + Math.sin(t * 2.0) * 0.6;
    }

    renderer.render(scene, camera);
  }
  animate();
})();
