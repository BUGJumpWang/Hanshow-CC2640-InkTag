from pathlib import Path
import json
from firmware_emulation import Tag
ROOT=Path(__file__).resolve().parents[1]
fixture=json.loads((ROOT/'build/frontend-image-fixture.json').read_text())
tag=Tag()
assert tag.request(8,bytes.fromhex(fixture['screen']))[0][2]==0
assert tag.request(16,bytes.fromhex(fixture['begin']),transaction=33,flags=fixture['requestFlags'])[0][2]==0
for chunk in fixture['chunks']:
    assert tag.request(17,bytes.fromhex(chunk),transaction=33,flags=fixture['requestFlags'])[0][2]==0
assert bytes(tag.panel[0])==bytes.fromhex(fixture['black'])
assert bytes(tag.panel[1])==bytes(value^255 for value in bytes.fromhex(fixture['red']))
assert tag.request(18,transaction=33,flags=fixture['requestFlags'])==[bytes([18,33,0]),bytes([0xe2,0,0,18,33])]
assert tag.display_count==1
report={'result':'PASS','candidate_sha256':tag.audit['candidate_sha256'],'source':'Real InkTag WebUI encoder -> compiled Cortex-M3 adapter -> original EPD ABI',
        'frame_bytes':5512,'chunks':len(fixture['chunks']),'crc32':hex(fixture['crc32']),
        'limitation':'Original hardware EPD functions and radio are mocked'}
(ROOT/'release/webui-image-emulation-report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
