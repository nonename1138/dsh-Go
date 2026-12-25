// Verify the actual full app SDK receipts from both CI subjects, recomputing the
// same scenario gate rather than mistaking a generic green CI status for proof.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {adapterSha,fixtureFiles,messagesProblem,sourceRefs} from '../../ios/engine-smoke/messages-progress.mjs';
const repo=fileURLToPath(new URL('../../../',import.meta.url));
const sha=path=>createHash('sha256').update(readFileSync(path)).digest('hex');
const fixtureHashes=Object.fromEntries(fixtureFiles.map(path=>[path,sha(join(repo,path))]));
const read=(root,n)=>readFileSync(join(root,n),'utf8');
const trees={baseline:'fb26a2c8db9cd1fffea0dbaae6af1f484a1f27a9',fixed:'d7946609ad3c8a9c679c898adb06f71ff8530c38'};
function verify(root,expected){
 const receipt=JSON.parse(read(root,'messages-receipt.json'));
 const prep=JSON.parse(read(root,'prepared-runtime.json'));
 assert.equal(read(root,'source-commit.txt').trim(),sourceRefs[expected]);
 assert.equal(read(root,'source-tree.txt').trim(),trees[expected]);
 assert.equal(read(root,'app-check-status.txt').trim(),'0');
 assert.equal(read(root,'source-status-before.txt').trim(),'');
 assert.equal(read(root,'expected-test-paths.txt'),read(root,'current-test-paths.txt'));
 assert.deepEqual(read(root,'expected-test-paths.txt').trim().split('\n'),[...fixtureFiles].sort());
 assert.equal(receipt.expected,expected);assert.equal(receipt.sourceRef,sourceRefs[expected]);assert.equal(receipt.head,sourceRefs[expected]);assert.equal(receipt.sourceTree,trees[expected]);
 assert.deepEqual(receipt.fixtureHashes,fixtureHashes);
 for(const key of ['archiveAdapterSha','installedAdapterSha'])assert.equal(receipt[key],adapterSha[expected]);
 assert.equal(prep.adapterSha,adapterSha[expected]);assert.equal(receipt.archiveSha,prep.archiveSha);assert.match(receipt.archiveSha,/^[a-f0-9]{64}$/);
 assert.equal(receipt.passed,true);assert.equal(receipt.failure,null);
 assert.ok(receipt.simulator.runtime.includes('iOS'));assert.ok(receipt.simulator.model.startsWith('iPhone'));
 assert.equal(receipt.simulator.hostArch,'arm64');assert.ok(receipt.simulator.appArch.trim().split(/\s+/).includes('arm64'));
 assert.equal(messagesProblem(receipt.steps,receipt.requests,expected),null,'actual SDK case gate');
 const start=receipt.steps.find(s=>s.step==='messages start');assert.equal(start.nodeVersion,'24.22.1');assert.equal(start.dshVersion,'0.3.0-rc.2');
 return {receipt,toolchain:{macos:read(root,'macos.txt'),xcode:read(root,'xcode.txt'),flutter:read(root,'flutter.txt').split('\n').find(line=>line.startsWith('Flutter ')),hostNode:read(root,'host-node.txt').trim()}};
}
const base=verify(resolve(process.argv[2]),'baseline');const fixed=verify(resolve(process.argv[3]),'fixed');
assert.deepEqual(base.toolchain,fixed.toolchain,'toolchain mismatch; do not conflate devices/builds');
assert.equal(base.toolchain.hostNode,'v24.22.1');assert.match(base.toolchain.flutter,/^Flutter 3\.47\.7\b/);
assert.deepEqual(base.receipt.simulator,fixed.receipt.simulator,'simulator runtime/model/architecture mismatch');
const outcomes=r=>Object.fromEntries(r.steps.filter(s=>['messages ping','messages comment','messages unknown','messages progress','messages cancel'].includes(s.step)).map(s=>[s.step,{kind:s.kind,code:s.code,cancelCause:s.cancelCause,retries:s.retries,toolCalls:s.toolCalls}]));
console.log(JSON.stringify({conclusion:'Actual embedded iOS app SDK regression: 3 finite legacy failures reproduced and corrected; genuine output and user cancellation preserved',fixtureHashes,simulator:fixed.receipt.simulator,toolchain:fixed.toolchain,baseline:{source:base.receipt.sourceRef,adapter:base.receipt.installedAdapterSha,archive:base.receipt.archiveSha,outcomes:outcomes(base.receipt)},fixed:{source:fixed.receipt.sourceRef,adapter:fixed.receipt.installedAdapterSha,archive:fixed.receipt.archiveSha,outcomes:outcomes(fixed.receipt)}},null,2));
