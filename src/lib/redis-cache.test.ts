// The Redis client must give up quickly and recover by itself (#127). Uses real
// sockets: a closed port, a server that never answers, and one that comes back.
import { test } from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import { createRedisCache } from "./redis-cache";

const listen = (server: net.Server, port = 0) =>
  new Promise<number>((done) => server.listen(port, "127.0.0.1", () => done((server.address() as net.AddressInfo).port)));

async function rejectsWithin(ms: number, run: () => Promise<unknown>) {
  const t0 = Date.now();
  await assert.rejects(run);
  assert.ok(Date.now() - t0 < ms, `took ${Date.now() - t0} ms`);
}

test("a closed port rejects quickly, every time", async () => {
  const server = net.createServer();
  const port = await listen(server);
  await new Promise((done) => server.close(done));
  const cache = createRedisCache(`redis://127.0.0.1:${port}`);
  try {
    for (let i = 0; i < 3; i++) await rejectsWithin(1500, () => cache.get("k"));
  } finally {
    cache.disconnect();
  }
});

test("a Redis that accepts the connection but never answers rejects quickly", async () => {
  const sockets: net.Socket[] = [];
  const server = net.createServer((s) => void sockets.push(s));
  const cache = createRedisCache(`redis://127.0.0.1:${await listen(server)}`);
  try {
    await rejectsWithin(1500, () => cache.get("k"));
  } finally {
    cache.disconnect();
    sockets.forEach((s) => s.destroy());
    server.close();
  }
});

test("works again without a restart once Redis is back", async () => {
  const probe = net.createServer();
  const port = await listen(probe);
  await new Promise((done) => probe.close(done));
  const cache = createRedisCache(`redis://127.0.0.1:${port}`);
  await assert.rejects(() => cache.get("k"));

  const sockets: net.Socket[] = [];
  // Minimal Redis: empty INFO for the ready check, nil for GET, OK for the rest.
  const server = net.createServer((s) => {
    sockets.push(s);
    s.on("data", (d) => {
      for (const name of d.toString().toLowerCase().match(/\r\n(info|get|client|hello)\r\n/g) ?? []) {
        s.write(name.includes("info") ? "$0\r\n\r\n" : name.includes("get") ? "$-1\r\n" : "+OK\r\n");
      }
    });
  });
  await listen(server, port);
  try {
    let value: string | null | undefined;
    for (let i = 0; i < 40 && value === undefined; i++) {
      await new Promise((r) => setTimeout(r, 100));
      value = await cache.get("k").catch(() => undefined);
    }
    assert.equal(value, null);
  } finally {
    cache.disconnect();
    sockets.forEach((s) => s.destroy());
    server.close();
  }
});
