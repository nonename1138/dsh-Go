// Synthetic data only: test the comparison gate, NOT either iOS application.
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,rmSync,writeFileSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {adapterSha,fixtureFiles,sourceRefs} from '../../ios/engine-smoke/messages-progress.mjs';
const root=fileURLToPath(new URL('../../../',import.meta.url));
const checker=fileURLToPath(new URL('./compare-receipts.mjs',import.meta.url));
const hashes=Object.fromEntries(fixtureFiles.map(path=>[path,createHash('sha256').update(readFileSync(join(root,path))).digest('hex')]));
const trees={baseline:'fb26a2c8db9cd1fffea0dbaae6af1f484a1f27a9',fixed:'d7946609ad3c8a9c679c898adb06f71ff8530c38'};
function synthetic(subject){
 const baseline=subject==='baseline';const archiveSha=(baseline?'a':'b').repeat(64);
 const receipt={expected:subject,sourceRef:sourceRefs[subject],head:sourceRefs[subject],sourceTree:trees[subject],fixtureHashes:{...hashes},
   archiveSha,archiveAdapterSha:adapterSha[subject],installedAdapterSha:adapterSha[subject],passed:true,failure:null,
   simulator:{runtime:'com.apple.CoreSimulator.SimRuntime.iOS-synthetic',model:'iPhone synthetic',hostArch:'arm64',hostKernel:'synthetic',appArch:'arm64'},
   steps:[{step:'main'},{step:'messages install',phase:'installed'},{step:'messages start',phase:'running',mode:'ios-embedded',dshVersion:'0.3.0-rc.2',nodeVersion:'24.22.1',bundledVersion:subject},{step:'messages settings',idleMs:2000,provider:'deepseek-official'}],requests:[]};
 for(const kind of ['ping','comment','unknown','progress','cancel']){
  const cancelled=kind==='cancel',progress=kind==='progress';
  const completed=!cancelled&&(progress||baseline);
  receipt.steps.push({step:'messages '+kind,dequeued:true,retries:0,toolCalls:0,kind:cancelled?'aborted':completed?'completed':'error',code:cancelled||completed?null:'TIMEOUT',cancelCause:cancelled?'user':null,text:cancelled?'cancel-ready':progress?'valid progress stays alive':baseline?'late '+kind:''});
  receipt.requests.push({kind,protocol:true,session:true,pulses:cancelled?1:4,partialSent:cancelled,deliveredAnswer:completed,elapsedMs:cancelled?200:progress?3200:baseline?7000:2000});
 }
 receipt.steps.push({step:'messages stop',phase:'installed'},{step:'done'});
 const paths=[...fixtureFiles].sort().join('\n')+'\n';
 return {'messages-receipt.json':receipt,'prepared-runtime.json':{archiveSha,adapterSha:adapterSha[subject]},'source-commit.txt':sourceRefs[subject]+'\n','source-tree.txt':trees[subject]+'\n','app-check-status.txt':'0\n','source-status-before.txt':'','expected-test-paths.txt':paths,'current-test-paths.txt':paths,'macos.txt':'synthetic Mac\n','xcode.txt':'synthetic Xcode\n','flutter.txt':'Flutter 3.47.7 synthetic\n','host-node.txt':'v24.22.1\n'};
}
function run(name,accept,alter=()=>{}){
 const dir=mkdtempSync(join(tmpdir(),'4399-synthetic-receipts-'));
 try{
  const base=synthetic('baseline'),fixed=synthetic('fixed');alter(base,fixed);
  for(const [n,files] of [['base',base],['fix',fixed]]){const target=join(dir,n);mkdirSync(target);for(const [file,value] of Object.entries(files)){writeFileSync(join(target,file),typeof value==='string'?value:JSON.stringify(value));}}
  const result=spawnSync(process.execPath,[checker,join(dir,'base'),join(dir,'fix')],{encoding:'utf8'});
  assert.equal(result.status===0,accept,`${name}: ${result.stderr}`);
  console.log(JSON.stringify({name,expectedAccept:accept,accepted:result.status===0}));
 }finally{rmSync(dir,{recursive:true,force:true});}
}
run('specific synthetic paired contrast',true);
run('wrong installed adapter',false,(_,f)=>f['messages-receipt.json'].installedAdapterSha='0'.repeat(64));
run('wrong source tree',false,(b)=>b['messages-receipt.json'].sourceTree='bad');
run('fixture drift',false,(_,f)=>f['messages-receipt.json'].fixtureHashes[fixtureFiles[0]]='bad');
run('generic completion instead of TIMEOUT',false,(_,f)=>f['messages-receipt.json'].steps.find(s=>s.step==='messages ping').kind='completed');
run('wrong simulator model',false,(_,f)=>f['messages-receipt.json'].simulator.model='iPhone other');
run('not embedded',false,(b)=>b['messages-receipt.json'].steps.find(s=>s.step==='messages start').mode='remote');
run('wrong native node version',false,(_,f)=>f['messages-receipt.json'].steps.find(s=>s.step==='messages start').nodeVersion='24.24.0');
run('missing cancel on actual partial',false,(_,f)=>f['messages-receipt.json'].requests.find(r=>r.kind==='cancel').partialSent=false);
run('duplicate primary request',false,(_,f)=>f['messages-receipt.json'].requests.push({...f['messages-receipt.json'].requests[0]}));
run('app archive mismatch',false,(b)=>b['prepared-runtime.json'].archiveSha='c'.repeat(64));
run('production delta',false,(_,f)=>f['current-test-paths.txt']+='app/lib/main.dart\n');
run('missing receipt despite green exit',false,(_,f)=>delete f['messages-receipt.json']);
run('toolchain mismatch',false,(_,f)=>f['xcode.txt']='other Xcode');
console.log('14/14 synthetic receipt-comparison boundary tests passed (not iOS acceptance)');
