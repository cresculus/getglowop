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
  renderer.toneMappingExposure = 1.08;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  var canvas = renderer.domElement;
  canvas.className = "eye-3d-canvas";
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "Interactive 3D glowing GLOW Ops eyeball — move pointer or drag to rotate");
  host.appendChild(canvas);
  if (fallbackImg) fallbackImg.style.display = "none";

  var scene = new THREE.Scene();
  var camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
  camera.position.set(0, 0, 5.1);

  // Studio lighting for luxurious 3D depth + specular catchlights
  scene.add(new THREE.AmbientLight(0xdfffa8, 0.42));

  var keyLight = new THREE.DirectionalLight(0xffffff, 2.3);
  keyLight.position.set(3.2, 4.0, 5.2);
  scene.add(keyLight);

  var rimLight = new THREE.PointLight(0xbff747, 5.8, 15, 1.5);
  rimLight.position.set(-3.4, -2.4, 2.2);
  scene.add(rimLight);

  var topRim = new THREE.PointLight(0xd9ff7a, 3.0, 12, 1.6);
  topRim.position.set(0.4, 3.8, -2.2);
  scene.add(topRim);

  // Build seamless spherical eyeball textures (color + emissive)
  // Using a SphereGeometry rotated so the North Pole (+Y) faces the camera (+Z),
  // v = 0 is the exact center of the pupil, and theta = v * PI is angular distance from the pupil center!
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

    // In Three.js SphereGeometry, row y=0 is North Pole (pupil center) and y=H is South Pole (back of eyeball).
    // Angular bands (fraction of H from 0..1, where 0.5 is the equator):
    // 0.000 - 0.105 : Jet-black pupil
    // 0.105 - 0.118 : Dark pupil edge
    // 0.118 - 0.255 : Deep emerald-to-lime glowing iris with radial fibers
    // 0.255 - 0.272 : Dark limbal ring
    // 0.272 - 0.345 : Crisp luminous white ring (brand signature)
    // 0.345 - 0.358 : Subtle shadow edge
    // 0.358 - 1.000 : Glowing lime outer sclera

    // 1. Base vertical gradient for color map
    var cGrad = cCtx.createLinearGradient(0, 0, 0, H);
    cGrad.addColorStop(0.000, "#04080b");
    cGrad.addColorStop(0.066, "#050b0f");
    cGrad.addColorStop(0.075, "#163307");
    cGrad.addColorStop(0.105, "#4c9412");
    cGrad.addColorStop(0.145, "#94df26");
    cGrad.addColorStop(0.165, "#2f5f09");
    cGrad.addColorStop(0.174, "#162d05");
    cGrad.addColorStop(0.179, "#f7faf4");
    cGrad.addColorStop(0.220, "#ffffff");
    cGrad.addColorStop(0.228, "#7ab812");
    cGrad.addColorStop(0.300, "#a8e82c");
    cGrad.addColorStop(0.660, "#8fd11d");
    cGrad.addColorStop(1.000, "#5c8c0c");
    cCtx.fillStyle = cGrad;
    cCtx.fillRect(0, 0, W, H);

    // 2. Radial iris striations (vertical streaks in equirectangular space become radial fibers around the pole!)
    var irisTop = H * 0.072;
    var irisBot = H * 0.170;
    for (var i = 0; i < 320; i++) {
      var x = (i / 320) * W;
      var w = (i % 3 === 0) ? 3.5 : 1.6;
      cCtx.fillStyle = (i % 2 === 0) ? "rgba(215, 255, 115, 0.26)" : "rgba(12, 34, 5, 0.32)";
      cCtx.fillRect(x, irisTop, w, irisBot - irisTop);
    }

    // Subtle dark iris collarette ring
    var colGrad = cCtx.createLinearGradient(0, H * 0.095, 0, H * 0.125);
    colGrad.addColorStop(0, "rgba(12, 34, 5, 0)");
    colGrad.addColorStop(0.5, "rgba(18, 48, 8, 0.35)");
    colGrad.addColorStop(1, "rgba(12, 34, 5, 0)");
    cCtx.fillStyle = colGrad;
    cCtx.fillRect(0, H * 0.095, W, H * 0.03);

    // 3. Emissive map (pupil is completely dark/0, iris & lime sclera glow softly, white ring glows subtly)
    var eGrad = eCtx.createLinearGradient(0, 0, 0, H);
    eGrad.addColorStop(0.000, "#000000");
    eGrad.addColorStop(0.070, "#000000");
    eGrad.addColorStop(0.095, "#244a06");
    eGrad.addColorStop(0.145, "#599c12");
    eGrad.addColorStop(0.172, "#112403");
    eGrad.addColorStop(0.180, "#3a4532");
    eGrad.addColorStop(0.222, "#3a4532");
    eGrad.addColorStop(0.232, "#2f5908");
    eGrad.addColorStop(0.680, "#254706");
    eGrad.addColorStop(1.000, "#142903");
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

  // Eyeball group (slightly oblique organic silhouette, rotates as a unit)
  var eyeGroup = new THREE.Group();
  eyeGroup.scale.set(1.06, 0.94, 1.0);
  eyeGroup.rotation.z = -0.055;
  scene.add(eyeGroup);

  var R = 1.44;

  // 1. Seamless 3D eyeball sphere (rotated +90° on X so North Pole faces +Z toward viewer)
  var sphereGeo = new THREE.SphereGeometry(R, 96, 96);
  var sphereMat = new THREE.MeshPhysicalMaterial({
    map: textures.colorTex,
    emissive: 0xffffff,
    emissiveMap: textures.emTex,
    emissiveIntensity: 0.72,
    roughness: 0.16,
    metalness: 0.05,
    clearcoat: 1.0,
    clearcoatRoughness: 0.06,
  });
  var eyeballMesh = new THREE.Mesh(sphereGeo, sphereMat);
  eyeballMesh.rotation.x = Math.PI / 2;
  eyeGroup.add(eyeballMesh);

  // 2. Crisp specular catchlight hovering just above the pupil/cornea
  var glintGeo = new THREE.SphereGeometry(0.062, 24, 24);
  var glintMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  var glintMesh = new THREE.Mesh(glintGeo, glintMat);
  glintMesh.scale.set(1, 1, 0.3);
  glintMesh.position.set(-0.1, 0.11, R + 0.015);
  eyeGroup.add(glintMesh);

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
      var sinceRelease = performance.now() - dragReleaseTime;
      var ease = sinceRelease < 1200 ? 0.06 : 0.09;
      var idleY = reducedMotion ? 0 : Math.sin(t * 0.85) * 0.045;
      var idleX = reducedMotion ? 0 : Math.cos(t * 0.65) * 0.03;
      eyeGroup.rotation.y += (targetRotY + idleY - eyeGroup.rotation.y) * ease;
      eyeGroup.rotation.x += (targetRotX + idleX - eyeGroup.rotation.x) * ease;
    }

    if (!reducedMotion) {
      eyeGroup.position.y = Math.sin(t * 1.4) * 0.055;
      rimLight.intensity = 5.4 + Math.sin(t * 2.0) * 0.7;
    }

    renderer.render(scene, camera);
  }
  animate();
})();
