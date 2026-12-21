from pathlib import Path
import hashlib,json,zipfile
r=Path(__file__).resolve().parents[1]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
a=json.loads((r/'release/audit.json').read_text())
v=json.loads((r/'release/validation.json').read_text())
z=r/'dist'/('InkTag-CC2640-StellarM3N-v'+a['version']+'-candidate.zip')
assert v['candidate_sha256']==a['candidate_sha256'] and v['offline_result']=='PASS'
assert len(v['reports'])==11 and 'clock-partial-report.json' in v['reports']
for name,item in v['reports'].items():
 p=r/'release'/name;report=json.loads(p.read_text());assert report['result']=='PASS' and report['candidate_sha256']==a['candidate_sha256'];assert sha(p)==item['sha256']
for name,digest in a['source_sha256'].items():assert sha(r/name)==digest
assert sha(r/'release'/a['candidate'])==a['candidate_sha256']
assert sha(r/'upstream/SNAPSHOT.json')==v['upstream_snapshot_sha256']
snapshot=json.loads((r/'upstream/SNAPSHOT.json').read_text())
for name,item in snapshot['files'].items():
 p=r/'upstream'/name;assert p.stat().st_size==item['bytes'] and sha(p)==item['sha256']
with zipfile.ZipFile(z) as archive:
 assert archive.testzip() is None
 for name in archive.namelist():assert archive.read(name)==(r/name).read_bytes(),name
 for line in archive.read('release/SHA256SUMS.txt').decode().splitlines():
  digest,name=line.split('  ',1);assert hashlib.sha256(archive.read('release/'+name)).hexdigest()==digest,name
 assert archive.read('release/'+a['candidate'])==(r/'release'/a['candidate']).read_bytes()
 assert all(not(n.startswith('release/') and n.endswith('-candidate.hex')) or n=='release/'+a['candidate'] for n in archive.namelist())
 for name in ['README.md','release/刷写与验证.md','docs/CHANGES-v0.1.6.md','docs/CHANGES-v0.1.7.md','docs/CHANGES-v0.1.8.md','docs/CHANGES-v0.1.9.md','docs/CHANGES-v0.1.10.md','upstream/clock-edge/SOURCE.json','upstream/clock-edge/v019-photo-transition.json','upstream/clock-waveform/SOURCE.json','docs/WEBUI-CC2640R2F.md','tools/inktag-cc2640-label.user.js','tools/webui-cc2640r2f.patch','tests/mcu_label_harness.mjs','tests/display_scheduling.py','upstream/webui-label/SOURCE.json','docs/previews/clock.png','docs/previews/calendar.png','firmware/telemetry.inc','firmware/clock_partial.inc','tools/clock-refresh-test.html','upstream/waveshare-partial/LICENSE','upstream/waveshare-partial/SOURCE.json','tests/clock_partial.py','tests/clock_helper_harness.mjs','upstream/page-font/OFL.txt','tools/nfc-config-backup.html','firmware/nfc.inc','upstream/solokeys-fm11nc08/chip.rs','upstream/solokeys-fm11nc08/LICENSE-APACHE']:
  assert archive.read(name)==(r/name).read_bytes()
 count=len(archive.namelist())
result={'result':'PASS','hex':a['candidate'],'hex_sha256':a['candidate_sha256'],'zip':str(z),'zip_sha256':sha(z),'reports':len(v['reports']),'source_match':True,'package_content_match':True,'files':count,'bytes':z.stat().st_size,'hardware':'NOT_TESTED'}
(r/'build/last-package-verification.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
