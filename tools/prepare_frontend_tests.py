from pathlib import Path
import re
ROOT=Path(__file__).resolve().parents[1]
src=ROOT/'upstream/ink-tag/packages/inktag-client-core/src'
dst=ROOT/'build/frontend-core'
for relative in ['image.ts','image-processing.ts','screen.ts','decoders.ts','generated/commands-v2.ts','generated/release-v1.ts']:
    text=(src/relative).read_text(encoding='utf-8')
    text=re.sub(r"(from\s+['\"])(\.[^'\"]+)(['\"])",lambda m:m[1]+m[2]+'.ts'+m[3],text)
    target=dst/relative;target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(text,encoding='utf-8')
webui=ROOT/'build/frontend-webui'
webui.mkdir(exist_ok=True)
for relative in ['screen.ts','deviceSettings.ts','nfcCommand.ts','testOperations.ts','bluetoothDiscovery.ts']:
    text=(ROOT/'upstream/ink-tag/webui/src/protocol'/relative).read_text(encoding='utf-8')
    text=text.replace('../../../packages/inktag-client-core/src/','../frontend-core/')
    text=re.sub(r"(from\s+['\"])(\.[^'\"]+)(['\"])",lambda m:m[1]+m[2]+'.ts'+m[3],text)
    (webui/relative).write_text(text,encoding='utf-8')
temperature=(ROOT/'upstream/ink-tag/webui/src/protocol/temperatureSources.ts').read_text(encoding='utf-8')
temperature=temperature.replace("import { canonicalBoardId } from './boards'","const canonicalBoardId=(id:string)=>id")
(webui/'temperatureSources.ts').write_text(temperature,encoding='utf-8')
(webui/'generatedCommandsV2.ts').write_text("export * from '../frontend-core/generated/commands-v2.ts'\n")
methods=['writePacket','nextV2Transaction','requestV2','requestV2OnWire','initializeV2Core',
 'readV2CoreDetails','initializeV2Details','applyV2Status','requestTelemetry',
 'waitForTimeWriteReady','syncTime','getDisplaySettings','waitForV2Completion','runV2DisplayWork',
 'writeV2TransferChunk','commitV2Transfer','handleV2Notification',
 'assertTestConnection','listTests','requireTest','testLed','locateDevice','stopLocateDevice',
 'setLedSettings','requestNfcStatus','writeNfcWebLink']
client=(ROOT/'upstream/ink-tag/webui/src/protocol/client.ts').read_text(encoding='utf-8')
result=(ROOT/'tests/frontend_harness_prelude.txt').read_text(encoding='utf-8')
boards=(ROOT/'upstream/ink-tag/webui/src/protocol/boards.ts').read_text(encoding='utf-8')
resolver=re.search(r'export function resolveBoardLedCapability\([^}]+}',boards)
assert resolver
result=result.replace('const resolveBoardLedCapability=()=> \'none\'',resolver[0].replace('export ',''))
for name in methods:
    pattern=r'^  (?:private )?(?:async )?'+name+r'\([\s\S]*?^  }\n'
    matches=list(re.finditer(pattern,client,re.MULTILINE))
    assert len(matches)==1,(name,len(matches))
    result+=matches[0].group()+'\n'
result+='}\n'
(webui/'extracted-client.ts').write_text(result,encoding='utf-8')
print(f'Copied actual InkTag encoders/decoders and extracted {len(methods)} client methods verbatim; import suffixes adapted for Node.js.')
