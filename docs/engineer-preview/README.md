# Engineer fit preview

Use this standalone drawing to compare two drive assemblies with the same wheel centres. The simulator still uses its existing model and motion limits.

From the root of the checkout, run `python -m http.server 8080 --bind 127.0.0.1`. Open [the preview](http://127.0.0.1:8080/docs/engineer-preview/) in a WebGL2 browser. Stop the server with Ctrl+C when finished.

## What to compare

- [Existing drive](http://127.0.0.1:8080/docs/engineer-preview/#standard) uses the simulator's rails and hubs with the measured arm.
- [Universal arms](http://127.0.0.1:8080/docs/engineer-preview/#fit) uses four more copies of the link. Each wheel motor uses the servo geometry with a blue face. The wheel cover has an opening to show the motor.
- [Arm and controller](http://127.0.0.1:8080/docs/engineer-preview/#arm) isolates the mount. Select **Mount calibration** and **Mount view** for a side view. Positive Z raises the assembly. **Zero Z** shows the original reference and **Reset** restores the visual estimate of −8.0 mm.

Changing layouts reloads the drawing. Hold W/S to drive, A/D to strafe or Q/E to turn. The camera follows the chassis. The grid squares are 50 mm across. **Demo** cycles the arm. **Explode** separates the arm components from the base. The latch controls are under **Mount calibration**.

## Open measurements

The chassis dimensions come from [Robot behaviour](../robot-behaviour.md#measurements) and the drive pivot positions from `Robot._buildDrive`. The rest of the parts use measurements and photo references supplied for this review. Part geometry uses millimetres. The base view uses centimetres.

| Check | Preview geometry |
| --- | --- |
| Wheel centres | 180 mm across and 210 mm front to rear |
| Pivot to wheel axle | 70.5 mm run and 25 mm drop give 74.80 mm |
| Universal arm | 118.2 mm overall with a 48.35 mm diameter housing |
| Nominal pivot spacing | 118.2 − 48.35 / 2 − 20 = 74.025 mm assuming a 20 mm socket setback |
| Drive fit | Keeping the axle fixed changes the implied setback by about 0.78 mm |
| Shoulder to elbow | 74.025 mm in the drawing versus 95 mm in the simulator |
| Column ahead of centre | 33.9 mm in the drawing versus 25 mm in the simulator |

The drive comparison keeps the link at its measured size and puts the motor on the existing axle. The 0.78 mm difference is a calculation from the assumed socket seating. Physical clearance, column placement ([#201](https://github.com/riff-raff-17/ugot-simulator/issues/201)) and the controller recess still need checking. The arm angle at zero follows the bracket slope. The preview does not detect collisions, simulate sensor readings or run SDK programs.

## Review checks

1. Select **Side**, then **All joints to 0°**. Check that the gripper points slightly upwards. Move each joint and reverse the gripper mid-stroke.
2. Explode the arm, open the latch, then reset. Check that the parts return together and the latch closes.
3. In **Mount view**, step the offset up and down by 0.1 mm. Check that the controller stays still while the entire bracket and arm move together.
4. Compare the two drive layouts from above. Drive, strafe and turn, then release the controls and check that all four wheels stop.
