const url = $request.url || "";
const method = ($request.method || "GET").toUpperCase();

function empty(data) {
  return { success: true, result: data };
}

function done(data) {
  $done({
    status: 200,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data)
  });
}

function removeVideoTab(value) {
  if (Array.isArray(value)) {
    return value
      .map(removeVideoTab)
      .filter(item => !item || typeof item !== "object" || !/多多视频|视频/.test(JSON.stringify(item).slice(0, 300)));
  }
  if (value && typeof value === "object") {
    for (const key of Object.keys(value)) value[key] = removeVideoTab(value[key]);
  }
  return value;
}

if (method === "POST" && url.includes("/api/search_lego_m1_cards/lego_view")) {
  done(empty({ cards: [], list: [] }));
} else if (url.includes("/api/alexa/homepage/hub") || url.includes("/api/alexa/cells/hub/") || url.includes("/api/alexa/homepage/config/hub")) {
  let obj = {};
  try { obj = JSON.parse($response.body || "{}"); } catch (e) { obj = {}; }
  done(removeVideoTab(obj));
} else if (url.includes("/api/growth/nagato/app/index/gather")) {
  done(empty({ popup_list: [], banner_list: [], float_list: [] }));
} else if (url.includes("/vlayer_tab_popup.html") || url.includes("/mhu_lucky_prefetch.json")) {
  done(empty({}));
} else {
  $done({});
}
