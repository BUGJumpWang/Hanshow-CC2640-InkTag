from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.request import urlopen, Request
import hashlib, json, re, sys

ROOT = Path(__file__).resolve().parents[1] / 'upstream' / 'ink-tag'
ROOT.mkdir(parents=True, exist_ok=True)
ref = 'main'
try:
    html = urlopen(Request('https://github.com/solar2ain/ink-tag', headers={'User-Agent':'CC2640-InkTag-research'}), timeout=15).read().decode()
    match = re.search(r'"currentOid":"([0-9a-f]{40})"', html)
    if match:
        ref = match.group(1)
except Exception as exc:
    print('Commit lookup:', exc)
paths = sys.argv[1:] or [
 'LICENSE', 'version.json',
 'webui/src/protocol/client.ts', 'webui/src/protocol/types.ts',
 'webui/src/protocol/bluetoothDiscovery.ts', 'webui/src/protocol/generatedCommandsV2.ts',
 'webui/src/protocol/image.ts',
 'firmware/common/epd/inktag_epd_service.h', 'firmware/common/epd/inktag_epd_service.c',
 'firmware/common/epd/inktag_protocol_v2.h',
 'firmware/common/epd/inktag_epd_commands.c',
 'firmware/common/protocol/inktag_protocol_core.h',
]
manifest_path = ROOT / 'FETCHED.json'
manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {'repository':'https://github.com/solar2ain/ink-tag','ref':ref,'files':{}}
ref = manifest['ref']
def fetch(path):
    dst = ROOT / path
    if dst.exists():
        return path, dst.read_bytes()
    url = 'https://raw.githubusercontent.com/solar2ain/ink-tag/' + ref + '/' + path
    data = urlopen(Request(url, headers={'User-Agent':'CC2640-InkTag-research'}), timeout=35).read()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    return path, data
with ThreadPoolExecutor(max_workers=8) as pool:
    futures = {pool.submit(fetch,path):path for path in paths}
    for future in as_completed(futures):
        try:
            path, data = future.result()
            manifest['files'][path] = {'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
            print(path, len(data))
        except Exception as exc:
            print('FAILED',futures[future],str(exc))
manifest_path.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
print('Ref:',ref)
