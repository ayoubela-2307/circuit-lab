package redstonelab;

import java.util.ArrayList;
import java.util.List;

/** A check spread over several ticks: holding until, becoming true before, or beating regularly. */
final class Window {
    /** At least two intervals, otherwise regularity means nothing. */
    private static final int MIN_EDGES = 3;

    final Job.Step step;
    private final List<Integer> edges = new ArrayList<>();
    private Boolean previous;

    Window(Job.Step step) {
        this.step = step;
    }

    int end() {
        return step.until() != null ? step.until() : step.by();
    }

    /** Observes a tick. Returns the difference that makes it fail, or null. {@code difference} is the one right now. */
    Circuit.Difference observe(int t, Circuit.Difference difference) {
        if ("period".equals(step.expect())) {
            boolean now = difference == null;
            if (now && previous != null && !previous) {
                edges.add(t);
            }
            previous = now;
            return t == end() && !regular(t) ? new Circuit.Difference(null,
                    "at least " + MIN_EDGES + " starts, one every " + step.ticks() + " ticks, without stopping",
                    "starts at ticks " + edges) : null;
        }
        return step.until() != null || t == end() ? difference : null;
    }

    /** True if the window closes at this tick without a failure. */
    boolean closes(int t, Circuit.Difference difference) {
        return t == end() || step.by() != null && difference == null;
    }

    /** From start to end: a clock that stops on the way is not regular. */
    private boolean regular(int end) {
        for (int i = 1; i < edges.size(); i++) {
            if (edges.get(i) - edges.get(i - 1) != step.ticks()) {
                return false;
            }
        }
        return edges.size() >= MIN_EDGES && edges.getFirst() - step.at() <= step.ticks()
                && end - edges.getLast() <= step.ticks();
    }
}
