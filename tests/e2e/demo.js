// Isolate all stateful traffic. Only static UI resources reach the demo.
async function demo(page, origin) {
  const downloads = ["Northern Lights · 4K.mp4", "Field recordings.flac", "Atlas of the Moon.pdf"].map((name, i) => ({
    id: i + 1, name, size: [4294967296, 536870912, 134217728][i],
    progress: [68, 34, 0][i], downloaded: [2920577761, 182536110, 0][i],
    speed: [18874368, 4194304, 0][i], status: i === 2 ? "pending" : "downloading",
    destination: "/media/Library"
  }));
  const data = {
    "/api/settings/runtime-status": {queue_running:true,aria2_ok:true},
    "/api/auth/status": {admin_exists: true},
    "/api/settings/": {default_destination: "/media/Library", media_provider:"plex", max_concurrent:2},
    "/api/downloads/": downloads,
    "/api/torrents/": [],
    "/api/downloads/packages": [],
    "/api/downloads/conflicts": [],
    "/api/downloads/history/view": {groups:[],summary:{}},
    "/api/settings/storage": ["Library","Archive"].map((name,i)=>({
      path:"/media/"+name,name,available:true,total:2**40,free:(i?0.34:0.72)*2**40,percent:i?66:28
    })),
    "/api/settings/media": {provider:"plex",enabled:true,connected:true,server_name:"Studio",favorite_keys:["1"],
      libraries:["Documentaries","Music","Short films"].map((title,i)=>({key:String(i+1),title,type:i===1?"artist":"movie"}))},
    "/api/files/preferences": {favorites:[],recents:[]},
    "/api/files/browse": {path:"/media/Library",selectable:true,breadcrumbs:[{name:"Library",path:"/media/Library"}],
      directories:["Documentaries","Field recordings","Photography","Short films"].map(name=>({name,path:"/media/Library/"+name}))}
  };
  await page.routeWebSocket("**/*", () => {});
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin || route.request().method() !== "GET") return route.abort();
    if (url.pathname.startsWith("/api/")) return route.fulfill({json:data[url.pathname] ?? {}});
    return url.pathname === "/" || url.pathname.startsWith("/static/") || url.pathname === "/manifest.json"
      ? route.continue() : route.abort();
  });
  await page.addInitScript(()=>localStorage.setItem("dm_theme_mode","dark"));
  await page.goto(origin+"/");
  await page.locator("#dl-tbody tr").first().waitFor({timeout:15000});
  await page.evaluate(()=>document.fonts.ready);
}
module.exports = {demo};
