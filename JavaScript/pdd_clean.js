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

function removeTabs(value) {
  const text = JSON.stringify(value || {}).slice(0, 500);
  if (/多多视频|视频|聊天|消息/.test(text)) return null;
  if (Array.isArray(value)) {
    return value.map(removeTabs).filter(item => item != null);
  }
  if (value && typeof value === "object") {
    for (const key of Object.keys(value)) value[key] = removeTabs(value[key]);
  }
  return value;
}

if (method === "POST" && url.includes("/api/search_lego_m1_cards/lego_view")) {
  done(empty({ cards: [], list: [] }));
} else if (url.includes("/api/george/tab/query_tab_list") || url.includes("/api/alexa/homepage/config/hub")) {
  let obj = {};
  try { obj = JSON.parse($response.body || "{}"); } catch (e) { obj = {}; }
  done(removeTabs(obj));
} else if (url.includes("/api/alexa/homepage/hub") || url.includes("/api/alexa/cells/hub/")) {
  done(empty({ popup_list: [], banner_list: [], float_list: [] }));
} else if (url.includes("/vlayer_tab_popup.html") || url.includes("/mhu_lucky_prefetch.json")) {
  done(empty({}));
} else {
  $done({});
}
