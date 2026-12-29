package redstonelab;

/**
 * Closes the game after a real-time limit, even if it is frozen. This control is in the game because stopping it from
 * Python would only close Gradle and leave the server open.
 */
final class Watchdog {
    private static final int EXIT_CODE = 3;
    private static Thread thread;

    private Watchdog() {
    }

    /** Replaces the current limit, if there is one. */
    static synchronized void start(int seconds, String phase) {
        if (thread != null) {
            thread.interrupt();
        }
        thread = Thread.ofPlatform().daemon().name("redstonelab-watchdog").start(() -> {
            try {
                Thread.sleep(seconds * 1000L);
            } catch (InterruptedException e) {
                return;
            }
            System.err.println("[redstonelab] forced stop: limit of " + seconds + " s exceeded during " + phase);
            Runtime.getRuntime().halt(EXIT_CODE);
        });
    }
}
