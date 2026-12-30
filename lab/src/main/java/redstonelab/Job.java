package redstonelab;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Vec3i;

import java.io.IOException;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.IntFunction;

/** The job file written by redkit, format 3. */
public record Job(String runId, boolean trace, int startupSeconds, int timeoutSeconds, Path outDir,
                  List<Case> cases) {
    /** What keeps a case from being read; {@code step} is the faulty step, or null. */
    public record Problem(Integer step, String message) {
    }

    /** What a case asks for: playing a scenario, reading a resting state, or describing the game's blocks. */
    public enum Kind { SCENARIO, SETTLE, REGISTRY }

    /**
     * {@code problem} is null if the case can be read; otherwise only {@code id} and {@code problem} count.
     * {@code structure} is the file the game places instead of the blocks, or null. {@code record} asks for the
     * record of what changes, even if the job records nothing.
     */
    public record Case(Problem problem, String id, Kind kind, Location location, Vec3i size, List<BlockSpec> blocks,
                       Path structure, Map<String, BlockPos> ports, int maxTicks, boolean rest, List<Step> steps,
                       boolean record) {
    }

    /** {@code items} and {@code nbt} are null if they are not given, and are never both given. */
    public record BlockSpec(BlockPos pos, String state, List<ItemSpec> items, String nbt) {
    }

    public record ItemSpec(int slot, String item, int count) {
    }

    /** A circuit is written and read only once, even if eighteen variants place it. */
    private record Drawing(Vec3i size, List<BlockSpec> blocks, Map<String, BlockPos> ports) {
    }

    /**
     * An action ({@code action}) or a check ({@code expect}). Fields that do not apply are null:
     * {@link StepReader} guarantees that those the step needs are there, and only those.
     */
    public record Step(int index, int at, Integer until, Integer by, String action, String expect, String port,
                       Map<String, String> props, String state, String block, String item, Integer count,
                       Integer power, Integer ticks) {
        /** Last tick when the step still counts. */
        int end() {
            return until != null ? until : by != null ? by : at;
        }
    }

    /** Clockwise rotation in degrees, and place of the circuit's corner in its chunk. */
    public record Location(int rotation, int chunkX, int chunkZ) {
        static final Location DEFAULT = new Location(0, 2, 2);
    }

    public static Job read(Path path) throws IOException {
        JsonObject root;
        try (Reader reader = Files.newBufferedReader(path, StandardCharsets.UTF_8)) {
            root = JsonParser.parseReader(reader).getAsJsonObject();
        }
        int format = root.get("format").getAsInt();
        if (format != 3) {
            throw new IOException("job format not supported: " + format);
        }
        JsonArray circuits = root.getAsJsonArray("circuits");
        Map<Integer, Drawing> drawings = new HashMap<>();
        List<Case> cases = new ArrayList<>();
        for (JsonElement element : root.getAsJsonArray("cases")) {
            cases.add(readCase(element.getAsJsonObject(), number -> drawings.computeIfAbsent(number,
                    n -> readDrawing(circuits.get(n).getAsJsonObject()))));
        }
        return new Job(root.get("run_id").getAsString(), root.get("trace").getAsBoolean(), root.get("startup_s").getAsInt(),
                root.get("timeout_s").getAsInt(),
                Path.of(root.get("out_dir").getAsString()), cases);
    }

    /** A badly written case is reported in its result, without blocking the others. */
    private static Case readCase(JsonObject json, IntFunction<Drawing> drawings) {
        String id = json.get("id").getAsString();
        Integer[] currentStep = {null};
        try {
            return readCase(id, json, drawings, currentStep);
        } catch (RuntimeException e) {
            return empty(new Problem(currentStep[0], String.valueOf(e.getMessage())), id, Kind.SCENARIO);
        }
    }

    private static Case empty(Problem problem, String id, Kind kind) {
        return new Case(problem, id, kind, Location.DEFAULT, Vec3i.ZERO, List.of(), null, Map.of(), 0, true, List.of(),
                false);
    }

    private static Case readCase(String id, JsonObject json, IntFunction<Drawing> drawings, Integer[] currentStep) {
        onlyKeys(json, "id", "circuit", "scenario", "settle", "placement", "registry", "structure", "record");
        if (json.has("registry")) {
            require(json.size() == 2, "an export of the blocks has neither circuit nor scenario");
            return empty(null, id, Kind.REGISTRY);
        }
        Location location = json.has("placement") ? location(json.getAsJsonObject("placement")) : Location.DEFAULT;
        Drawing circuit = drawings.apply(integer(json.get("circuit")));
        if (json.has("settle")) {
            require(!json.has("scenario") && !json.has("structure") && !json.has("record"),
                    "a reading at rest has neither scenario nor structure, and is not recorded");
            return new Case(null, id, Kind.SETTLE, location, circuit.size, circuit.blocks, null, circuit.ports, 0, true,
                    List.of(), false);
        }

        Path structure = json.has("structure") ? Path.of(json.get("structure").getAsString()) : null;
        require(structure == null || structure.isAbsolute(), "the path of a structure must be absolute");
        require(structure == null || location.rotation() == 0, "a structure is placed without rotation");

        JsonObject scenario = json.getAsJsonObject("scenario");
        onlyKeys(scenario, "max_ticks", "rest", "steps");
        boolean rest = !scenario.has("rest") || scenario.get("rest").getAsBoolean();
        List<Step> steps = new ArrayList<>();
        for (JsonElement element : scenario.getAsJsonArray("steps")) {
            JsonObject step = element.getAsJsonObject();
            currentStep[0] = steps.size();
            steps.add(StepReader.read(step, steps.size(), circuit.ports.keySet(), rest));
        }
        currentStep[0] = null;
        require(steps.stream().anyMatch(step -> step.expect() != null), "the scenario checks nothing");
        return new Case(null, id, Kind.SCENARIO, location, circuit.size, circuit.blocks, structure, circuit.ports,
                integer(scenario.get("max_ticks")), rest, steps,
                json.has("record") && json.get("record").getAsBoolean());
    }

    private static Drawing readDrawing(JsonObject json) {
        onlyKeys(json, "size", "blocks", "ports");
        List<BlockSpec> blocks = new ArrayList<>();
        for (JsonElement element : json.getAsJsonArray("blocks")) {
            blocks.add(readBlock(element.getAsJsonObject()));
        }
        Map<String, BlockPos> ports = new LinkedHashMap<>();
        json.getAsJsonObject("ports").entrySet()
                .forEach(e -> ports.put(e.getKey(), pos(e.getValue().getAsJsonArray())));
        return new Drawing(pos(json.getAsJsonArray("size")), blocks, ports);
    }

    private static Location location(JsonObject json) {
        onlyKeys(json, "rotation", "chunk");
        int rotation = integer(json.get("rotation"));
        int x = integer(json.getAsJsonArray("chunk").get(0));
        int z = integer(json.getAsJsonArray("chunk").get(1));
        require(List.of(0, 90, 180, 270).contains(rotation), "unknown rotation: " + rotation);
        require(x >= 0 && x < 16 && z >= 0 && z < 16, "place in the chunk outside 0 to 15");
        return new Location(rotation, x, z);
    }

    /** The error quotes the position: that is what one looks for in a big circuit. */
    private static BlockSpec readBlock(JsonObject block) {
        onlyKeys(block, "pos", "state", "items", "nbt");
        BlockPos pos = pos(block.getAsJsonArray("pos"));
        List<ItemSpec> items = null;
        if (block.has("items")) {
            items = new ArrayList<>();
            for (JsonElement element : block.getAsJsonArray("items")) {
                JsonObject item = element.getAsJsonObject();
                onlyKeys(item, "slot", "item", "count");
                items.add(new ItemSpec(integer(item.get("slot")), item.get("item").getAsString(),
                        integer(item.get("count"))));
            }
        }
        return new BlockSpec(pos, block.get("state").getAsString(), items, text(block, "nbt"));
    }

    static String text(JsonObject json, String key) {
        return json.has(key) ? json.get(key).getAsString() : null;
    }

    /** Refuses 5.5, which getAsInt would silently truncate. */
    static int integer(JsonElement value) {
        return value.getAsBigDecimal().intValueExact();
    }

    static void onlyKeys(JsonObject json, String... known) {
        for (String key : json.keySet()) {
            require(List.of(known).contains(key), "unknown key: " + key);
        }
    }

    static void require(boolean condition, String message) {
        if (!condition) {
            throw new IllegalArgumentException(message);
        }
    }

    private static BlockPos pos(JsonArray array) {
        return new BlockPos(integer(array.get(0)), integer(array.get(1)), integer(array.get(2)));
    }
}
