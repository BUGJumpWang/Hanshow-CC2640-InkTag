--entry_point=ink_register
--rom_model
--unused_section_elimination=on
--retain=ink_register
--retain=ink_epd_hook
--retain=ink_event_pend
--retain=ink_notify
--retain=ink_factory_bdaddr
--retain=ink_pin_open
--retain=ink_refresh_led
--retain=ink_epd_delay
--retain=ink_battery_millivolts
--retain=ink_calendar_fields
--retain=ink_lunar_from_day
--map_file=build/inktag-extension.map
--output_file=build/inktag-extension.out
--library=rtsv7M3_T_le_eabi.lib
golden_epd_wait = 0xb837;
MEMORY { EXTENSION (RX) : origin = 0x17000, length = 0x6000 }
SECTIONS {
 .text : {} > EXTENSION
 .const : {} > EXTENSION
 .rodata : {} > EXTENSION
 .cinit : {} > EXTENSION
 .pinit : {} > EXTENSION
 .init_array : {} > EXTENSION
 .ARM.exidx : {} > EXTENSION
 .ARM.extab : {} > EXTENSION
}
