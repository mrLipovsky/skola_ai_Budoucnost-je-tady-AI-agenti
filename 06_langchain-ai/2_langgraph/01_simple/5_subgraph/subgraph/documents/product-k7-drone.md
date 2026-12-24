# Helix K-7 — Product Specification

The **Helix K-7** is Helix Robotics' flagship long-range inspection drone (program codename
"Peregrine"). It is designed for beyond-visual-line-of-sight inspection of power lines,
pipelines, and large farms.

## Key specifications

| Spec | Value |
|------|-------|
| Maximum flight range | **42 km** (single battery, no wind) |
| Maximum payload | **6.2 kg** |
| Maximum flight time | **74 minutes** |
| Top speed | **92 km/h** |
| Cruise speed | 58 km/h |
| Ingress protection | **IP54** |
| Operating temperature | -20 °C to +50 °C |
| Battery | HX-BAT-9 swappable, 388 Wh |
| Weight (without payload) | 3.4 kg |
| Wingspan | 1.28 m |
| List price (partner) | **$18,400 USD** |

## Sensors and modules
- Default: 48 MP RGB camera + thermal module (HX-THERM-2).
- Optional: LiDAR pod (**HX-LIDAR-1**), adds 0.9 kg to payload and reduces range to 34 km.
- Radio link: encrypted 2.4/5.8 GHz, control range up to 12 km.

## Notes
The K-7 does **not** support swarm/formation flight in firmware 3.x; that feature is planned for
the K-8 platform. The K-7 requires a Helix HX-GCS ground control station to operate.
