export default {
  async scheduled(event, env) {
    if (!env.EDGE_SECRET || !/^https:\/\/[a-z0-9-]+\.onrender\.com$/.test(env.ORIGIN || "")) return;
    const response = await fetch(env.ORIGIN + "/internal/reminders", {
      method: "POST", redirect: "manual",
      headers: {"X-Assetops-Key": env.EDGE_SECRET, "X-Assetops-Job": "reminders"}
    });
    if (response.status !== 204) throw new Error("Reminder job failed");
  },
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.protocol !== "https:") {
      url.protocol = "https:";
      return Response.redirect(url.href, 308);
    }
    if (!env.EDGE_SECRET || !/^https:\/\/[a-z0-9-]+\.onrender\.com$/.test(env.ORIGIN || "")) {
      return new Response("Service initializing", {status: 503});
    }
    const headers = new Headers();
    for (const name of ["accept", "accept-language", "content-type", "cookie", "origin",
      "referer", "user-agent", "x-csrftoken", "x-csrf-token", "x-requested-with"]) {
      if (request.headers.has(name)) headers.set(name, request.headers.get(name));
    }
    headers.set("X-Assetops-Key", env.EDGE_SECRET);
    headers.set("X-Assetops-IP", request.headers.get("CF-Connecting-IP") || "");
    const upstream = new URL(env.ORIGIN);
    upstream.pathname = url.pathname;
    upstream.search = url.search;
    const response = await fetch(upstream, {
      method: request.method, body: request.body, headers, redirect: "manual", cache: "no-store"
    });
    const out = new Response(response.body, response);
    out.headers.set("Cache-Control", "private, no-store");
    out.headers.set("Strict-Transport-Security", "max-age=31536000");
    return out;
  }
};
