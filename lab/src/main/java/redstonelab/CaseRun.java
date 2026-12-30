package redstonelab;

import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import redstonelab.trace.Activity;
import redstonelab.trace.Trace;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/** A case: placing the circuit, letting it settle, then the scenario. */
public final class CaseRun implements Run {
    /** Ticks left to the circuit between its placing and tick 0 of the scenario. */
    private static final int SETTLE_TICKS = 10;

    /** {@code tick} is negative if the failure happens between the placing and tick 0. */
    public record Failure(String kind, int tick, Integer step, BlockPos pos, String expected, String actual) {
    }

    /** {@code seen} gives, for each “by” step, the tick when it became true. */
    public record Result(String id, boolean ok, int ticks, BlockPos origin, Map<Integer, Integer> seen,
                         Failure failure) {
    }

    private final Job.Case spec;
    private final Circuit circuit;
    private final ServerLevel level;
    private final BlockPos origin;
    private final Path traceFile;
    private final boolean onlyChanges;
    private final List<Job.Step> steps;
    private final List<Window> windows = new ArrayList<>();
    private final Map<Integer, Integer> seen = new TreeMap<>();
    /** Last tick when the circuit must still be at rest: that of the first action. */
    private final int restUntil;
    private Activity activity;
    private Trace trace;
    private long start;
    private int nextStep;
    private Result result;

    /**
     * @param traceFile   file of the record, or null to record nothing
     * @param onlyChanges see {@link Trace#watch}
     */
    CaseRun(Job.Case spec, Circuit circuit, ServerLevel level, BlockPos origin, Path traceFile, boolean onlyChanges) {
        this.spec = spec;
        this.circuit = circuit;
        this.level = level;
        this.origin = origin;
        this.traceFile = traceFile;
        this.onlyChanges = onlyChanges;
        this.steps = spec.steps().stream().sorted(Comparator.comparingInt(Job.Step::at)).toList();
        this.restUntil = !spec.rest() ? Integer.MIN_VALUE : steps.stream().filter(step -> step.action() != null)
                .mapToInt(Job.Step::at).findFirst().orElse(0);
        circuit.forceChunks(origin);
    }

    @Override
    public Result result() {
        return result;
    }

    @Override
    public boolean tick() {
        if (result != null) {
            return true;
        }
        if (activity != null) {
            advance((int) (level.getGameTime() - start));
        } else if (circuit.ready(origin)) {
            place();
        }
        if (result != null) {
            close();
        }
        return result != null;
    }

    private void close() {
        circuit.releaseChunks(origin);
        if (activity != null) {
            activity.close();
        }
        if (trace != null) {
            trace.close();
            trace = null;
        }
    }

    private void place() {
        circuit.place(origin);
        activity = Activity.watch(level, circuit.surroundings(origin));
        start = level.getGameTime() + SETTLE_TICKS;
        Circuit.Difference misplaced = circuit.firstMisplaced(origin);
        if (misplaced != null) {
            fail("structure", -SETTLE_TICKS, null, misplaced);
            return;
        }
        Circuit.Difference unsupported = circuit.firstUnsupported(origin);
        if (unsupported != null) {
            fail("rest", -SETTLE_TICKS, null, unsupported);
            return;
        }
        if (traceFile != null) {
            trace = Trace.watch(level, circuit.box(origin, 2), pos -> circuit.toDeclared(origin, pos), start,
                    traceFile, onlyChanges);
        }
        circuit.wake(origin);
    }

    private void advance(int t) {
        // At every tick, and not just once: a clock may go through its starting state again.
        if (t <= restUntil) {
            Circuit.Difference moved = circuit.firstDifference(origin, activity);
            if (moved != null) {
                fail("rest", t, null, moved);
                return;
            }
        }
        if (t < 0) {
            return;
        }
        try {
            runSteps(t);
            observeWindows(t);
        } catch (InvalidCase e) {
            throw new IllegalStateException("step not checked before the placing", e);
        }
        if (result != null) {
            return;
        }
        if (nextStep == steps.size() && windows.isEmpty()) {
            result = new Result(spec.id(), true, t, origin, seen, null);
        } else if (t >= spec.maxTicks()) {
            Job.Step late = windows.isEmpty() ? steps.get(nextStep) : windows.getFirst().step;
            fail("timeout", t, late.index(), new Circuit.Difference(null, "step ended at tick " + late.end(),
                    "max_ticks reached (" + spec.maxTicks() + ")"));
        }
    }

    private void runSteps(int t) throws InvalidCase {
        while (result == null && nextStep < steps.size() && steps.get(nextStep).at() == t) {
            Job.Step step = steps.get(nextStep++);
            if (step.action() != null) {
                String refusal = Actions.run(step, circuit, level, origin);
                if (refusal != null) {
                    fail("action", t, step.index(),
                            new Circuit.Difference(circuit.port(step), step.action(), refusal));
                }
            } else if (step.end() > step.at()) {
                windows.add(new Window(step));
            } else {
                Circuit.Difference difference = Checks.failure(step, circuit, level, origin, activity);
                if (difference != null) {
                    fail("expect", t, step.index(), difference);
                }
            }
        }
    }

    /** After all the steps of the tick, to judge the state they result in. */
    private void observeWindows(int t) throws InvalidCase {
        for (Iterator<Window> it = windows.iterator(); result == null && it.hasNext(); ) {
            Window window = it.next();
            Job.Step step = window.step;
            Circuit.Difference now = Checks.failure(step, circuit, level, origin, activity);
            Circuit.Difference broken = window.observe(t, now);
            if (broken != null) {
                fail("expect", t, step.index(), broken);
            } else if (window.closes(t, now)) {
                it.remove();
                if (step.by() != null) {
                    seen.put(step.index(), t);
                }
            }
        }
    }

    private void fail(String kind, int tick, Integer step, Circuit.Difference difference) {
        result = new Result(spec.id(), false, tick, origin, seen,
                new Failure(kind, tick, step, difference.pos(), difference.expected(), difference.actual()));
    }
}
