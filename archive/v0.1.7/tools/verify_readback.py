from pathlib import Path
import argparse, hashlib, json, sys
from hex_image import read_hex
ROOT=Path(__file__).resolve().parents[1]

def verify(image,readback,before=None):
    if len(readback)!=0x20000:raise ValueError('Readback must contain all 128 KiB, starting at flash address 0')
    mismatches=[address for address,value in image.items() if readback[address]!=value]
    report={'result':'FAIL' if mismatches else 'PASS','checked_flash_bytes':len(image),
            'mismatch_count':len(mismatches),'first_mismatches':[hex(a) for a in mismatches[:16]],
            'ccfg_sha256':hashlib.sha256(readback[0x1ffa8:]).hexdigest()}
    if before is not None:
        if len(before)!=len(readback):raise ValueError('Pre-flash backup must also contain all 128 KiB')
        for name,start,end in [('factory',0x1d000,0x1e000),('snv',0x1e000,0x1f000)]:
            count=sum(a!=b for a,b in zip(before[start:end],readback[start:end]))
            report[name+'_changed_bytes']=count
            if name=='factory' and count:report['result']='FAIL'
        report['snv_note']='An unchanged SNV is expected immediately after programming without running the app; runtime BLE may legitimately change it.'
    return report

def main():
    parser=argparse.ArgumentParser(description='Read-only validation of a programmer-exported 128 KiB flash binary.')
    parser.add_argument('readback',type=Path)
    parser.add_argument('--image',type=Path,help='HEX to check; defaults to the candidate named in release/audit.json')
    parser.add_argument('--before',type=Path,help='Optional complete pre-flash backup from this tag')
    args=parser.parse_args()
    image=args.image or ROOT/'release'/json.loads((ROOT/'release/audit.json').read_text())['candidate']
    result=verify(read_hex(image),args.readback.read_bytes(),args.before.read_bytes() if args.before else None)
    print(json.dumps(result,indent=2))
    return 0 if result['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
