// Test-only Messages peer. No accounts, external requests or production settings.
// The body/headers distinguish the registered DeepSeek adapter from the generic
// OpenAI fake peer. A finite late answer exposes the baseline without hanging CI.
import http from 'node:http';
import { once } from 'node:events';
import { performance } from 'node:perf_hooks';
import { setTimeout as delay } from 'node:timers/promises';

export const fixtureKey = 'dsh-go-4399-simulator-placeholder';
export const idleMs = 2000;
export const scenarios = ['ping', 'comment', 'unknown', 'progress', 'cancel'];
export const adapterSha = {
  baseline: '34b8bffe56aea489b9c0d0d315b1bcea5dd4bcaeb493fa6c08c67949b45c1b39',
  fixed: '1a88cb0ec093262f9eb0590c2ace6185132f4a0050b37b4dbe5d501f5373017b',
};
export const progressText = 'valid progress stays alive';
export const cancelText = 'cancel-ready';
export const sourceRefs = {
  baseline: '9a2c6fe1f1323c2e1cf013cd44e453a0ef8190f2',
  fixed: '8f0355961bdecc7c1d79d77719fc5acdceb8cf0b',
};
export const fixtureFiles = [
  'app/integration_test/ios_engine_check.dart',
  'app/integration_test/ios_messages_progress_fixture.dart',
  'app/integration_test/messages_progress_linux_contract.dart',
  'tooling/ios/engine-smoke/app-check.mjs',
  'tooling/ios/engine-smoke/messages-progress.mjs',
  'tooling/ios/engine-smoke/messages-progress.test.mjs',
  'tooling/ios/engine-smoke/messages-progress.md',
];
// Node/Undici abort closes asynchronously after a session end. Wait finitely;
// if the close never arrives the test must fail rather than guess.
export async function waitForPeerClose(requests) {
  const deadline = performance.now() + 3000;
  while (performance.now() < deadline && requests.some(r => scenarios.includes(r.kind) && r.elapsedMs === null)) {
    await delay(50);
  }
}
const parts = ['valid ', 'progress ', 'stays ', 'alive'];
const finishText = (kind) => 'late ' + kind;
const frame = (type, data = {}) => 'event: ' + type + '\ndata: ' + JSON.stringify({ type, ...data }) + '\n\n';
const live = (res) => !res.destroyed && !res.writableEnded;
const write = (res, value) => { if (live(res)) res.write(value); };
function begin(res) {
  write(res, frame('message_start', { message: { id: 'msg-fixture', type: 'message',
    role: 'assistant', model: 'deepseek-flash', content: [], usage: { input_tokens: 5, output_tokens: 0 },
    stop_reason: null, stop_sequence: null } }));
  write(res, frame('content_block_start', { index: 0, content_block: { type: 'text', text: '' } }));
}
const delta = (res, text) => write(res, frame('content_block_delta', { index: 0, delta: { type: 'text_delta', text } }));
function finish(res) {
  write(res, frame('content_block_stop', { index: 0 }));
  write(res, frame('message_delta', { delta: { stop_reason: 'end_turn', stop_sequence: null }, usage: { output_tokens: 3 } }));
  if (live(res)) res.end(frame('message_stop'));
}

export async function startMessagesProgressModel() {
  const requests = [];
  const server = http.createServer(async (req, res) => {
    try {
      if (req.method !== 'POST' || req.url !== '/v1/messages') {
        res.writeHead(404); res.end(); return;
      }
      let length = 0;
      const data = [];
      for await (const chunk of req) {
        length += chunk.length;
        if (length > 8 * 1024 * 1024) { res.writeHead(413); res.end(); return; }
        data.push(chunk);
      }
      const body = JSON.parse(Buffer.concat(data).toString('utf8'));
      const protocol = body.stream === true && body.model === 'deepseek-flash' &&
        req.headers['x-api-key'] === fixtureKey &&
        req.headers['accept'] === 'text/event-stream' &&
        req.headers['anthropic-version'] === '2023-06-01' &&
        typeof req.headers['x-deepseek-harness-user-id'] === 'string' &&
        Array.isArray(body.messages);
      if (!protocol) { res.writeHead(422); res.end('wrong adapter or fixture protocol'); return; }

      // A title/auxiliary prompt may embed the test text. Only an exact authored
      // text block with a session ID counts as one of the main test requests.
      const blockTexts = body.messages.filter(m => m.role === 'user').flatMap(m =>
        Array.isArray(m.content) ? m.content.filter(b => b.type === 'text').map(b => b.text) : []);
      const matches = scenarios.filter(kind => blockTexts.includes('[DSH_IOS_4399:' + kind + ']'));
      const session = typeof req.headers['x-deepseek-harness-session-id'] === 'string';
      const kind = matches.length === 1 && session ? matches[0] : 'auxiliary';
      const row = { kind, protocol, session, pulses: 0, partialSent: false, deliveredAnswer: false, elapsedMs: null };
      requests.push(row);
      const clock = performance.now();
      res.on('close', () => { row.elapsedMs = Math.round(performance.now() - clock); });
      res.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-cache' });
      res.flushHeaders();
      if (kind === 'progress') {
        begin(res);
        for (const part of parts) {
          await delay(800);
          if (!live(res)) return;
          delta(res, part);
          row.pulses++;
        }
      } else if (kind !== 'auxiliary') {
        if (kind === 'cancel') {
          begin(res);
          row.partialSent = true;
          delta(res, cancelText);
        }
        // Held over three idle windows, with a finite end on the old adapter.
        const deadline = performance.now() + 7000;
        while (live(res) && performance.now() < deadline) {
          write(res, kind === 'comment' ? ': keepalive\n\n' :
            frame(kind === 'ping' || kind === 'cancel' ? 'ping' : 'future_provider_notice'));
          row.pulses++;
          await delay(125);
        }
        if (!live(res)) return;
        if (kind !== 'cancel') begin(res);
        delta(res, finishText(kind));
      } else {
        begin(res); delta(res, 'Synthetic auxiliary result.');
      }
      if (!live(res)) return;
      row.deliveredAnswer = true;
      finish(res);
    } catch {
      if (!res.headersSent) res.writeHead(400);
      if (live(res)) res.end();
    }
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  return {
    baseURL: 'http://127.0.0.1:' + server.address().port + '/v1', requests,
    async close() {
      server.closeAllConnections();
      await new Promise(resolve => server.close(resolve));
    },
  };
}

/** Judge both finite baseline counterexample and fix, plus genuine long text. */
export function messagesProblem(steps, requests, expected) {
  if (!Object.hasOwn(adapterSha, expected)) return 'Unknown expected adapter revision';
  const order = ['main', 'messages install', 'messages start', 'messages settings',
    ...scenarios.map(x => 'messages ' + x), 'messages stop', 'done'];
  if (steps.length !== order.length || steps.some((s, i) => s.step !== order[i])) return 'Missing or unordered Messages steps';
  const by = Object.fromEntries(steps.map(s => [s.step, s]));
  if (by['messages install'].phase !== 'installed' || by['messages start'].mode !== 'ios-embedded' ||
      by['messages start'].phase !== 'running' || by['messages start'].dshVersion !== '0.3.0-rc.2' ||
      typeof by['messages start'].bundledVersion !== 'string' || !by['messages start'].bundledVersion ||
      typeof by['messages start'].nodeVersion !== 'string' || !by['messages start'].nodeVersion || by['messages stop'].phase !== 'installed' ||
      by['messages settings'].idleMs !== idleMs || by['messages settings'].provider !== 'deepseek-official') {
    return 'Embedded engine, settings, or stop was not verified';
  }
  for (const kind of scenarios) {
    const result = by['messages ' + kind];
    const matching = requests.filter(r => r.kind === kind);
    if (matching.length !== 1) return kind + ': missing or repeated primary Messages POST';
    const row = matching[0];
    if (!Number.isFinite(row.elapsedMs) || row.elapsedMs < 0 || !row.protocol || !row.session || (kind !== 'cancel' && row.pulses < 3) || !result.dequeued ||
        result.retries !== 0 || result.toolCalls !== 0) return kind + ': missing real adapter/session evidence';
    if (kind === 'cancel') {
      if (!row.partialSent || row.deliveredAnswer || row.elapsedMs >= 6000 || result.kind !== 'aborted' ||
          result.cancelCause !== 'user' || result.code !== null || result.text !== cancelText) {
        return kind + ': expected user cancellation after real partial text, never a completed response';
      }
    } else if (kind === 'progress' || expected === 'baseline') {
      const answer = kind === 'progress' ? progressText : finishText(kind);
      if (!row.deliveredAnswer || row.elapsedMs < (kind === 'progress' ? 3000 : 6500) ||
          result.kind !== 'completed' || result.code !== null || result.text !== answer) {
        return kind + ': expected a finite, late real response';
      }
    } else if (row.deliveredAnswer || row.elapsedMs < idleMs * 0.65 || row.elapsedMs >= 6000 || result.kind !== 'error' || result.code !== 'TIMEOUT' || result.text !== '') {
      return kind + ': expected adapter TIMEOUT before the late answer';
    }
  }
  return null;
}
