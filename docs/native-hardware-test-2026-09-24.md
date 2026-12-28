# Native Shine receiver hardware test — 24 September 2026

HA Growatt 0.7.0 received live uploads from a MIN 2500TL-XH and a
MIC 2000TL-X in a test Home Assistant instance. Each inverter uses a Growatt
ShineWiFi-X datalogger. The recorded inverter firmware is AL1.0 for the MIN
and GH1.0 for the MIC; datalogger firmware has not been confirmed.

Both loggers kept their existing destination. For this test, a temporary TCP
relay passed those same connections to the test instance. The relay did not
decode or alter the traffic. This tested the native receiver with physical
logger traffic without changing either logger's settings. It did not test a
permanent logger installation without the temporary relay.

The test instance created a receiver device and two inverter devices: 73
entities in all, with 33 on each inverter. Both inverter devices showed
**Connected** and fresh power, voltage, current and energy values. Across the
session the receiver recorded 26 decoded readings, zero failed measurements,
zero incomplete fields and zero output failures. Its four packet warnings
were separate from measurement failures.

To check cloud fallback, outbound TCP from the test instance to the resolved Growatt cloud
endpoint on port 5279 was blocked for two minutes. Home Assistant logged a
local-answer fallback for both datalogger sessions. Both inverter devices
remained connected and received new measurements during the block. The block
was removed automatically; both cloud sessions re-established, and a packet
check saw a reply from Growatt on each connection. No inverter setting was
written. We did not check the Growatt portal's presentation of data during
the outage.

The relay was removed after the test. This was a receiver and forwarding
qualification, not a direct Modbus or battery-control test. Neither logger
accepted a TCP connection on the usual Modbus port 502, so there is still no
confirmed direct Modbus endpoint for this hardware.
