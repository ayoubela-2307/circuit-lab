package redstonelab;

import net.minecraft.commands.arguments.blocks.BlockStateParser;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import redstonelab.trace.Activity;

/**
 * Places a copy of the circuit, shakes it and waits for it to calm down. The copy may end in another state than the
 * declared one (a toggle toggles), but a loop that runs away is unmasked. The resting state is therefore read before
 * the shake.
 */
final class ShakeRun {
    static final int SETTLE_TICKS = 10;
    static final int QUIET_TICKS = 200;
    static final int LIMIT_TICKS = 2000;

    private final Circuit circuit;
    private final ServerLevel level;
    private final BlockPos origin;
    private final Runnable atRest;
    private Activity activity;
    /** The placing, then the shake. */
    private long since;
    private boolean shaken;
    private boolean done;
    private CaseRun.Failure failure;

    /** @param atRest reads the joined and calm copy, just before the shake; null to only shake it */
    ShakeRun(Circuit circuit, ServerLevel level, BlockPos origin, Runnable atRest) {
        this.circuit = circuit;
        this.level = level;
        this.origin = origin;
        this.atRest = atRest;
        circuit.forceChunks(origin);
    }

    /** True when the copy is calm, or has gone past the limit. */
    boolean tick() {
        if (done) {
            return true;
        }
        if (activity == null) {
            if (circuit.ready(origin)) {
                circuit.place(origin);
                Circuit.Difference unsupported = circuit.firstUnsupported(origin);
                if (unsupported != null) {
                    // It would fall at the first update, and the reading would forget it.
                    failure = new CaseRun.Failure("rest", -SETTLE_TICKS, null, unsupported.pos(), unsupported.expected(),
                            unsupported.actual());
                    finish();
                    return true;
                }
                if (atRest != null) {
                    circuit.connect(origin);
                }
                circuit.wake(origin);
                since = level.getGameTime();
                activity = Activity.watch(level, circuit.surroundings(origin));
            }
            return false;
        }
        long elapsed = level.getGameTime() - since;
        boolean calm = elapsed >= QUIET_TICKS && activity.quietTicks() >= QUIET_TICKS;
        if (!shaken && (atRest == null ? elapsed >= SETTLE_TICKS : calm)) {
            if (atRest != null) {
                atRest.run();
            }
            circuit.shake(origin);
            shaken = true;
            since = level.getGameTime();
        } else if (shaken && calm) {
            finish();
        } else if (elapsed >= LIMIT_TICKS) {
            failure = new CaseRun.Failure("shake", (int) elapsed, null, circuit.toDeclared(origin, activity.lastPos()),
                    "a circuit that is calm after an update",
                    "still active after " + LIMIT_TICKS + " ticks: "
                            + BlockStateParser.serialize(circuit.declared(activity.lastState())));
            finish();
        }
        return done;
    }

    /** Gives the room back, whether the copy calmed down or not. */
    void finish() {
        done = true;
        if (activity != null) {
            activity.close();
        }
        circuit.releaseChunks(origin);
    }

    /** Null if the copy calmed down. */
    CaseRun.Failure failure() {
        return failure;
    }
}
