// Host-side tests for the fixture and its gate. They do NOT establish iOS
// embedded-engine behavior. With both adapter paths, exercise the real locked
// baseline/fixed DeepSeek adapters through the identical HTTP peer.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import test from 'node:test';
import { adapterSha, cancelText, fixtureKey, idleMs, messagesProblem, progressText, scenarios, startMessagesProgressModel, waitForPeerClose } from './messages-progress.mjs';

test('the observation gate rejects missing real request, transport errors, fake timeouts and wrong adapter mode', () => {
  const steps = [{ step: 'main' }, { step: 'messages install', phase: 'installed' },
    { step: 'messages start', phase: 'running', mode: 'ios-embedded', dshVersion: '0.3.0-rc.2', bundledVersion: 'fixture', nodeVersion: 'fixture' }, { step: 'messages settings', idleMs, provider: 'deepseek-official' },
    ...scenarios.map(kind => ({ step: 'messages ' + kind, dequeued: true, retries: 0, toolCalls: 0,
      kind: kind === 'progress' ? 'completed' : kind === 'cancel' ? 'aborted' : 'error',
      cancelCause: kind === 'cancel' ? 'user' : null, code: ['progress','cancel'].includes(kind) ? null : 'TIMEOUT',
      text: kind === 'progress' ? progressText : kind === 'cancel' ? cancelText : '' })), { step: 'messages stop', phase: 'installed' }, { step: 'done' }];
  const requests = scenarios.map(kind => ({ kind, protocol: true, session: true, pulses: 12,
    partialSent: kind === 'cancel', deliveredAnswer: kind === 'progress', elapsedMs: kind === 'progress' ? 3200 : 2000 }));
  assert.equal(messagesProblem(steps, requests, 'fixed'), null);
  assert.notEqual(messagesProblem(steps, requests.slice(1), 'fixed'), null);
  assert.notEqual(messagesProblem(steps, [...requests, requests[0]], 'fixed'), null);
  assert.notEqual(messagesProblem(steps, requests, 'baseline'), null);
  for (const [section, key, value] of [[4, 'code', 'TRANSPORT'], [4, 'text', 'oops'],
    [4, 'retries', 1], [4, 'toolCalls', 1], [4, 'dequeued', false], [2, 'mode', 'remote']]) {
    const altered = structuredClone(steps); altered[section][key] = value;
    assert.notEqual(messagesProblem(altered, requests, 'fixed'), null);
  }
  for (const [key, value] of [['deliveredAnswer', true], ['protocol', false], ['pulses', 1], ['elapsedMs', null], ['elapsedMs', 100], ['elapsedMs', 6900]]) {
    const altered = structuredClone(requests); altered[0][key] = value;
    assert.notEqual(messagesProblem(steps, altered, 'fixed'), null);
  }
});

test('the peer declines generic OpenAI completions and fake protocol', async () => {
  const peer = await startMessagesProgressModel();
  try {
    assert.equal((await fetch(peer.baseURL + '/chat/completions', { method: 'POST' })).status, 404);
    assert.equal((await fetch(peer.baseURL + '/messages', { method: 'POST', body: '{}' })).status, 422);
    assert.deepEqual(peer.requests, []);
  } finally { await peer.close(); }
});

for (const [expected, env] of [['baseline', 'DSH_4399_BASE_ADAPTER'], ['fixed', 'DSH_4399_FIXED_ADAPTER']]) {
  const path = process.env[env];
  test('real ' + expected + ' adapter over the fixture HTTP peer', { timeout: 65000, skip: !path }, async () => {
    assert.equal(createHash('sha256').update(await readFile(path)).digest('hex'), adapterSha[expected]);
    const { DeepSeekAdapter, resolveAdapterOptions } = await import(pathToFileURL(resolve(path)));
    const peer = await startMessagesProgressModel();
    const opts = resolveAdapterOptions({ baseURL: peer.baseURL, streamIdleTimeoutMs: idleMs, thinking: 'disabled', reasoningEffort: 'off' });
    const adapter = new DeepSeekAdapter({ options: () => opts, resolveAuth: async () => ({ headers: { 'x-api-key': fixtureKey } }),
      resolveUserId: () => 'fixture', prepareExtensions: async () => ({ fields: {}, accept: async () => {} }) });
    try {
      const steps = [{ step: 'main' }, { step: 'messages install', phase: 'installed' },
        { step: 'messages start', phase: 'running', mode: 'ios-embedded', dshVersion: '0.3.0-rc.2', bundledVersion: 'fixture', nodeVersion: 'fixture' }, { step: 'messages settings', idleMs, provider: 'deepseek-official' }];
      for (const kind of scenarios) {
        // The direct-adapter probe provides actual response facts, not actual
        // iOS lifecycle facts. The synthetic steps exercise the verdict only.
        const chunks = []; let code = null;
        const caller = new AbortController();
        const timer = setTimeout(() => caller.abort(), 15000);
        try {
          for await (const chunk of adapter.stream({ provider: 'deepseek-official', model: 'deepseek-flash',
            sessionId: 'fixture-' + kind, signal: caller.signal,
            messages: [{ role: 'user', content: [{ type: 'text', text: '[DSH_IOS_4399:' + kind + ']' }] }] })) {
            chunks.push(chunk);
            if (kind === 'cancel' && chunk.type === 'text-delta') caller.abort();
          }
        } catch (error) { code = error.code; } finally { clearTimeout(timer); }
        const cancelled = kind === 'cancel';
        const late = !cancelled && (kind === 'progress' || expected === 'baseline');
        assert.equal(code, cancelled ? 'ABORTED' : late ? null : 'TIMEOUT');
        assert.equal(chunks.some(c => c.type === 'finish'), late);
        assert.equal(chunks.filter(c => c.type === 'text-delta').map(c => c.text).join(''),
          kind === 'progress' ? progressText : cancelled ? cancelText : late ? 'late ' + kind : '');
        steps.push({ step: 'messages ' + kind, dequeued: true, retries: 0, toolCalls: 0,
          kind: cancelled ? 'aborted' : late ? 'completed' : 'error', code: cancelled ? null : code,
          cancelCause: cancelled ? 'user' : null,
          text: chunks.filter(c => c.type === 'text-delta').map(c => c.text).join('') });
      }
      steps.push({ step: 'messages stop', phase: 'installed' }, { step: 'done' });
      await waitForPeerClose(peer.requests);
      assert.equal(messagesProblem(steps, peer.requests, expected), null);
      assert.notEqual(messagesProblem(steps, peer.requests, expected === 'baseline' ? 'fixed' : 'baseline'), null);
    } finally { await peer.close(); }
  });
}
