from pathlib import Path
import argparse, hashlib, json, os, subprocess, sys
sys.path.insert(0,str(Path(__file__).resolve().parent/'deps'))
from elftools.elf.elffile import ELFFile
from hex_image import read_hex,write_hex,thumb_bl

ROOT=Path(__file__).resolve().parents[1]
GOLDEN_SHA='f3cf3ff5f23d0be98b13a03964f11f50d90af9d989d289557031b9d8389b60d1'
FACTORY_SHA='795d57f6ee42045283f793512ad34a38ca6b8e8e24959a8a40f866532170c4f8'
CCFG_SHA='523d42b9277c0e7e8ca7c23ea688562c3c9ca04197a33c559f65ab11629bd81b'
HOOKS=[(0xacde,'fcf746fd','ink_factory_bdaddr'),
       (0xae08,'00f0e4fb','ink_register'),(0xb026,'00f0fdfa','ink_notify'),
       (0xb840,'faf70afd','ink_event_pend'),(0xb844,'c007f6d5','ink_epd_hook'),
       (0xbc88,'fdf729fa','ink_pin_open'),(0xbd0c,'fff792ff','ink_refresh_led'),
       (0xbef4,'fff79efe','ink_refresh_led'),(0xbc42,'c84a1368','ink_epd_delay')]

def digest(data):return hashlib.sha256(data).hexdigest()
def run(args):
    result=subprocess.run([str(a) for a in args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    if result.stdout:print(result.stdout)
    if result.returncode:raise SystemExit(result.returncode)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--compiler',default=os.environ.get('TI_ARM_CGT','E:/ti/ti-cgt-arm_18.12.2.LTS'))
    args=parser.parse_args()
    golden=ROOT/'ihopebleepd-2IN13-Factory-Preserved.hex'
    factory=ROOT/'CC2640Backup.bin'
    assert digest(golden.read_bytes())==GOLDEN_SHA,'Wrong golden HEX'
    assert digest(factory.read_bytes())==FACTORY_SHA,'Wrong factory backup'
    original=read_hex(golden)
    assert len(original)==126976
    assert all(original[a]==0 for a in range(0x17000,0x1d000)),'Extension area is not golden zero fill'
    ccfg=bytes(original[a] for a in range(0x1ffa8,0x20000))
    assert digest(ccfg)==CCFG_SHA
    for address,expected,name in HOOKS:
        assert bytes(original[address+i] for i in range(4)).hex()==expected, f'Hook preimage {name}'
    build=ROOT/'build';build.mkdir(exist_ok=True)
    cgt=Path(args.compiler)
    compiler=cgt/'bin/armcl.exe'
    flags=['-mv7M3','--code_state=16','--abi=eabi','--endian=little','--enum_type=int',
           '--c99','--opt_level=2','--opt_for_speed=0','--gen_func_subsections=on',
           '--display_error_number','--diag_warning=225','--include_path='+str(cgt/'include'),'--include_path=firmware',
           '--obj_directory=build']
    run([compiler,*flags,'--compile_only','firmware/inktag_compat.c','firmware/hooks.asm'])
    run([compiler,'-mv7M3','--code_state=16','--abi=eabi','--run_linker',
         '--search_path='+str(cgt/'lib'),'firmware/extension.cmd','build/inktag_compat.obj','build/hooks.obj'])
    extension={}
    with (build/'inktag-extension.out').open('rb') as stream:
        elf=ELFFile(stream)
        symbols={symbol.name:symbol['st_value'] for symbol in elf.get_section_by_name('.symtab').iter_symbols()}
        sections=[]
        for section in elf.iter_sections():
            if not (section['sh_flags'] & 2) or not section['sh_size']:continue
            assert section['sh_type']!='SHT_NOBITS',f'Uninitialized RAM section {section.name}'
            assert not section['sh_flags'] & 1,f'Writable section {section.name}'
            start=section['sh_addr'];data=section.data()
            assert 0x17000<=start<start+len(data)<=0x1d000,(section.name,hex(start))
            assert section.name not in ('.cinit','.pinit','.init_array'), 'Runtime initializer is forbidden'
            sections.append({'name':section.name,'start':hex(start),'size':len(data)})
            for i,value in enumerate(data):
                assert start+i not in extension
                extension[start+i]=value
    assert extension
    safe={a:v for a,v in original.items() if a<0x1d000 or 0x1f000<=a<0x20000}
    rollback=dict(safe)
    safe.update(extension)
    hooks=[]
    for address,expected,name in HOOKS:
        target=symbols[name]
        replacement=bytearray(thumb_bl(address,target))
        if name=='ink_epd_delay':replacement[3]&=~0x40
        replacement=bytes(replacement)
        safe.update({address+i:v for i,v in enumerate(replacement)})
        hooks.append({'address':hex(address),'symbol':name,'target':hex(target),
                      'before':expected,'after':replacement.hex()})
    assert all(not 0x1d000<=a<0x1f000 for a in safe)
    assert bytes(safe[a] for a in range(0x1ffa8,0x20000))==ccfg
    permitted=set(extension)|{a+i for a,_,_ in HOOKS for i in range(4)}
    changed={a for a in safe if safe[a]!=original[a]}
    assert changed<=permitted,'Unexpected modification to original machine code'
    release=ROOT/'release';release.mkdir(exist_ok=True)
    candidate=release/'InkTag-CC2640-StellarM3N-v0.1.10-candidate.hex'
    rollback_path=release/'ihopebleepd-2IN13-rollback-preserve-NV.hex'
    write_hex(candidate,safe);write_hex(rollback_path,rollback)
    assert read_hex(candidate)==safe
    all_symbols={n:hex(a) for n,a in symbols.items() if n in ['ink_register','ink_notify','ink_dispatch','ink_event_pend','ink_epd_hook','ink_factory_bdaddr','ink_pin_open','ink_refresh_led','read_attribute','write_attribute','render_page','ink_epd_delay','ink_nfc_irq','nfc_service','nfc_apdu','nfc_frame']}
    report={'status':'candidate-not-hardware-verified','baseline_sha256':GOLDEN_SHA,
      'factory_backup_sha256':FACTORY_SHA,'ccfg_sha256':CCFG_SHA,'compiler':str(compiler),
      'candidate':candidate.name,'candidate_sha256':digest(candidate.read_bytes()),
      'rollback':rollback_path.name,'rollback_sha256':digest(rollback_path.read_bytes()),
      'version':'0.1.10','default_transform':11,'device_name_format':'InkTag_XXXX',
      'ble_address_source':'FCFG1 MAC_BLE at 0x500012e8; read per device at runtime',
      'rgb_dio':{'red':1,'green':14,'blue':0,'active_low':True},
      'telemetry':{'source':'CC26x0r2 BATMON VDDS and calibrated die temperature','voltage_range_mv':[1800,3800],'temperature_range_c':[-40,85],'battery_percent':'unknown; voltage bands only'},
      'native_pages':{'default_mode':'clock','default_week_start':'Monday; SET_TIME may select Sunday','canvas':[212,104],'clock_refresh':'experimental continuous differential minute ticks after initial full baseline; no count-triggered full; full-only fallback','calendar_refresh':'hour and date changes','lunar_table':'ICU 77.1; lunar years 1969..2106','framebuffer':False,'font':'OFL-1.1 Chinese bitmap subset; AGPL native ASCII strokes'},
      'experimental_clock_partial':{'implementation':'EXPERIMENTAL_CLOCK_DIFFERENTIAL','hardware_validation':'NOT_TESTED','default_enabled':True,'default_partial_limit':0,'continuous_limit_value':0,'counter_saturates_at':255,'count_triggered_full_refresh':False,'maintenance_limits':[0,1,5],'full_ram_reseed_after_power_cycle':True,'retains_controller_ram':False,'automatic_vdds_floor_mv':2500,'partial_die_temperature_gate_c':[15,35],'busy_delay_budget_ms':10000,'fault_latched_until_mcu_reset':True,'lut_bytes':70,'waveform_source':'pinned golden BW ROM at 0x1459c; paired TP[0B] 3 to 6 and TP[2B] 12 to 15 relative to v0.1.8; source codes and active draw timings unchanged','waveform_revision':4,'erase_precondition_timing_byte_index':36,'erase_precondition_timing_before':3,'erase_precondition_timing_after':6,'erase_timing_byte_index':46,'erase_timing_before':12,'erase_timing_after':15,'nominal_erase_code_duration_difference':'unchanged from v0.1.8; not proof of electrical charge balance','prior_waveform_hardware_observation':'v0.1.9 user photo after automatic 21:09 to 21:10 retains faint old-stroke residue; no physical erase-halo test yet','erase_halo_radius_pixels':1,'erase_halo_excludes_target_black':True,'old_plane_role':'synthetic previous-time plus adjacent-white erase reference','waveform_changed_from_v019':False,'display_sync_coalescing_seconds':2,'busy_admission':'GET_STATUS replies during refresh; SET_TIME/profile/mode/action/image-begin return not-queued BUSY','energy_savings':'NOT_MEASURED'},
      'nfc':{'chip':'FM11NC08S','spi_mode':1,'ssn':4,'mosi':5,'sclk':6,'miso':16,'irq_n':13,
        'power':{'vcc':'3 V continuous, user confirmed','vout':'CC2640R2F PIN22 VDDS3, user confirmed','regulator_and_energy_configuration':'preserved'},
        'implemented':'UID, Type4 ISO-DEP I/R blocks, NDEF RAM read/write, IRQ dispatch and IKNC1 command subset',
        'rf_configuration':'RF EEPROM 0x3a0,0x3b0,0x3b4 only, on explicit SET_NFC_NDEF; first capture original RF bytes in RAM',
        'ndef_persistence':'RAM only; default HTTPS WebUI URI after MCU reset',
        'not_implemented':'batteryless/passive power qualification, field-level detector, shutdown wake, image-slot commands'},
      'included_ranges':['0x00000-0x1cfff','0x1f000-0x1ffff'],
      'excluded_ranges':['0x1d000-0x1dfff factory','0x1e000-0x1efff runtime SNV'],
      'extension_bytes':len(extension),'extension_end':hex(max(extension)+1),
      'changed_original_bytes':len(changed-set(extension)),
      'extension_sections':sections,'hooks':hooks,'symbols':all_symbols,
      'source_sha256':{str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in sorted((ROOT/'firmware').iterdir()) if p.is_file()}}
    (release/'audit.json').write_text(json.dumps(report,indent=2)+'\n')
    (build/'symbols.json').write_text(json.dumps(symbols,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
