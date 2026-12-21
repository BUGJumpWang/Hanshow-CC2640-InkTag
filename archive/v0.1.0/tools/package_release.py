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
        'note':'Local checkout contains BUG-Tags changes; only dithering.js copied for comparison'}},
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
        reports[path.name]={'result':'PASS','sha256':sha(path)}
    assert len(reports)==6
    validation={'candidate_sha256':audit['candidate_sha256'],'offline_result':'PASS',
        'hardware_result':'NOT_TESTED','reports':reports,'upstream_snapshot_sha256':sha(ROOT/'upstream/SNAPSHOT.json')}
    (release/'validation.json').write_text(json.dumps(validation,indent=2)+'\n')
    checksums=[f'{sha(path)}  {path.name}' for path in sorted(release.iterdir()) if path.is_file() and path.name!='SHA256SUMS.txt']
    (release/'SHA256SUMS.txt').write_text('\n'.join(checksums)+'\n',encoding='utf-8')
    paths=[ROOT/name for name in ['README.md','THIRD-PARTY.md','LICENSE','ihopebleepd-2IN13-Factory-Preserved.hex','CC2640Backup.bin']]
    for directory in ['firmware','docs','licenses','release','upstream']:
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file())
    for directory,patterns in [('tools',['*.py','requirements.txt']),('tests',['*.py','*.mjs','*.txt'])]:
        for pattern in patterns:paths.extend((ROOT/directory).glob(pattern))
    paths.extend(ROOT/'build'/name for name in ['inktag-extension.out','inktag-extension.map'])
    paths=sorted(set(paths))
    target=ROOT/'dist/InkTag-CC2640-StellarM3N-v0.1.0-candidate.zip'
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for path in paths:
            info=zipfile.ZipInfo(path.relative_to(ROOT).as_posix(),date_time=(2026,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            archive.writestr(info,path.read_bytes())
    with zipfile.ZipFile(target) as archive:assert archive.testzip() is None
    (target.parent/'SHA256SUMS.txt').write_text(f'{sha(target)}  {target.name}\n',encoding='ascii')
    print(json.dumps({'package':str(target),'files':len(paths),'bytes':target.stat().st_size,
                      'sha256':sha(target),'offline_reports':len(reports),'hardware':'NOT_TESTED'},indent=2))
if __name__=='__main__':main()
