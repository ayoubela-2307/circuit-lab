package redstonelab;

import com.google.gson.JsonObject;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;

/** Lets a circuit find its resting state, then writes it as it really is in the game. */
final class SettleRun implements Run {
    private final String id;
    private final Circuit circuit;
    private final BlockPos origin;
    private final ShakeRun shake;
    private final Path file;
    private Circuit.Difference overflow;
    private JsonObject atRest;
    private CaseRun.Result result;

    SettleRun(String id, Circuit circuit, ServerLevel level, BlockPos origin, Path file) {
        this.id = id;
        this.circuit = circuit;
        this.origin = origin;
        this.shake = new ShakeRun(circuit, level, origin, this::record);
        this.file = file;
    }

    private void record() {
        overflow = circuit.firstOutside(origin);
        atRest = circuit.capture(origin);
    }

    @Override
    public boolean tick() {
        if (result == null && shake.tick()) {
            CaseRun.Failure failure = shake.failure();
            if (overflow != null) {
                failure = new CaseRun.Failure("rest", 0, null, overflow.pos(), overflow.expected(), overflow.actual());
            }
            if (failure == null) {
                write(atRest);
            }
            result = new CaseRun.Result(id, failure == null, 0, origin, Map.of(), failure);
        }
        return result != null;
    }

    private void write(JsonObject json) {
        try {
            Files.writeString(file, json.toString());
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    @Override
    public CaseRun.Result result() {
        return result;
    }
}
