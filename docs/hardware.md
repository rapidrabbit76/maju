# Build guide

The V2 prototype replaces the gripper of an SO-101 follower arm. It reuses the gripper's servo to turn the phone between landscape and portrait. Use V2 parts throughout. The older [V1 mount](../hardware/v1/README.ko.md) removes servo 6 and cannot run the six-motor setup below.

![The head holding a phone in landscape and portrait](../hardware/v2/Preview.png)

You need a finished SO-101 follower first. Build it with the [official instructions](https://huggingface.co/docs/lerobot/so101) and the [official files](https://github.com/TheRobotStudio/SO-ARM100).

## What fits

| | Range |
|---|---|
| Phone length, case included | 130 to 180 mm |
| Phone width | 60 to 90 mm |
| Thickness | 6 to 15 mm |
| Weight | Up to 250 g is the design goal |

Measure the phone with its case and screen protector. The [CAD checks](../hardware/v2/checks.json) cover the eight combinations of minimum and maximum dimensions and a bare Redmi Note 7 (159.21 × 75.21 × 8.1 mm, 186 g). They do not establish a safe payload. Check the actual camera bump, buttons, corner shape and plug against the jaws.

## Parts

[한국어 준비물 목록](../README.ko.md#준비물) · [Print plates](../hardware/v2/Print/Split) · [Individual parts](../hardware/v2/STL)

Use the first two rows for a talking phone. Add the remaining rows for the moving robot. If you already have a complete SO-101 follower, check what came with it before buying parts.

| Item | Quantity and specification |
|---|---|
| Mac | 1 Apple silicon Mac running macOS 14 or later. Select a local model, agent or AI provider in the console. |
| Phone | 1 ARM64 Android 10+ phone with a front camera, microphone and speaker. Use 1 flexible USB data cable for pairing. A right-angle plug helps with clearance. Keep the phone on a charger for Wi-Fi use. |
| Arm | 1 [SO-101 follower](https://huggingface.co/docs/lerobot/so101) with 6 Feetech STS3215 **12 V** servos, horns, center screws, servo cables, printed frame, mounting plate and kit fasteners. Reuse servo 6 and its horn from the gripper. No leader arm is needed. |
| Controller and power | 1 compatible USB serial bus servo board, such as Waveshare, 1 USB data cable to the Mac and 1 matching 12 V supply. **Check the motor labels. Never feed 12 V to a 7.4 V kit.** |
| Desk and tools | 2 table clamps, a 2 mm hex key, a 5.5 mm nut driver or wrench, and #0 and #1 Phillips screwdrivers for the arm kit. Use a dummy phone of the same size and mass to test the mount. |
| V2 head prints | Plates 1–4 below. Black PLA Basic for the structural parts, white PLA Matte for the caps and lifts. A green PLA Basic cap set is an alternative. Colors are optional. |
| Head fasteners | M3 × 0.5 mm pitch, ISO 7380 button heads without flanges. For the 8.1 mm Redmi: **4 × M3×8, 8 × M3×10, 16 × M3×12** and **20 plain M3 nuts** with 5.5 mm flats. No inserts in the head. |
| Padding | 4 pieces of 0.5 mm EVA foam on the rear rests, thin pads for the 4 cap interiors as needed (start at 1–1.5 mm) and small strips of tape over the side nut pockets. Keep buttons, camera and moving joints clear. |
| Printing | A 3D printer or printing service. The estimates below use a Bambu Lab X2D, 0.4 mm nozzle and textured PEI plate. Slice the STL files for your printer and bed. |

**Buying screws for another phone:** the fixed hardware is 4 × M3×8, 8 × M3×10 and 8 × M3×12. Add **eight** [cap screws](#set-the-size) in the length for your phone. Those eight are already included in the Redmi total above. Arm kit fasteners are separate.

### Filament budget

These are slicer estimates including supports. The [stock follower print](https://github.com/TheRobotStudio/SO-ARM100/tree/141aea7bcac2744d92998e30268c413202a56f96/STL/SO101) includes the gripper and board mount. Its black PLA Basic profile uses **427.54 g**. The V2 split plates use **98.09 g** of black PLA Basic and **5.96 g** of white PLA Matte. Allow **531.59 g** for both, plus a margin for retries. The green cap variant uses 5.54 g instead of 5.96 g. Plate 5 adds 7 g for phones thicker than 9 mm.

The optional [50 mm riser](../hardware/v2/STL/Riser.stl) uses 138.20 g of purple PLA Basic in the reference slice. The [insert gauge](../hardware/v2/STL/InsertGauge.stl) uses 7.04 g. The riser takes four M3 heat-set inserts, four matching bolts and a soldering iron with an insert tip. Test the inserts on the gauge before using the 4.4 mm holes. Choose bolt length to suit the base and insert depth. These parts are separate from the phone mount.

## Print

Import the plates in millimeters at 100% scale. Use a 0.4 mm nozzle, 0.2 mm layers, 4 walls and 20% gyroid infill. The files in `Print/` and `STL/` are in print orientation. The meshes in `CAD/` use assembly coordinates.

| Plate | Parts | Material | Supports |
|---|---|---|---|
| [1](../hardware/v2/Print/Split/01_Servo_Black.stl) | Dock, Bezel, Spacer | 40.65 g | Snug, 35° |
| [2](../hardware/v2/Print/Split/02_Neck_Rotor_Black.stl) | Neck, Rotor | 24.16 g | Snug, 35° |
| [3](../hardware/v2/Print/Split/03_Phone_Grip_Black.stl) | 2 Wing, 2 Jaw, 2 JawMirror | 33.28 g | Snug, 35° |
| [4](../hardware/v2/Print/Split/04_Redmi_White.stl) | 2 Cap, 2 CapMirror, 4 Lift1, 4 Lift2 | 5.96 g | None |
| [5](../hardware/v2/Print/Split/05_Thick_Phone_White.stl), only for phones over 9 mm | 4 Lift4, 4 Lift8 | 7.00 g | None |

**Print plate 1 first.** Remove supports from slots, holes and nut pockets. With power disconnected, check that all four 3.5 mm Spacer holes line up on each metal horn. The 6.4 mm center hole must clear the center screw. The Dock and Bezel must close around servo 6 without force. The optional [Coupon](../hardware/v2/STL/Coupon.stl) tests the same hole pattern.

For fewer print jobs, [01_Black](../hardware/v2/Print/01_Black.stl) replaces plates 1–3 and [02_White](../hardware/v2/Print/02_White.stl) replaces plates 4–5. Each layout contains the same parts. The riser, insert gauge and coupon are separate.

## Assemble

![Exploded view](../hardware/v2/Exploded.png)

Left and right are as seen from the front of the screen. [Rear view with part names](../hardware/v2/Rear.png).

1. **Prepare.** Clamp the base to the desk. Support the arm before disconnecting motor power. It can drop as soon as power is cut. Disconnect USB and the servo cable from 5 to 6. Remove the gripper and servo 6. Leave the center screw in both horns.
2. **Neck.** Stack Spacer and Neck on the horn of servo 5, with the upright plate at the back. Fasten with four M3×12. On both horns, check that the bolts enter at most 3 mm and clear the servo case. Stop if they bottom out before the parts seat.
3. **Servo.** Put two nuts into the sides of the Dock. Lay servo 6 in it with the horn toward the screen, the horn center low and the cable up. Connect the cable, then close the Bezel with four M3×10 and four nuts. Stop if the cable gets pinched. Hook the Dock on the Neck and fasten it from behind with two M3×10.
4. **Wings.** Put two M3×10 into the back of the Rotor first. Slide a Wing over each. Set the [notches](#set-the-size) and lock each Wing with a nut, with the teeth fully engaged. To change the length later, remove the Rotor from the horn first.
5. **Jaws.** Put a Jaw at the top right and bottom left, and a JawMirror at the other two corners. Fasten each with one M3×12 and a nut.
6. **Mount.** Fasten the Rotor to the horn of servo 6 with four M3×8. Don't turn the servo by force.
7. **Test fit.** Put two nuts into the pockets beside each corner. Tape the side openings on the jaws and Dock. Stick the foam pads on the four rests. Fit a dummy matching the phone's size and mass. Stack the [Lifts](#set-the-size) on each post and fit Cap to Jaw and CapMirror to JawMirror. Use two bolts per cap. Each cap must seat on the stack or bare post without loading the glass.

### Set the size

Count Wing notches from the outer crossbar and Jaw notches from the white cap. Use the same notch on both sides.

| Phone | Wing notch | Jaw notch | Inside size |
|---|---:|---:|---:|
| 130 × 60 | 1 | 1 | 132 × 62 mm |
| Redmi Note 7 | 8 | 5 | 160 × 78 mm |
| 180 × 90 | 14 | 9 | 184 × 94 mm |

One notch on both sides changes the inside size by 4 mm. For each dimension, choose the smallest opening at least 0.5 mm larger than the phone **in total**. Center the phone with pads. Check that the caps overlap each end by at least 3 mm.

| Thickness, case included | Lifts at each corner | Cap bolts |
|---|---|---|
| 6 mm | None | M3×8 |
| Over 6 to 8 mm | 1 or 2 mm | M3×10 |
| Over 8 to 10 mm | 3 or 4 mm | M3×12 |
| Over 10 to 14 mm | 5 to 8 mm | M3×16 |
| Over 14 to 15 mm | 9 mm | M3×18 |

Round the thickness up to a whole millimeter and subtract 6 to get the Lift height. For the 8.1 mm Redmi, use one Lift2 and one Lift1 per corner. Check that all eight cap bolts engage the nuts and clear the adjustment screws.

## First run

1. With power disconnected, support the holder and detach the Rotor from the horn. Over a padded surface, hold the dummy in each of six orientations for 60 seconds each. Stop for slippage, cracks, cap flex, loose teeth or more than 0.5 mm of play. Never force a servo to turn.
2. Refit the holder. Check the full path, including lowering, with the dummy. Leave at least 30 cm clear around the arm and slack for the cable. For a 10 mm table gap during the 90° turn, the CAD model needs the rotation axis at least 115 mm above the desk for the Redmi, or 125 mm for all checked sizes. Allow extra clearance for cable sag, clamps and arm movement.
3. After the fit checks pass, [pair the phone](../README.md#install). With the arm still unpowered, replace the dummy with the phone in landscape, USB port on the right. Recheck the caps, buttons, camera and cable. Keep the phone app connected. The first direction check uses the mounted phone's sensors.
4. Support the lowered arm. Connect the servo board to the Mac and the matching 12 V supply. In **Devices → Arm → Calibration**, select **Start over** and then **Start**. The motors go limp. Keep supporting the arm. Do not reuse a gripper calibration.
5. Center joints 1–4. Set joint 5 to face you and joint 6 to landscape, port on the right. Select **Use this pose**. Move joints 1–4 slowly, one at a time, to both ends without forcing them. Leave 5 and 6 alone. Select **Save** and support the arm as you return it to rest.
6. Clear the lowering path and keep fingers away from joints. Select **Stand up**. Watch for the small turn and tilt that check direction. Test portrait only after checking clearance. Stay with the arm while it is up.

To lower the arm, select **Lie down** or hold the connected phone screen for two seconds. Both commands move the arm. Support it before removing power or changing the mount. See [Safety](../README.md#safety).

## Change the design

The [V2 CAD folder](../hardware/v2/CAD) contains SolidCraft and STEP files. `Landscape` and `Portrait` are fixed assemblies. The scripts overwrite generated files, including edited CAD. Save your changes separately or edit the generators. From the repository root, use [uv](https://docs.astral.sh/uv/) with Python 3.11 or later:

```sh
uv run hardware/v2/build.py
uv run hardware/v2/package.py
uv run hardware/v2/check.py
uv run hardware/v2/package.py plates
uv run hardware/v2/split.py
```

`package.py` regenerates the assemblies that `check.py` reads. The check downloads [TheRobotStudio's SO-101 wrist and servo meshes](https://github.com/TheRobotStudio/SO-ARM100/tree/141aea7bcac2744d92998e30268c413202a56f96/Simulation/SO101/assets) and writes `checks.json`. The last two commands rebuild the combined and split plates. Run `uv run hardware/v2/riser.py` separately for the optional riser and gauge.

Slice changed STL files again. The repository excludes the printer-specific `.gcode.3mf` files needed by the [optional X2D checks](../hardware/v2/README.ko.md#재생성과-슬라이스-검사). See the [V2 load estimates](../hardware/v2/README.ko.md#회전과-하중) and [licenses and attribution](../THIRD_PARTY.md).
