# IVFlow presentation simulation

`simulation/index.html` is an interactive 3D simulation of IVFlow for the BTP presentation.
Open it in Chrome or Edge (double-click works). Three.js is bundled in `simulation/vendor/`,
so the 3D view also works without internet; only the web fonts need a connection
(system fonts are used otherwise).

- **Play guided demo** (or key D): a 90-second scripted walk-through with captions.
- **Present full screen**: shows the stage, signal and controls on one screen.
- Keys: Space pause, B device button, X x-ray, 1-5 camera views.

Everything shown is simulated: sensor voltages, noise and alarm thresholds are modelled from the
circuit (PROGRESS.md) and the DripOMeter method, not measured on a prototype.
