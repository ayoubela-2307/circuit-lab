package redstonelab;

/** A running case: it moves forward one tick at a time until its verdict. */
interface Run {
    /** True when the verdict is given. */
    boolean tick();

    CaseRun.Result result();
}
