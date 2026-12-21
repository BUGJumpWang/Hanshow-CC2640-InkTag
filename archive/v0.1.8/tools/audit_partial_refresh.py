# SPDX-License-Identifier: AGPL-3.0-only
"""Offline clock/driver assessment, not an implementation of panel partial refresh."""
from pathlib import Path
import argparse, datetime, hashlib, json, struct, subprocess, sys, time
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from firmware_emulation import Tag as RuntimeTag, SCRATCH
from hex_image import read_hex
BASELINE_ROOT = ROOT
BASELINE_FIRMWARE = None

class Tag(RuntimeTag):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, firmware=BASELINE_FIRMWARE, **kwargs)

CANDIDATE_SHA = '1c5d267b557f92f3fba1b98c1087cfcff1c29ee2c14a10dc7d6aad186862b537'
GOLDEN_SHA = 'f3cf3ff5f23d0be98b13a03964f11f50d90af9d989d289557031b9d8389b60d1'
CLOCK = (58, 31, 158, 74)
MINUTES = (114, 31, 158, 74)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def protected_files():
    files = list((ROOT / 'firmware').iterdir())
    files += list((ROOT / 'release').glob('*'))
    files += list((ROOT / 'dist').glob('*'))
    return {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(files) if p.is_file()}

class TraceTag(Tag):
    def __init__(self):
        self.trace_on = False
        self.packets = []
        super().__init__()
        self.raw_hardware = True
        self.trace_on = True

    def api(self, uc, address, size, user):
        if self.trace_on and address == 0xbc54:
            value = self.arg(0) & 255
            if not self.gpio.get(11, 1):
                self.packets.append([value, bytearray()])
            else:
                assert self.packets, 'Data without an SPI command'
                self.packets[-1][1].append(value)
            self.ret()
            return
        return super().api(uc, address, size, user)

def packet_summary(packets):
    return [{'command': f'0x{command:02x}', 'bytes': len(data),
             'data': data.hex() if len(data) <= 16 else None,
             'sha256': hashlib.sha256(data).hexdigest()}
            for command, data in packets]

def trace_driver():
    tag = TraceTag()
    start_sleep = len(tag.task_sleeps)
    tag.call(0xbf3d, [2])
    assert (0x22, b'\xb1') in [(c, bytes(d)) for c, d in tag.packets]
    assert not any(c == 0x32 for c, d in tag.packets)
    init = packet_summary(tag.packets)
    tag.packets.clear()
    tag.call(0xbf31)
    assert [(c, bytes(d)) for c, d in tag.packets] == [
        (0x22, b'\xc7'), (0x20, b''), (0x22, b'\xc3'),
        (0x20, b''), (0x10, b'\x01')]
    assert tag.gpio[20] == 1, 'Original panel power-off path was not reached'
    display = packet_summary(tag.packets)
    tick_us = tag.read32(0x16b60)
    fixed_delay_us = sum(tag.task_sleeps[start_sleep:]) * tick_us
    tag.packets.clear()
    tag.call(0xbf3d, [1])
    luts = [bytes(d) for c, d in tag.packets if c == 0x32]
    assert len(luts) == 1 and len(luts[0]) == 70
    lut = luts[0]
    assert lut[:7] == lut[14:21] and lut[7:14] == lut[21:28]
    assert any(lut[:7]) and any(lut[21:28]), 'Reassess unchanged-pixel waveforms'
    golden = (ROOT / 'upstream/ihope-golden.bin').read_bytes()
    assert lut == golden[0x1459c:0x1459c + 70]
    return {'bwr_init': init, 'display_and_power_off': display,
            'panel_power_dio': 20, 'panel_power_off_level': 1,
            'fixed_requested_delay_ms_with_busy_always_idle': fixed_delay_us / 1000,
            'fixed_delay_is_not_a_refresh_time_measurement': True,
            'bw_lut': {'bytes': len(lut), 'sha256': hashlib.sha256(lut).hexdigest(),
                       'lut0_equals_lut2': True, 'lut1_equals_lut3': True,
                       'unchanged_bb_ww_entries_are_nonzero': True,
                       'is_a_proven_partial_waveform': False}}

def stamp(text):
    zone = datetime.timezone(datetime.timedelta(hours=8))
    return int(datetime.datetime.fromisoformat(text).replace(tzinfo=zone).timestamp())

def inside(rect, x, y):
    return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]

def bounds(points):
    if not points:
        return None
    return [min(x for x, y in points), min(y for x, y in points),
            max(x for x, y in points) + 1, max(y for x, y in points) + 1]

def differences(old, new, plane):
    return [(x, y) for x in range(212) for y in range(104)
            if (old[plane][x * 13 + y // 8] ^ new[plane][x * 13 + y // 8]) & (128 >> (y & 7))]

def window(rect):
    x0, y0, x1, y1 = rect
    return {'logical_box_exclusive': list(rect), 'transform': 11,
            'stream_row_start': x0, 'stream_row_end_exclusive': x1,
            'stream_byte_start': y0 // 8, 'stream_byte_end_exclusive': (y1 + 7) // 8,
            'bytes_per_plane': (x1 - x0) * ((y1 + 7) // 8 - y0 // 8)}

def reconstruct(old, new, rect):
    w = window(rect)
    result = bytearray(old)
    for row in range(w['stream_row_start'], w['stream_row_end_exclusive']):
        first = row * 13 + w['stream_byte_start']
        end = row * 13 + w['stream_byte_end_exclusive']
        result[first:end] = new[first:end]
    return bytes(result)

def assess_pixels():
    tag = Tag()
    snapshots = {}
    def snapshot(text, bat=768, temp=24):
        key = (text, bat, temp)
        if key not in snapshots:
            tag.write32(0x40092008, 0)
            tag.write32(0x40095028, bat)
            tag.write32(0x40095030, (temp * 256) & 0x1ffff)
            assert tag.request(6, struct.pack('<IhB', stamp(text), 480, 1))[0][2] == 0
            live = dict(tag.live_allocations)
            tag.call('render_page', [tag.state])
            assert tag.live_allocations == live
            assert all(len(tag.panel[p]) == 2756 for p in (0, 1))
            snapshots[key] = tuple(bytes(tag.panel[p]) for p in (0, 1))
        return snapshots[key]
    cases = [
        ('minute', '2026-09-20T14:28:00', '2026-09-20T14:29:00', MINUTES),
        ('hour_09_to_10', '2026-09-20T09:59:00', '2026-09-20T10:00:00', CLOCK),
        ('hour_19_to_20', '2026-09-20T19:59:00', '2026-09-20T20:00:00', CLOCK),
        ('last_minute_same_day', '2026-09-20T23:58:00', '2026-09-20T23:59:00', MINUTES),
        ('midnight', '2026-09-20T23:59:00', '2026-09-21T00:00:00', None),
    ]
    report = []
    for name, first, last, rect in cases:
        old, new = snapshot(first), snapshot(last)
        changed = differences(old, new, 0)
        red = differences(old, new, 1)
        assert changed
        if rect:
            assert not red and all(inside(rect, x, y) for x, y in changed)
            assert reconstruct(old[0], new[0], rect) == new[0]
        else:
            assert red and any(not inside(CLOCK, x, y) for x, y in changed + red)
        report.append({'case': name, 'black_changed_pixels': len(changed),
                       'red_changed_pixels': len(red), 'black_dirty_box_exclusive': bounds(changed),
                       'time_only_patch_sufficient_in_digital_model': rect is not None})
    base = snapshot('2026-09-20T14:28:00')
    for name, bat, temp in [('die_temperature_change', 768, 25), ('critical_voltage_icon', 512, 24)]:
        new = snapshot('2026-09-20T14:28:00', bat, temp)
        changed = differences(base, new, 0) + differences(base, new, 1)
        assert changed and any(not inside(CLOCK, x, y) for x, y in changed)
        report.append({'case': name, 'changed_pixels': len(changed),
                       'requires_an_additional_window_or_full_refresh': True})
    for tx, ty in [(24, 58), (79, 157), (24, 114), (79, 157)]:
        tag.call('inverse_coordinate', [tag.state, tx, ty, SCRATCH, SCRATCH + 4])
        assert (tag.read32(SCRATCH), tag.read32(SCRATCH + 4)) == (ty, tx)
    tag.call('ink_event_pend', [0x200009dc, 0, 1, 0xffffffff])
    assert tag.wait_timeout == 100000 and tag.wait_mask == 3
    tick_us = tag.read32(0x16b60)
    return {'compiled_arm_snapshots': len(snapshots), 'cases': report,
            'clock_pend_timeout_ticks': tag.wait_timeout, 'golden_tick_us': tick_us,
            'clock_pend_timeout_ms': tag.wait_timeout * tick_us / 1000,
            'minute_window': window(MINUTES), 'clock_window': window(CLOCK),
            'full_two_plane_bytes': 5512,
            'memory_during_render': 'No additional persistent allocation observed in modeled calls',
            'limitation': 'These checks cover digital pixels and stream addresses only. They do not model pigment movement, charge balance, red preservation, gate scan behavior or energy.'}

def layout_probe(compiler):
    cgt = Path(compiler)
    executable = cgt / 'bin/armcl.exe'
    build = ROOT / 'build/partial-research'
    build.mkdir(parents=True, exist_ok=True)
    prefix = (BASELINE_ROOT / 'firmware/inktag_compat.c').read_text(encoding='utf-8').split('static const uint8_t service_uuid')[0]
    source = build / 'layout_probe.c'
    source.write_text(prefix + '\ntypedef struct { InkState core; uint8_t baseline_valid, partial_count; } PartialLayout;\n'
        'typedef char proposed_metadata_must_fit[(sizeof(PartialLayout)<=728u)?1:-1];\n'
        'const uint32_t ink_partial_layout[2] = { sizeof(InkState), sizeof(PartialLayout) };\n', encoding='utf-8')
    command = [str(executable), '-mv7M3', '--code_state=16', '--abi=eabi', '--endian=little',
               '--enum_type=int', '--c99', '--opt_level=2', '--include_path=' + str(cgt / 'include'),
               '--include_path=' + str(BASELINE_ROOT / 'firmware'), '--obj_directory=build/partial-research', '--compile_only',
               'build/partial-research/layout_probe.c']
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert result.returncode == 0, result.stdout
    from elftools.elf.elffile import ELFFile
    with (build / 'layout_probe.obj').open('rb') as stream:
        elf = ELFFile(stream)
        symbol = elf.get_section_by_name('.symtab').get_symbol_by_name('ink_partial_layout')[0]
        section = elf.get_section(symbol['st_shndx'])
        offset = symbol['st_value'] - section['sh_addr']
        core, proposed = struct.unpack_from('<II', section.data(), offset)
    assert core == 720 and proposed <= 728
    return {'result': 'PASS_LAYOUT_ONLY', 'current_core_bytes': core,
            'core_with_wrapped_two_flag_metadata_bytes': proposed, 'legacy_budget_bytes': 728,
            'not_a_complete_partial_refresh_state_or_code_size_proof': True,
            'compiler': str(executable), 'object_sha256': sha(build / 'layout_probe.obj')}

def main():
    global BASELINE_ROOT, BASELINE_FIRMWARE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-root', type=Path, default=ROOT/'archive/v0.1.5', help='Pinned v0.1.5 archive; this is the historical assessment, not the new implementation test')
    parser.add_argument('--report', type=Path, help='Write an assessment JSON outside the firmware/release package')
    parser.add_argument('--compiler', help='Optional TI ARM CGT directory for a separate metadata layout probe')
    args = parser.parse_args()
    if args.report:
        resolved = args.report.resolve()
        assert resolved.suffix.lower() == '.json'
        assert not any(root == resolved or root in resolved.parents for root in [ROOT/'firmware', ROOT/'release', ROOT/'dist', ROOT/'upstream'])
    started = time.monotonic()
    before = protected_files()
    BASELINE_ROOT = args.baseline_root.resolve()
    audit = json.loads((BASELINE_ROOT / 'release/audit.json').read_text())
    assert audit['candidate_sha256'] == CANDIDATE_SHA
    assert sha(BASELINE_ROOT / 'release' / audit['candidate']) == CANDIDATE_SHA
    symbols = json.loads((BASELINE_ROOT / 'build/symbols.json').read_text())
    BASELINE_FIRMWARE = (audit, read_hex(BASELINE_ROOT / 'release' / audit['candidate']), symbols)
    assert sha(ROOT / 'ihopebleepd-2IN13-Factory-Preserved.hex') == GOLDEN_SHA
    for path, expected in audit['source_sha256'].items():
        assert sha(BASELINE_ROOT / path) == expected, path
    driver = trace_driver()
    print('PASS original driver SPI command/data trace', flush=True)
    pixels = assess_pixels()
    print('PASS compiled clock digit windows and required full-refresh transitions', flush=True)
    layout = layout_probe(args.compiler) if args.compiler else {'result': 'NOT_RUN'}
    assert protected_files() == before, 'Firmware or release content changed during assessment'
    report = {'result': 'PASS_OFFLINE_ASSESSMENT', 'partial_refresh_implementation': 'NOT_IMPLEMENTED',
              'hardware_validation': 'NOT_TESTED', 'candidate_sha256': CANDIDATE_SHA,
              'baseline_version': '0.1.5', 'baseline_root': str(BASELINE_ROOT),
              'implementation_status_scope': 'Historical baseline only; v0.1.6 experimental implementation has a separate release/clock-partial-report.json',
              'driver': driver, 'pixels': pixels, 'metadata_layout_probe': layout,
              'firmware_and_release_unchanged': True, 'writes_to_device': False,
              'panel_controller_identity': '70-byte observed LUT ABI; physical SSD part/revision not independently identified',
              'critical_unproven_items': ['correct partial LUT for this panel and temperature',
                  'whether a RAM write window also restricts physical drive',
                  'old/new RAM reconstruction after panel power-off',
                  'red pigment preservation and charge balance',
                  'busy duration, whole-board energy and repeated-update lifetime'],
              'elapsed_seconds': round(time.monotonic() - started, 3)}
    text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding='utf-8')
    print(text)

if __name__ == '__main__':
    main()
