# Helix K-7 — Troubleshooting Guide

The K-7 is a long-range inspection drone: 42 km range, 6.2 kg payload, 74 minute flight time,
IP54, operating range −20 °C to +50 °C. It requires an `HX-GCS` ground control station.

## Error codes

| Code | Meaning | First action |
|------|---------|--------------|
| `E-101` | GPS lock not acquired | Move away from structures, wait 90 s for cold start |
| `E-204` | Battery cell imbalance | Ground the unit. Do not fly. Warranty claim if within 12 months |
| `E-207` | Battery temperature out of range | Let the pack reach 10–35 °C before charging |
| `E-311` | Radio link lost | Check the 2.4/5.8 GHz antenna orientation; control range is 12 km |
| `E-402` | Thermal module `HX-THERM-2` not detected | Reseat the payload connector, then reboot the GCS |
| `E-509` | Firmware signature invalid | Reflash signed firmware. Community builds void the warranty |

`E-204` is the one code support must never talk a customer past. A cell imbalance on a 388 Wh
pack is a fire risk — ground the unit, open a warranty claim, do not suggest another flight.

## Range is lower than expected

Rated 42 km assumes a single battery, no wind, no optional payload. Fitting the `HX-LIDAR-1`
LiDAR pod adds 0.9 kg and reduces range to **34 km**. Headwind above 15 km/h can cost another
20%. A customer reporting "only 30 km" with a LiDAR pod fitted is seeing normal behaviour.

## Swarm / formation flight

The K-7 does **not** support swarm or formation flight in firmware 3.x, and no 3.x release will
add it. It is planned for the K-8 platform. Do not describe this as "coming soon" for the K-7.

## Escalation

Escalate to a human engineer immediately for: any report of fire, smoke or swelling; any injury;
any incident involving a third party or property damage; any request for flight-log data by a
regulator or insurer. These are never handled by automated support.
