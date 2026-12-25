#!/usr/bin/env python3
"""Synthetic gate-only tests; these do NOT simulate Xcode or native gestures."""
import copy,json,subprocess,sys,tempfile
from pathlib import Path
checker=Path(__file__).with_name('verify-test-build-settings.py')
name='Composer3653UITests'
settings={'TARGET_NAME':name,'PRODUCT_NAME':name,'PRODUCT_MODULE_NAME':name,'EXECUTABLE_NAME':name,'FULL_PRODUCT_NAME':name+'.xctest','WRAPPER_NAME':name+'.xctest','PRODUCT_BUNDLE_IDENTIFIER':'io.github.ccch1mneyyy.dshgo.'+name,'PRODUCT_TYPE':'com.apple.product-type.bundle.ui-testing','TEST_TARGET_NAME':'Runner','USES_XCTRUNNER':'YES','PLATFORM_NAME':'iphonesimulator','SDK_NAME':'iphonesimulator26.5','SUPPORTED_PLATFORMS':'iphonesimulator','ARCHS':'x86_64','CODE_SIGNING_ALLOWED':'NO','EXECUTABLE_PATH':name+'.xctest/'+name}
base=[{'target':name,'buildSettings':settings}]

def run(label,ok,change=lambda r:None):
    rows=copy.deepcopy(base);change(rows)
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);(d/'input').write_text(json.dumps(rows));r=subprocess.run([sys.executable,str(checker),str(d/'input'),str(d/'output')],capture_output=True,text=True)
        assert (r.returncode==0)==ok,(label,r.stderr,r.stdout)
        if ok: assert (d/'output').is_file()
        print(label,'expected',ok,'accepted',r.returncode==0)
run('named xctest and separate executable',True)
run('v1 blank name',False,lambda r:r[0]['buildSettings'].update(PRODUCT_NAME=''))
run('v1 executable collides with wrapper',False,lambda r:r[0]['buildSettings'].update(EXECUTABLE_PATH='.xctest'))
run('not a native UITest',False,lambda r:r[0]['buildSettings'].update(PRODUCT_TYPE='com.apple.product-type.bundle.unit-test'))
run('mixed architecture',False,lambda r:r[0]['buildSettings'].update(ARCHS='arm64'))
run('wrong SDK',False,lambda r:r[0]['buildSettings'].update(SDK_NAME='iphonesimulator26.4'))
run('wrong test host',False,lambda r:r[0]['buildSettings'].update(TEST_HOST='Runner.app/Runner'))
run('wrong target app',False,lambda r:r[0]['buildSettings'].update(TEST_TARGET_NAME='Other'))
run('missing target',False,lambda r:r.clear())
run('duplicate target',False,lambda r:r.append(copy.deepcopy(r[0])))
print('10/10 synthetic resolved-setting gate cases passed (not Xcode build evidence)')
