import http from "node:http";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function forward(req, path, body) {
  return new Promise((resolve, reject) => {
    const headers = { connection: "close" };
    for (const name of [
      "cookie",
      "x-grownest-console",
      "content-type",
      "accept",
      "x-twilio-signature",
    ]) {
      if (req.headers.has(name)) headers[name] = req.headers.get(name);
    }
    if (body) headers["content-length"] = String(body.length);
    const upstream = http.request(
      {
        hostname: "127.0.0.1",
        port: 8000,
        path,
        method: req.method,
        headers,
        agent: false,
      },
      (res) => {
        const chunks = [];
        res.on("data", (chunk) => chunks.push(chunk));
        res.on("error", reject);
        res.on("aborted", () =>
          reject(
            Object.assign(new Error("Response interrupted"), {
              code: "ECONNRESET",
            }),
          ),
        );
        res.on("end", () =>
          resolve({
            status: res.statusCode,
            headers: res.headers,
            body: Buffer.concat(chunks),
          }),
        );
      },
    );
    upstream.on("error", reject);
    upstream.setTimeout(35000, () =>
      upstream.destroy(
        Object.assign(new Error("API timeout"), { code: "ETIMEDOUT" }),
      ),
    );
    upstream.end(body);
  });
}
async function proxy(req) {
  const url = new URL(req.url);
  const path = url.pathname + url.search;
  const read = req.method === "GET";
  const body = read ? undefined : Buffer.from(await req.arrayBuffer());
  const failure = (detail, status) =>
    Response.json(
      {
        detail:
          detail + (read ? "" : " Check the journey before resubmitting."),
      },
      { status, headers: { "Cache-Control": "no-store" } },
    );
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const res = await forward(req, path, body);
      const headers = new Headers({ "Cache-Control": "no-store" });
      for (const name of [
        "content-type",
        "retry-after",
        "x-content-type-options",
        "referrer-policy",
        "x-frame-options",
      ]) {
        if (res.headers[name]) headers.set(name, res.headers[name]);
      }
      for (const cookie of res.headers["set-cookie"] || [])
        headers.append("set-cookie", cookie);
      if (res.status >= 500 && !headers.get("content-type")?.includes("json"))
        return failure(
          "FastAPI returned HTTP " +
            res.status +
            ". Check the port 8000 terminal for the traceback.",
          res.status,
        );
      return new Response(res.status === 204 ? null : res.body, {
        status: res.status,
        headers,
      });
    } catch (err) {
      const code = err.code || "PROXY_ERROR";
      if (
        read &&
        !attempt &&
        ["ECONNRESET", "ECONNREFUSED", "EPIPE"].includes(code)
      ) {
        await new Promise((done) => setTimeout(done, 300));
        continue;
      }
      console.error("GrowNest API", req.method, url.pathname, code);
      return failure(
        "FastAPI on port 8000 did not respond (" + code + ").",
        code === "ETIMEDOUT" ? 504 : 502,
      );
    }
  }
}
export { proxy as GET, proxy as POST };
