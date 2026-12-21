; SPDX-License-Identifier: AGPL-3.0-only
    .thumb
    .sect ".text:ink_epd_hook"
    .global ink_epd_hook
    .ref ink_dispatch
    .ref golden_epd_wait
    .thumbfunc ink_epd_hook
ink_epd_hook:
    PUSH {r4,lr}
    BL ink_dispatch
    POP {r4,lr}
    CMP r0,#0
    BEQ ink_epd_handled
    BX lr
ink_epd_handled:
    B.W golden_epd_wait

    .sect ".text:ink_irq_lock"
    .global ink_irq_lock
    .thumbfunc ink_irq_lock
ink_irq_lock:
    MRS r0,PRIMASK
    CPSID i
    BX lr

    .sect ".text:ink_irq_unlock"
    .global ink_irq_unlock
    .thumbfunc ink_irq_unlock
ink_irq_unlock:
    MSR PRIMASK,r0
    BX lr
