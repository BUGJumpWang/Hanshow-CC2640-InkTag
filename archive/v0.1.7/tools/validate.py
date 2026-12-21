from pathlib import Path
import argparse, os, shutil, subprocess, sys
ROOT=Path(__file__).resolve().parents[1]
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--node',default=os.environ.get('INKTAG_NODE') or shutil.which('node') or 'E:/nodejs/node.exe')
    args=parser.parse_args()
    commands=[
        [sys.executable,'tests/image_audit.py'],
        [sys.executable,'tests/ble_startup_regression.py'],
        [sys.executable,'tests/firmware_emulation.py'],
        [sys.executable,'tests/hardware_features.py'],
        [sys.executable,'tests/native_pages.py'],
        [sys.executable,'tests/clock_partial.py'],
        [sys.executable,'tests/nfc_type4.py'],
        [sys.executable,'tools/prepare_frontend_tests.py'],
        [args.node,'--experimental-strip-types','tests/webui_contract.mjs'],
        [sys.executable,'tests/webui_image_emulation.py'],
        [args.node,'--experimental-strip-types','tests/webui_client_integration.mjs'],
        [sys.executable,'tests/golden_epd_path.py'],
    ]
    for command in commands:
        print('RUN '+' '.join(command),flush=True)
        subprocess.run(command,cwd=ROOT,check=True)
    print('All offline checks passed. Physical BLE/EPD/programmer verification remains pending.')
if __name__=='__main__':main()
