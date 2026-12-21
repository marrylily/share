const url = $request.url || "";
const method = ($request.method || "GET").toUpperCase();
const rawBody = $response.body;

const BLOCK_LINK_RE = /(pdd_live_tab_list|live_tab|chat_list|new_chat_list)/i;
const BLOCK_TITLE_RE = /^(多多视频|视频|直播|聊天)$/;
const AD_ARRAY_KEYS = new Set(["popup_list", "float_list", "banner_list"]);

function isProtectedTab(item) {
  const link = String(item.link || item.url || item.page_url || "");
  const title = String(item.title || item.name || item.tab_name || "").trim();
  return (
    link.includes("index.html") ||
    link.includes("personal.html") ||
    title === "首页" ||
    title === "个人中心"
  );
}

function isBlockedTab(item) {
  if (!item || typeof item !== "object") return false;
  if (isProtectedTab(item)) return false;

  const link = String(item.link || item.url || item.page_url || "");
  const title = String(item.title || item.name || item.tab_name || "").trim();

  return (
    BLOCK_LINK_RE.test(link) ||
    BLOCK_TITLE_RE.test(title) ||
    title.includes("多多视频")
  );
}

function filterTabArray(arr, path, isBottomBar) {
  const before = arr.map(t => ({
    title: t?.title || t?.name || t?.tab_name || "",
    link: t?.link || t?.url || t?.page_url || ""
  }));
  const filtered = arr.filter(item => !isBlockedTab(item));

  if (filtered.length !== arr.length) {
    console.log(`[PDD-Clean] 命中 ${path} (${arr.length} -> ${filtered.length})`);
    console.log(`[PDD-Clean] 过滤前: ${JSON.stringify(before)}`);
    console.log(
      `[PDD-Clean] 过滤后: ${JSON.stringify(
        filtered.map(t => t?.title || t?.name || t?.tab_name || "")
      )}`
    );
  }

  // 底栏至少保留 2 个 Tab，避免数量过少触发客户端兜底回退
  if (isBottomBar && filtered.length < 2) {
    console.log(`[PDD-Clean] ${path} 剩余数量不足 2 个，放弃修改以防回退`);
    return arr;
  }
  return filtered;
}

function cleanHubObject(node, path = "root") {
  if (!node || typeof node !== "object" || Array.isArray(node)) return;

  for (const key of Object.keys(node)) {
    const val = node[key];
    const currentPath = `${path}.${key}`;

    if (AD_ARRAY_KEYS.has(key) && Array.isArray(val)) {
      node[key] = [];
      continue;
    }

    if (Array.isArray(val)) {
      const isBottomBar = /bottom_tab/i.test(key);
      const isTabArray =
        isBottomBar ||
        /tab/i.test(key) ||
        val.some(
          it =>
            it &&
            typeof it === "object" &&
            (it.link || it.page_url) &&
            (it.title || it.tab_name)
        );

      if (isTabArray) {
        node[key] = filterTabArray(val, currentPath, isBottomBar);
      } else {
        for (let i = 0; i < val.length; i++) {
          cleanHubObject(val[i], `${currentPath}[${i}]`);
        }
      }
    } else if (val && typeof val === "object") {
      cleanHubObject(val, currentPath);
    }
  }
}

function modifyJson(handler) {
  if (!rawBody) return $done({});
  try {
    const obj = JSON.parse(rawBody);
    handler(obj);
    $done({ body: JSON.stringify(obj) });
  } catch (e) {
    console.log(`[PDD-Clean] JSON 解析失败 (${url}): ${e}`);
    $done({});
  }
}

console.log(`[PDD-Clean] 触发: ${method} ${url}`);

if (method === "POST" && url.includes("/api/search_lego_m1_cards/lego_view")) {
  modifyJson(obj => {
    if (obj?.result) {
      if (Array.isArray(obj.result.cards)) obj.result.cards = [];
      if (Array.isArray(obj.result.list)) obj.result.list = [];
    }
  });
} else if (
  url.includes("/api/alexa/homepage/hub") ||
  url.includes("/api/alexa/homepage/config/hub") ||
  url.includes("/api/george/tab/query_tab_list") ||
  url.includes("/api/alexa/cells/hub/")
) {
  modifyJson(obj => cleanHubObject(obj));
} else if (url.includes("/mhu_lucky_prefetch.json")) {
  $done({ body: "[]" });
} else if (url.includes("/vlayer_tab_popup.html")) {
  $done({ body: "<!doctype html><html><body></body></html>" });
} else {
  $done({});
}