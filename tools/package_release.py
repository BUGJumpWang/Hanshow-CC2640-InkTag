from pathlib import Path
import hashlib, json, shutil, zipfile
ROOT=Path(__file__).resolve().parents[1]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    licenses=ROOT/'licenses';licenses.mkdir(exist_ok=True)
    cgt=Path('E:/ti/ti-cgt-arm_18.12.2.LTS')
    for name in ['ARM_RTS_18.12.0.LTS_manifest.html','ARM_RTS_18_12_0_LTS_f6b80632-6784-4519-9b97-1707b22a620f.spdx']:
        if (cgt/name).exists():shutil.copyfile(cgt/name,licenses/name)
    shutil.copyfile(ROOT/'upstream/ink-tag/LICENSE',ROOT/'LICENSE')
    files={p.relative_to(ROOT/'upstream').as_posix():{'bytes':p.stat().st_size,'sha256':sha(p)}
           for p in sorted((ROOT/'upstream').rglob('*')) if p.is_file() and p.name!='SNAPSHOT.json'}
    snapshot={'repositories':{'ink-tag':{'url':'https://github.com/solar2ain/ink-tag','requested_ref':'main',
        'commit_sha':None,'reason':'GitHub API rate limited; actual file content pinned below',
        'version_json':json.loads((ROOT/'upstream/ink-tag/version.json').read_text(encoding='utf-8'))},
        'ihope':{'url':'https://github.com/ihopenot/ihopebleepd',
        'reference_commit':'9b1e5c8e4f2fa1b6761d3ff0c8f7907e7eb5a2be',
        'note':'Local checkout contains BUG-Tags changes; only dithering.js copied for comparison'},
        'solokeys-fm11nc08':{'url':'https://github.com/solokeys/solo2',
        'reference_commit':'94db473776071e6027588c2b9b42596f167de7d7',
        'source_path':'components/fm11nc08/src/chip.rs',
        'irq_reference_commit':'45311f0b6761187d409ea3e7ea34f896810eb156',
        'irq_source_path':'runners/lpc55/board/src/nfc.rs',
        'note':'SPI, UID/BCC, RF FIFO and EEPROM command reference; independent Type4 implementation; energy configuration not imported; original source and Apache-2.0 license retained'},
        'canokeys-nfc':{'url':'https://github.com/canokeys/canokey-core',
        'reference_commit':'8b1681468ec29fd90990efa4b37f61699e83699a',
        'source_path':'interfaces/NFC/nfc.c',
        'note':'ISO-DEP 32-byte framing/chaining/retry reference; source and Apache-2.0 license retained'}},
        'experimental_waveform':{'source':'pinned golden BW ROM at 0x1459c; mask BB/WW; paired TP[0B] 3 to 6 and TP[2B] 12 to 15 relative to v0.1.8; active draw unchanged','revision':4,'encoding_reference':'upstream/clock-waveform/SOURCE.json','default_policy':'continuous after initial full baseline, limit=0; count saturates at 255','golden_sha256':'f3cf3ff5f23d0be98b13a03964f11f50d90af9d989d289557031b9d8389b60d1','historical_reference':'upstream/waveshare-partial/SOURCE.json; v0.1.6 only; MIT permission retained','qualification':'v0.1.10 erase halo NOT_TESTED on target panel; v0.1.9 user photo after automatic 21:09 to 21:10 shows residue; same LUT as v0.1.9; no claim of electrical charge balance or physical fringe diagnosis','erase_halo':{'radius_pixels':1,'excludes_target_black':True,'new_plane_changed':False,'source_record':'upstream/clock-edge/SOURCE.json'}},
        'mcu_presentation':{'identity':'cc2640r2_stellar_m3n','label':'CC2640R2F','source_record':'upstream/webui-label/SOURCE.json','source_patch':'tools/webui-cc2640r2f.patch','browser_script':'tools/inktag-cc2640-label.user.js','online_deployment':'NOT_PERFORMED'},
        'page_assets':{'font':'Fusion Pixel Font 2026.11.10, OFL-1.1; upstream/page-font/','lunar':'Node.js 22.20.0 ICU 77.1; upstream/calendar/','independent_reference':'Hong Kong Observatory date facts, 2025/2026/2028/2033'},
        'online_entry':{'protocol':16,'client_build':'web-af17b4064a2ebd261b74','asset':'index-C1XlHDyd.js'},
        'files':files}
    (ROOT/'upstream/SNAPSHOT.json').write_text(json.dumps(snapshot,indent=2)+'\n',encoding='utf-8')
    release=ROOT/'release'
    audit=json.loads((release/'audit.json').read_text())
    for key in ('candidate','rollback'):assert sha(release/audit[key])==audit[key+'_sha256']
    assert audit['candidate_sha256'] in (release/'刷写与验证.md').read_text(encoding='utf-8')
    reports={}
    for path in sorted(release.glob('*-report.json')):
        report=json.loads(path.read_text(encoding='utf-8'))
        assert report['result']=='PASS',path
        assert report['candidate_sha256']==audit['candidate_sha256'],f'Stale report: {path}'
        reports[path.name]={'result':'PASS','sha256':sha(path)}
    assert len(reports)==11
    assert 'clock-partial-report.json' in reports
    validation={'candidate_sha256':audit['candidate_sha256'],'offline_result':'PASS',
        'hardware_result':'NOT_TESTED','reports':reports,'upstream_snapshot_sha256':sha(ROOT/'upstream/SNAPSHOT.json')}
    (release/'validation.json').write_text(json.dumps(validation,indent=2)+'\n')
    checksums=[f'{sha(path)}  {path.name}' for path in sorted(release.iterdir())
               if path.is_file() and path.name!='SHA256SUMS.txt'
               and not(path.name.endswith('-candidate.hex') and path.name!=audit['candidate'])]
    (release/'SHA256SUMS.txt').write_text('\n'.join(checksums)+'\n',encoding='utf-8')
    paths=[ROOT/name for name in ['README.md','THIRD-PARTY.md','LICENSE','ihopebleepd-2IN13-Factory-Preserved.hex','CC2640Backup.bin']]
    for directory in ['firmware','docs','licenses','release','upstream']:
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file()
                     and not (p.parent==release and p.name.endswith('-candidate.hex') and p.name!=audit['candidate']))
    for directory,patterns in [('tools',['*.py','*.mjs','*.html','*.user.js','*.patch','*requirements.txt']),('tests',['*.py','*.mjs','*.txt'])]:
        for pattern in patterns:paths.extend((ROOT/directory).glob(pattern))
    paths.extend(ROOT/'build'/name for name in ['inktag-extension.out','inktag-extension.map','symbols.json'])
    paths=sorted(set(paths))
    target=ROOT/'dist'/('InkTag-CC2640-StellarM3N-v'+audit['version']+'-candidate.zip')
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for path in paths:
            info=zipfile.ZipInfo(path.relative_to(ROOT).as_posix(),date_time=(2026,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            archive.writestr(info,path.read_bytes())
    with zipfile.ZipFile(target) as archive:assert archive.testzip() is None
    (target.parent/'SHA256SUMS.txt').write_text(''.join(f'{sha(path)}  {path.name}\n' for path in sorted(target.parent.glob('*.zip'))),encoding='ascii')
    print(json.dumps({'package':str(target),'files':len(paths),'bytes':target.stat().st_size,
                      'sha256':sha(target),'offline_reports':len(reports),'hardware':'NOT_TESTED'},indent=2))
if __name__=='__main__':main()
