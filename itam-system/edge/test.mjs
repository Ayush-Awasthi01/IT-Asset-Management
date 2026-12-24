import assert from "node:assert/strict";
import worker from "./worker.mjs";
const env = {EDGE_SECRET:"test",ORIGIN:"https://test.onrender.com"};
const req = new Request("https://example.org//example.net/login?q=1", {
  headers: {"X-Assetops-Job":"reminders","X-Assetops-Key":"bad","CF-Connecting-IP":"192.0.2.1"}
});
assert.equal((await worker.fetch(req, {})).status, 503);
global.fetch = async (url, options) => {
  assert.equal(url.hostname,"test.onrender.com");
  assert.equal(options.headers.get("X-Assetops-Key"),"test");
  assert.equal(options.headers.has("X-Assetops-Job"),false);
  assert.equal(options.headers.get("X-Assetops-IP"),"192.0.2.1");
  assert.equal(options.redirect,"manual");
  return new Response("ok");
};
assert.equal((await worker.fetch(req, env)).status,200);
global.fetch = async (url, options) => {
  assert.equal(url, env.ORIGIN+"/internal/reminders");
  assert.equal(options.headers["X-Assetops-Job"],"reminders");
  return new Response(null,{status:204});
};
await worker.scheduled({},env);
