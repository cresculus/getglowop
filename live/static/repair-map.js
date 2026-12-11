/* Interactive Local Hardware Repair Map (OpenStreetMap + Leaflet) */
(function () {
  var leafletPromise = null;

  function loadLeaflet() {
    if (window.L) return Promise.resolve(window.L);
    if (leafletPromise) return leafletPromise;
    leafletPromise = new Promise(function (resolve, reject) {
      if (!document.querySelector('link[href*="leaflet.css"]')) {
        var link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
        document.head.appendChild(link);
      }
      var script = document.createElement("script");
      script.src = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";
      script.onload = function () { resolve(window.L); };
      script.onerror = function () { reject(new Error("Could not load map library.")); };
      document.head.appendChild(script);
    });
    return leafletPromise;
  }

  function esc(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function mount(hostSelector) {
    var host = typeof hostSelector === "string" ? document.querySelector(hostSelector) : hostSelector;
    if (!host) return;
    if (host._rmMounted) {
      if (host._rmMap) setTimeout(function () { host._rmMap.invalidateSize(); }, 80);
      return;
    }
    host._rmMounted = true;

    var radius = 25;
    var map = null;
    var markersLayer = null;
    var markerById = {};
    var lastQuery = "";

    host.innerHTML =
      '<div class="rm-wrap">' +
        '<div class="rm-toolbar">' +
          '<form class="rm-search-form">' +
            '<input type="text" class="rm-input" placeholder="Enter ZIP code, city, or address (e.g. Austin, TX or 10001)" aria-label="Search location for hardware repair shops" />' +
            '<button type="submit" class="rm-btn rm-btn-primary">Find repair shops</button>' +
          '</form>' +
          '<div class="rm-radii" role="group" aria-label="Search radius">' +
            '<button type="button" class="rm-radius-btn" data-r="10">10 mi</button>' +
            '<button type="button" class="rm-radius-btn is-active" data-r="25">25 mi</button>' +
            '<button type="button" class="rm-radius-btn" data-r="50">50 mi</button>' +
          '</div>' +
          '<button type="button" class="rm-btn rm-btn-ghost rm-geo-btn">Use my location</button>' +
        '</div>' +
        '<p class="rm-status">Search any city or ZIP code to locate local computer &amp; hardware repair shops for GLOW Op Report handoffs.</p>' +
        '<div class="rm-grid">' +
          '<div class="rm-map-card"><div class="rm-map-el"></div></div>' +
          '<div class="rm-list-card">' +
            '<div class="rm-list-head"><span>Nearby hardware repair shops</span><span class="rm-count">0 found</span></div>' +
            '<div class="rm-list-body"><div class="rm-empty">Enter a ZIP code or city above, or click <strong>Use my location</strong>, to find local repair companies.</div></div>' +
          '</div>' +
        '</div>' +
      '</div>';

    var form = host.querySelector(".rm-search-form");
    var input = host.querySelector(".rm-input");
    var statusEl = host.querySelector(".rm-status");
    var mapEl = host.querySelector(".rm-map-el");
    var listEl = host.querySelector(".rm-list-body");
    var countEl = host.querySelector(".rm-count");
    var geoBtn = host.querySelector(".rm-geo-btn");

    function setStatus(msg, isErr) {
      statusEl.textContent = msg;
      statusEl.classList.toggle("is-error", !!isErr);
    }

    function ensureMap(lat, lng, zoom) {
      return loadLeaflet().then(function (L) {
        if (!map) {
          map = L.map(mapEl, { scrollWheelZoom: true }).setView([lat, lng], zoom || 11);
          L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
            maxZoom: 19,
            attribution: "&copy; OpenStreetMap contributors",
          }).addTo(map);
          markersLayer = L.layerGroup().addTo(map);
          host._rmMap = map;
        } else {
          map.setView([lat, lng], zoom || 11);
        }
        setTimeout(function () { map.invalidateSize(); }, 60);
        return L;
      });
    }

    // Initialize default US view right away
    ensureMap(39.8283, -98.5795, 4).catch(function (err) {
      setStatus(err.message, true);
    });

    function selectShop(id) {
      host.querySelectorAll(".rm-shop.is-selected").forEach(function (el) { el.classList.remove("is-selected"); });
      var card = host.querySelector('.rm-shop[data-id="' + CSS.escape(id) + '"]');
      if (card) {
        card.classList.add("is-selected");
        card.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
      var marker = markerById[id];
      if (marker && map) {
        map.flyTo(marker.getLatLng(), Math.max(map.getZoom(), 13), { duration: 0.45 });
        marker.openPopup();
      }
    }

    function renderResults(data) {
      var shops = data.shops || [];
      countEl.textContent = shops.length + " found";
      setStatus(
        shops.length
          ? "Showing " + shops.length + " local hardware repair shops within " + data.radius_miles + " mi of " + data.center.label + "."
          : "No computer repair shops found within " + data.radius_miles + " mi. Try expanding the radius to 50 mi.",
        false
      );

      ensureMap(data.center.lat, data.center.lng, data.radius_miles <= 10 ? 12 : data.radius_miles <= 25 ? 11 : 10).then(function (L) {
        markersLayer.clearLayers();
        markerById = {};
        var bounds = [];

        // Center pin
        L.circleMarker([data.center.lat, data.center.lng], {
          radius: 7,
          color: "#0d130b",
          fillColor: "#bff747",
          fillOpacity: 1,
          weight: 2,
        }).bindPopup("<strong>Search center</strong><br/>" + esc(data.center.label)).addTo(markersLayer);
        bounds.push([data.center.lat, data.center.lng]);

        shops.forEach(function (s) {
          var m = L.marker([s.lat, s.lng]).addTo(markersLayer);
          m.bindPopup(
            "<strong>" + esc(s.name) + "</strong>" +
            (s.address ? "<br/>" + esc(s.address) : "") +
            (s.phone ? "<br/>" + esc(s.phone) : "") +
            '<br/><a href="' + esc(s.maps_url) + '" target="_blank" rel="noopener">Directions &rarr;</a>'
          );
          m.on("click", function () { selectShop(s.id); });
          markerById[s.id] = m;
          bounds.push([s.lat, s.lng]);
        });

        if (bounds.length > 1) {
          map.fitBounds(bounds, { padding: [36, 36], maxZoom: 13 });
        }
      });

      if (!shops.length) {
        listEl.innerHTML = '<div class="rm-empty">No repair shops mapped here yet. Try a nearby city or switch to <strong>50 mi</strong>.</div>';
        return;
      }

      listEl.innerHTML = shops.map(function (s) {
        var links = '<a class="rm-shop-link" href="' + esc(s.maps_url) + '" target="_blank" rel="noopener">Directions &#8599;</a>';
        if (s.phone) links += '<a class="rm-shop-link" href="tel:' + esc(s.phone) + '">' + esc(s.phone) + '</a>';
        if (s.website) links += '<a class="rm-shop-link" href="' + esc(s.website) + '" target="_blank" rel="noopener">Website &#8599;</a>';
        return (
          '<article class="rm-shop" data-id="' + esc(s.id) + '">' +
            '<div class="rm-shop-top">' +
              '<h3 class="rm-shop-name">' + esc(s.name) + '</h3>' +
              '<span class="rm-shop-dist">' + esc(s.distance_miles) + ' mi</span>' +
            '</div>' +
            '<p class="rm-shop-cat">' + esc(s.category) + '</p>' +
            (s.address ? '<p class="rm-shop-meta">' + esc(s.address) + '</p>' : '') +
            (s.hours ? '<p class="rm-shop-meta">' + esc(s.hours) + '</p>' : '') +
            '<div class="rm-shop-actions">' + links + '</div>' +
          '</article>'
        );
      }).join("");

      listEl.querySelectorAll(".rm-shop").forEach(function (card) {
        card.addEventListener("click", function (ev) {
          if (ev.target.closest("a")) return;
          selectShop(card.getAttribute("data-id"));
        });
      });
    }

    function runSearch(params) {
      setStatus("Searching local hardware repair companies…", false);
      var qs = new URLSearchParams(params);
      qs.set("radius_miles", String(radius));
      fetch("/api/repair-shops?" + qs.toString())
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, body: j }; }); })
        .then(function (res) {
          if (!res.ok) throw new Error((res.body && res.body.error) || "Lookup failed.");
          renderResults(res.body);
        })
        .catch(function (err) {
          setStatus(err.message || "Could not load repair shops.", true);
        });
    }

    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var q = (input.value || "").trim();
      if (!q) { setStatus("Enter a ZIP code, city, or address first.", true); return; }
      lastQuery = q;
      runSearch({ q: q });
    });

    host.querySelectorAll(".rm-radius-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        host.querySelectorAll(".rm-radius-btn").forEach(function (b) { b.classList.remove("is-active"); });
        btn.classList.add("is-active");
        radius = parseInt(btn.getAttribute("data-r"), 10) || 25;
        if (lastQuery) runSearch({ q: lastQuery });
      });
    });

    geoBtn.addEventListener("click", function () {
      if (!navigator.geolocation) {
        setStatus("Geolocation is not available in this browser. Enter a ZIP code or city instead.", true);
        return;
      }
      setStatus("Detecting your location…", false);
      navigator.geolocation.getCurrentPosition(
        function (pos) {
          lastQuery = "";
          runSearch({ lat: String(pos.coords.latitude), lng: String(pos.coords.longitude) });
        },
        function () {
          setStatus("Location permission denied. Enter a ZIP code or city instead.", true);
        },
        { timeout: 10000 }
      );
    });
  }

  window.GlowRepairMap = { mount: mount };
})();
