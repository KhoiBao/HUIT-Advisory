const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');

function service(fetchImpl) {
  const source = fs.readFileSync('src/app/services/chat-stream.service.ts', 'utf8');
  const js = ts.transpileModule(source, { compilerOptions: {
    target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, experimentalDecorators: true
  } }).outputText;
  const exports = {};
  const sandbox = { exports, TextDecoder, fetch: fetchImpl, require: name => {
    if (name === '@angular/core') return { Injectable: () => value => value, SecurityContext: { HTML: 1 } };
    if (name.endsWith('/environment')) return { environment: { apiUrl: '/api' } };
    if (name === 'marked') return require('marked');
    throw Error(name);
  }};
  vm.runInNewContext(js, sandbox);
  return new exports.ChatStreamService({ sanitize: (_context, html) => html });
}

test('SSE handles UTF-8 and frame boundaries split at every byte', async () => {
  const encoded = new TextEncoder().encode('data: {"type":"delta","text":"Tiếng Việt"}\n\ndata: {"type":"done"}\n\n');
  const stream = new ReadableStream({ start(controller) {
    for (const byte of encoded) controller.enqueue(new Uint8Array([byte]));
    controller.close();
  }});
  const events = [];
  await service(async () => new Response(stream)).send('test', new AbortController().signal, event => events.push(event));
  assert.equal(events[0].text, 'Tiếng Việt');
  assert.equal(events.at(-1).type, 'done');
});

test('delta is delivered before stream finishes', async () => {
  let controller;
  const stream = new ReadableStream({ start(value) { controller = value; } });
  const events = [];
  const pending = service(async () => new Response(stream)).send('test', new AbortController().signal, e => events.push(e));
  controller.enqueue(new TextEncoder().encode('data: {"type":"delta","text":"Hello"}\n\n'));
  await new Promise(resolve => setTimeout(resolve, 10));
  assert.equal(events[0].text, 'Hello');
  controller.enqueue(new TextEncoder().encode('data: {"type":"done"}\n\n'));
  controller.close();
  await pending;
});

test('EOF without done reports interrupted response', async () => {
  await assert.rejects(service(async () => new Response('data: {"type":"delta","text":"partial"}\n\n'))
    .send('test', new AbortController().signal, () => {}), /ngắt/);
});

test('server error event does not become answer text', async () => {
  const seen = [];
  await assert.rejects(service(async () => new Response('data: {"type":"error","message":"failed"}\n\n'))
    .send('test', new AbortController().signal, e => seen.push(e)), /failed/);
  assert.equal(seen.length, 0);
});

test('request carries abort signal and includes credentials', async () => {
  const controller = new AbortController();
  const client = service(async (_url, init) => {
    assert.equal(init.signal, controller.signal);
    assert.equal(init.credentials, 'include');
    assert.equal(init.method, 'POST');
    throw new DOMException('Aborted', 'AbortError');
  });
  await assert.rejects(client.send('test', controller.signal, () => {}), { name: 'AbortError' });
});
