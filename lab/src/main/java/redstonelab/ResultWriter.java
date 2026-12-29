package redstonelab;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;
import net.minecraft.SharedConstants;
import net.minecraft.core.Vec3i;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.List;

/** Writes result.json, all at once so as never to leave a half-filled file. */
final class ResultWriter {
    private static final Gson GSON = new GsonBuilder().serializeNulls().setPrettyPrinting().create();

    private ResultWriter() {
    }

    static void write(Job job, List<CaseRun.Result> results) throws IOException {
        JsonObject root = new JsonObject();
        root.addProperty("format", 2);
        root.addProperty("run_id", job.runId());
        root.addProperty("game_version", SharedConstants.getCurrentVersion().name());
        JsonArray cases = new JsonArray();
        for (CaseRun.Result result : results) {
            JsonObject json = new JsonObject();
            json.addProperty("id", result.id());
            json.addProperty("ok", result.ok());
            json.addProperty("ticks", result.ticks());
            json.add("origin", result.origin() == null ? JsonNull.INSTANCE : position(result.origin()));
            JsonObject seen = new JsonObject();
            result.seen().forEach((step, tick) -> seen.addProperty(String.valueOf(step), tick));
            json.add("seen", seen);
            json.add("failure", result.failure() == null ? JsonNull.INSTANCE : failure(result.failure()));
            cases.add(json);
        }
        root.add("cases", cases);
        Path temporary = job.outDir().resolve("result.json.tmp");
        Files.writeString(temporary, GSON.toJson(root));
        Files.move(temporary, job.outDir().resolve("result.json"), StandardCopyOption.REPLACE_EXISTING);
    }

    private static JsonObject failure(CaseRun.Failure failure) {
        JsonObject json = new JsonObject();
        json.addProperty("kind", failure.kind());
        json.addProperty("tick", failure.tick());
        json.addProperty("step", failure.step());
        json.add("pos", failure.pos() == null ? JsonNull.INSTANCE : position(failure.pos()));
        json.addProperty("expected", failure.expected());
        json.addProperty("actual", failure.actual());
        return json;
    }

    static JsonArray position(Vec3i pos) {
        JsonArray array = new JsonArray();
        array.add(pos.getX());
        array.add(pos.getY());
        array.add(pos.getZ());
        return array;
    }
}
