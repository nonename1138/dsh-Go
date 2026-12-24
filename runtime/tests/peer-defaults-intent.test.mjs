import assert from 'node:assert/strict';
import {mkdtemp, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {PeerDefaults} from '../agent-host/lib/agents/peer-defaults.js';

test('an unconfigured peer does not overwrite selected model, effort or permission mode after restart', async t => {
  const data = await mkdtemp(join(tmpdir(),'peer-picks-'));
  t.after(() => rm(data,{recursive:true,force:true}));
  const prefs = new PeerDefaults(data);
  await prefs.keep({codex:{model:'picked', effort:'high', mode:'read-only'}, claude:{model:'other', mode:'plan'}});
  await prefs.keep({codex:{}, claude:{}, 'acp:dsh':{}});
  const fresh = new PeerDefaults(data);
  assert.deepEqual(await fresh.of('codex'),{model:'picked', effort:'high', mode:'read-only'});
  assert.deepEqual(await fresh.of('claude'),{model:'other', mode:'plan'});
});

test('a value, explicit null and absent field have distinct meanings; malformed inputs cannot grant access', async t => {
  const data = await mkdtemp(join(tmpdir(),'peer-picks-'));t.after(()=>rm(data,{recursive:true,force:true}));
  const prefs = new PeerDefaults(data);
  await prefs.keep({a:{model:'M',effort:'high',mode:'read-only'}});
  await Promise.all([prefs.keep({a:{effort:'low'}}),prefs.keep({a:{model:null}})]);
  assert.deepEqual(await prefs.of('a'),{effort:'low',mode:'read-only'});
  await prefs.keep({a:{effort:[],mode:3,model:{}}});
  assert.deepEqual(await prefs.of('a'),{effort:'low',mode:'read-only'});
  await prefs.keep({a:{mode:null,effort:null}});
  assert.deepEqual(await new PeerDefaults(data).of('a'),{});
});
