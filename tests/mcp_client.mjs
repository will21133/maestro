// Uses the MCP server through the official TypeScript SDK, the way real clients do.
//
//   npm install --prefix /some/folder @modelcontextprotocol/sdk
//   node tests/mcp_client.mjs /some/folder/node_modules <command> [arguments…]
//
// Example: node tests/mcp_client.mjs /tmp/sdk/node_modules python -m maestro mcp
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [modules, command, ...args] = process.argv.slice(2);
const sdk = (file) => import(pathToFileURL(path.resolve(modules, "@modelcontextprotocol/sdk/dist/esm", file)));
const { Client } = await sdk("client/index.js");
const { StdioClientTransport } = await sdk("client/stdio.js");

const home = fs.mkdtempSync(path.join(os.tmpdir(), "maestro-sdk-"));
const transport = new StdioClientTransport({
  command, args,
  env: { ...process.env, MAESTRO_LANG: "en", MAESTRO_OUTPUT: path.join(home, "output"), MAESTRO_SAMPLES: path.join(home, "samples") },
});
const client = new Client({ name: "maestro-test", version: "1.0.0" });
await client.connect(transport);
const options = { timeout: 600000, resetTimeoutOnProgress: true };
const call = async (name, a = {}, o = {}) => {
  const r = await client.callTool({ name, arguments: a }, undefined, { ...options, ...o });
  return { error: r.isError === true, text: r.content[0].text };
};

try {
  console.log("connected:", client.getServerVersion().name, client.getServerVersion().version);
  assert.match(client.getInstructions(), /get_guide/);
  const { tools } = await client.listTools();
  assert.equal(tools.length, 9);
  console.log("tools:", tools.map((t) => t.name).join(", "));

  assert.match((await call("get_guide")).text, /check_score/);
  const example = JSON.parse((await call("get_example_score", { name: "lantern_village" })).text);
  assert.equal(JSON.parse((await call("check_score", { score: example })).text).ok, true);

  const score = { title: "SDK test", tempo: 120, tracks: [
    { name: "Flute", instrument: "flute", notes: "E5/q G5 A5 B5 | C6/w" },
    { name: "Harp", instrument: "harp", notes: "(C3/e G3 C4 E4)x2 | [C3 G3 C4]/w" }] };
  const steps = [];
  const r = await call("render_score", { score }, { onprogress: (p) => steps.push(p.progress) });
  assert.equal(r.error, false, r.text);
  const result = JSON.parse(r.text);
  const files = [result.takes[0].mix_wav, result.takes[0].performance_midi, result.score_musicxml, result.score_midi,
    ...Object.values(result.takes[0].stems)];
  for (const f of files) assert.ok(fs.statSync(f).size > 100, f);
  assert.ok(steps.length > 3);
  console.log("rendered:", path.basename(result.output_dir), files.length, "files,", steps.length, "progress messages");

  const list = JSON.parse((await call("list_renders")).text);
  assert.equal(list.renders.length, 1);
  assert.equal(JSON.parse((await call("list_renders", { id: list.renders[0].id })).text).title, "SDK test");

  const bad = await call("render_score", { score: { tracks: [{ instrument: "piano", notes: "H4/q" }] } });
  assert.ok(bad.error && /unknown pitch 'H4'/.test(bad.text));
  await assert.rejects(client.callTool({ name: "no_such_tool", arguments: {} }), /Unknown tool/);

  const stop = new AbortController();
  const long = { title: "Long", tracks: [{ instrument: "strings", notes: "([C4 E4 G4]/s)x3000" }] };
  const pending = call("render_score", { score: long }, { signal: stop.signal, onprogress: () => stop.abort("enough") });
  await assert.rejects(pending);
  await client.ping();
  assert.equal(JSON.parse((await call("list_renders")).text).renders.length, 1);
  assert.deepEqual(fs.readdirSync(path.join(home, "output")), [path.basename(result.output_dir)]);
  console.log("errors and cancellation: ok");
} finally {
  await client.close();
  fs.rmSync(home, { recursive: true, force: true });
}
