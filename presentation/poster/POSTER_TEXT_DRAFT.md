# IVFlow final BTP poster: text draft (v2, for review)

Format: A1 landscape (841 × 594 mm), same as last year. Three columns, teal section bars,
IIIT-D logo top left, CIPD logo top right. Deliverables: an editable PPTX at A1 size and a
print-ready PDF.

Decisions so far (2026-12-08): title A; the upgraded repo PCB (46 × 41.5 mm); no load cell
on the new device; the air-bubble sensor stays a concept only; the servo clamp and the
dashboard count as previous work plus future work; hospitals named; prototype photos plus a v2
render; a simulation screenshot with a QR code.

---

## Header

**IVFlow: Smart IV Monitoring and Automatic Flow Control, from Proof-of-Concept to a Compact, Field-Informed Device**

Balvinder Kumar, Karanpreet Singh, Dr. Anuj Grover
balvinder23166@iiitd.ac.in, karanpreet23274@iiitd.ac.in, anuj@iiitd.ac.in

---

## Column 1

### Introduction
Most wards in India still use gravity IV sets set by hand with a roller clamp. The flow drifts
when the bottle height changes, the patient moves or the tube bends, and a nurse looking after
many patients can only check each set now and then. Infusion pumps solve this but are costly
and found mostly in ICUs. **IVFlow** is a low-cost add-on for a standard drip chamber: it
counts drops optically, shows the flow rate and raises alarms. Last semester it also corrected
the flow with a motorised clamp.

**This semester's question:** *"Does it work?"* became *"Is it practical?"*

### Where we started (previous semester, 8 credits)
- LED–LDR drop counting → drops/min and mL/h
- Servo pinch clamp with closed-loop correction
- Load cell for the fluid level; alerts for an empty bottle and abnormal flow
- 20×4 LCD and a Wi-Fi web dashboard

**What held it back:** two separate boxes joined by loose wires, a 6.8 × 7.0 cm board,
sensor alignment that depended on how the clip was fitted, a lab-experiment look, and no
input from users yet.
*[Photo: last semester's prototype]*

### Field exploration
We visited **about five hospitals and clinics in Delhi**, including **Apollo Hospital, Max
Hospital and Sanjay Gandhi Hospital**, watched how IV sets are used and spoke informally with
staff.

| What we heard | What we changed |
|---|---|
| Must be quick to fit and remove | Hinged door; the chamber drops into a moulded holder |
| Must fit IV sets already in use | Tubing passes through top and bottom slots unchanged |
| Must be small on a crowded stand | One housing; PCB area −59.9 % |
| Counts must be trustworthy | Fixed sensor openings in a dark insert |
| Alerts must be noticed | Buzzer alarms and a grille in the housing (to be tested with users) |

*Informal visits with no recorded survey: these themes guided the design, and a structured
usability study is planned.*

---

## Column 2

### Enclosure redesign
*[Photos: before (two boxes) → after (printed single housing, door open showing the black insert)]*
*[Render: final design v2, pearl-white body with a black glass face over the OLED, labelled "3D render"]*
- **Two boxes + loose wires → one rounded 3D-printed housing**
- The IV line enters through a U-notch at the top; a hinged door with a snap latch closes over it
- A **black printed insert** holds the drip chamber in a fixed position between the LED and
  LDR openings: the same beam path every time, and less room light
- The insert prints separately, so the sensing zone can change without reprinting the body
- **Fitting takes 3 steps:** open the door → seat the chamber → close the door

### Upgraded PCB
*[Graphic: both board outlines drawn to the same scale] [3D renders of the board, top and bottom]*
**−59.9 % board area**: 6.8 × 7.0 cm (47.60 cm²) → 4.6 × 4.15 cm (19.09 cm²), 2.5× smaller.
The smaller board is what made a single slim housing possible.

On the board:
- ESP32-C3 SuperMini controller
- connectors for the 4-LDR drop sensor and the green LED
- 0.96″ OLED display
- Li-Po battery with USB-C charging, automatic USB/battery switching and battery-level sensing
- buzzer and button
- a spare header for the clamp servo

2-layer board designed in KiCad with clean design-rule checks and ready-to-order fabrication files.

### System architecture
*[Block diagram]*
- **Inputs:** 4-LDR drop sensor with a green LED across the chamber; battery level; button
- **On the compact PCB:** an ESP32-C3 counts drops and computes drops/min, mL/h, volume
  infused and time left, and checks the alarm conditions
- **Outputs:** OLED screen and buzzer
- **Power:** Li-Po battery charged over USB-C
- **Shown dashed, from last semester and planned next:** servo pinch clamp (closed loop) and the
  Wi-Fi dashboard

DPM = drops ÷ time (min)
Flow (mL/h) = DPM ÷ drop factor × 60
Closed loop (proof of concept, last semester): e = Q_target − Q_measured → open the clamp if
e > 0, close it if e < 0

---

## Column 3

### Sensor development
*[Line chart, y-axis from 0 %: Stage 1 ≈60 %, 2 ≈65 %, 3 ≈78 %, 4 ≈87 %, 5 ≈95 %]*
Drop-detection accuracy rose about 35 points over five development stages. Fixed alignment
and light shielding in the new insert helped most. At ≈95 %, about 1 drop in 20 is missed or
miscounted (≈5 % flow error), so sensing stays the top priority.
*The values are approximate milestones recalled by the team; trial conditions were not
recorded. Protocol-based validation is planned.*

### Status at the end of the project
| Subsystem | Status |
|---|---|
| Optical drop detection | Refined, ≈95 % (approximate) |
| Flow and volume calculation | Implemented |
| Integrated enclosure | Prototype printed; v2 design ready |
| Upgraded PCB | Designed, checks passed, files ready to order |
| Servo clamp control | Proof-of-concept last semester; header ready on the new board |
| Wi-Fi dashboard | Proof-of-concept last semester; link to the new board is next |
| Clinical validation | Not started |

**TRL 4**: validated in the laboratory. *[Keep the SDG 3 and SDG 9 badges from last year]*

### Interactive 3D simulation
*[Screenshot of the simulation + QR code]* Scan to watch drops being counted, the sensor
signal, the OLED screen and every alarm, in your browser. Live demo at our stall.

### Lessons learned
Go to users early · The enclosure is part of the sensor · Board size drives product size ·
Record every test

### Future work
- **Immediate:** accuracy validation with a written protocol (video reference count, several
  drip rates and lighting conditions); order and assemble the upgraded PCB; a timed
  installation usability test
- **Next revision:** connect the servo clamp through the expansion header; a Wi-Fi link from
  the ESP32-C3 to the dashboard; an IR emitter + phototransistor option; air-bubble detection
  (concept); PID clamp control
- **Longer term:** ISO 14971 risk file, IEC 60601-1 electrical safety, an ethics-approved
  pilot, the CDSCO regulatory pathway

### References
[1] K. Singh, B. Kumar, *IVFlow* BTP report (8 credits), IIIT Delhi, 2026.
[2] "Smart Intravenous Infusion Dosing System," MDPI Applied Sciences, 2021.
[3] "Opto-Electronic System for IV Drip Monitoring," ScienceDirect.
[4] "Flow Rate Measurement of Gravity Infusion System," SCIRP JBiSE, 2024.
[5] IEC 62366-1 (usability) and ISO 14971 (risk management) for medical devices.

---

## Removed from last year's poster, and why
- KPI table (98.2 % accuracy, ±4.7 mL/h, <40 s settling, ₹1500–2000): the final report says
  these figures aren't backed by records, so it uses ≈95 % and doesn't repeat the others.
- "PD controller" and smoothing α = 0.3: the report describes incremental correction.
- Load cell and air-bubble sensor: not on the new device (air-bubble detection is listed as a
  future concept only).
- The old STM32/ESP architecture figure: replaced by the new block diagram.

## To fix in the final report so it matches the poster
- New PCB size: 4.2 × 4.2 cm / 17.64 cm² / 62.9 % → 4.6 × 4.15 cm / 19.09 cm² / 59.9 %
  (Table 5.1, Figures 5.1–5.2, Abstract, Chapters 8 and 10, Appendix B.1).
- Figure 7.1 and Table 7.1 still show the load cell and the air-bubble sensor.
