# Which class for which component

Read a method: `python -m redkit.source <Class> <method>`. Without a method, the list of signatures.
Names from Minecraft 26.4.1, checked by `tests/lab/test_classes.py`.

| Component | Class | Useful methods |
|---|---|---|
| Redstone wire | `RedstoneWireBlock` | `updateShape`, `neighborChanged` |
| Wire strength | `DefaultRedstoneWireEvaluator` | `updatePowerStrength`, `calculateTargetStrength` |
| Repeater | `RepeaterBlock` | `getDelay`, `isLocked` |
| Repeater and comparator (shared) | `DiodeBlock` | `checkTickOnNeighbor`, `shouldPrioritize`, `tick`, `updateNeighborsInFront` |
| Comparator | `ComparatorBlock` | `calculateOutputSignal`, `getInputSignal`, `refreshOutputState` |
| Torch | `RedstoneTorchBlock` | `hasNeighborSignal`, `tick`, `isToggledTooFrequently` |
| Observer | `ObserverBlock` | `updateShape`, `startSignal`, `tick` |
| Piston, including quasi-connectivity | `PistonBaseBlock` | `getNeighborSignal`, `checkIfExtend`, `triggerEvent`, `moveBlocks`, `isPushable` |
| Pushed or pulled blocks | `PistonStructureResolver` | `resolve`, `addBlockLine`, `addBranchingBlocks` |
| Moving block | `PistonMovingBlockEntity` | `tick`, `finalTick` |
| Hopper (locking) | `HopperBlock` | `checkPoweredState`, `neighborChanged` |
| Hopper (transfers) | `HopperBlockEntity` | `pushItemsTick`, `ejectItems`, `addItem`, `getSourceContainer` |
| Button | `ButtonBlock` | `press`, `tick`, `checkPressed` |
| Lever | `LeverBlock` | `pull`, `updateNeighbours` |
| Lamp | `RedstoneLampBlock` | `neighborChanged`, `tick` |
| Powered rail | `PoweredRailBlock` | `findPoweredRailSignal`, `updateState` |
| Target | `TargetBlock` | `updateRedstoneOutput`, `getRedstoneStrength` |
| Crafter | `CrafterBlock` | `neighborChanged`, `tick`, `dispenseFrom` |
| Dispenser and dropper | `DispenserBlock` | `neighborChanged`, `tick`, `dispenseFrom` |
| Copper bulb | `CopperBulbBlock` | `checkAndFlip`, `getAnalogOutputSignal` |

## Shared rules

| Subject | Class | Useful methods |
|---|---|---|
| Signal received, directly or through a block | `SignalGetter` | `getSignal`, `getDirectSignalTo`, `hasNeighborSignal`, `getBestNeighborSignal` |
| Order of updates | `CollectingNeighborUpdater` | `addAndRun`, `runUpdates` |
| Scheduled ticks | `LevelTicks` | `schedule`, `tick`, `drainContainers` |
| Order within a world tick | `ServerLevel` | `tick`, `runBlockEvents`, `tickBlock` |
