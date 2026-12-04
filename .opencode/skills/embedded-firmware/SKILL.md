---
name: Embedded Firmware
description: Build, test and document embedded software with traceable hardware pin and protocol contracts
---

Read the approved electrical interface revision first. Define target MCU, pin mapping, voltage assumptions, safe startup/fail states, timing, protocol framing and error handling. Keep firmware source, toolchain lock information and unit tests in the firmware-owned directory. Use deterministic builds/tests when available and record exact command, version, pass/fail output; a host-side test is not a hardware-in-loop test. Require explicit human approval before flashing or deployment. Handoff with `engineering-handoff`.
