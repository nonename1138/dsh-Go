#!/usr/bin/env python3
"""Fail early if the generated native UI test product would mis-build again.
The input must be Xcode's resolved -showBuildSettings -json for the actual target,
not a guessed/plist-only configuration. Only stable settings are retained.
"""
import json
import sys
from pathlib import Path, PurePosixPath

source=Path(sys.argv[1])
out=Path(sys.argv[2])
rows=json.loads(source.read_text())
name='Composer3653UITests'
matching=[row['buildSettings'] for row in rows if row.get('target')==name]
if len(matching)!=1:
    raise SystemExit('Missing/ambiguous resolved UI-test target')
s=matching[0]
expected={
    'TARGET_NAME':name,
    'PRODUCT_NAME':name,
    'PRODUCT_MODULE_NAME':name,
    'EXECUTABLE_NAME':name,
    'FULL_PRODUCT_NAME':name+'.xctest',
    'WRAPPER_NAME':name+'.xctest',
    'PRODUCT_BUNDLE_IDENTIFIER':'io.github.ccch1mneyyy.dshgo.'+name,
    'PRODUCT_TYPE':'com.apple.product-type.bundle.ui-testing',
    'TEST_TARGET_NAME':'Runner',
    'USES_XCTRUNNER':'YES',
    'PLATFORM_NAME':'iphonesimulator',
    'SDK_NAME':'iphonesimulator26.5',
    'SUPPORTED_PLATFORMS':'iphonesimulator',
    'ARCHS':'x86_64',
    'CODE_SIGNING_ALLOWED':'NO',
}
for key,value in expected.items():
    if s.get(key)!=value:
        raise SystemExit(f'Unexpected resolved {key}: expected {value!r}, got {s.get(key)!r}')
# These belong to hosted unit-test bundles; this is a distinct XCTest Runner app.
for key in ('TEST_HOST','BUNDLE_LOADER'):
    if s.get(key,''):
        raise SystemExit(f'Unexpected hosted unit-test loader: {key}')
# Explicitly verify the file (Mach-O) and directory do not resolve to one path.
executable=PurePosixPath(s.get('EXECUTABLE_PATH',''))
if executable.name!=name or executable.parent.name!=name+'.xctest':
    raise SystemExit('Unsafe/unexpected resolved EXECUTABLE_PATH: '+str(executable))
selected={key:s[key] for key in expected}
selected['EXECUTABLE_PATH_SUFFIX']=executable.parent.name+'/'+executable.name
selected['TEST_HOST']=s.get('TEST_HOST','')
selected['BUNDLE_LOADER']=s.get('BUNDLE_LOADER','')
out.write_text(json.dumps(selected,indent=2,sort_keys=True)+'\n')
