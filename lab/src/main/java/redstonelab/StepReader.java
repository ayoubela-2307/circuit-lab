package redstonelab;

import com.google.gson.JsonObject;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Reads a step and refuses everything that would make a check ambiguous or without effect. */
final class StepReader {
    /** Keys of each action, besides {@code at}, {@code do} and {@code port}. */
    private static final Map<String, List<String>> ACTIONS = Map.of(
            "pull", List.of(), "press", List.of(), "remove", List.of(), "grow", List.of(),
            "set", List.of("state"), "insert", List.of("item", "count"));
    /** Keys of each check, besides {@code at}, {@code expect} and {@code port}. */
    private static final Map<String, List<String>> CHECKS = Map.of(
            "state", List.of("props"), "block", List.of("is"), "signal", List.of("power"),
            "items", List.of("item", "count"), "period", List.of("props", "ticks"),
            "rest", List.of(), "calm", List.of());
    private static final List<String> WITHOUT_PORT = List.of("rest", "calm");
    private static final List<String> NEED_UNTIL = List.of("period", "calm");

    private StepReader() {
    }

    static Job.Step read(JsonObject json, int index, Set<String> ports, boolean rest) {
        Job.require(json.has("at"), "step without \"at\"");
        Job.require(json.has("do") != json.has("expect"), "a step contains either \"do\" or \"expect\"");
        boolean acts = json.has("do");
        String kind = Job.text(json, acts ? "do" : "expect");
        List<String> own = (acts ? ACTIONS : CHECKS).get(kind);
        Job.require(own != null, "unknown " + (acts ? "action" : "check") + ": " + kind);

        List<String> needed = new ArrayList<>(own);
        needed.add("at");
        needed.add(acts ? "do" : "expect");
        if (!WITHOUT_PORT.contains(kind)) {
            needed.add("port");
        }
        needed.forEach(key -> Job.require(json.has(key), "\"" + kind + "\" without \"" + key + "\""));
        List<String> known = new ArrayList<>(needed);
        if (!acts) {
            known.addAll(List.of("until", "by"));
        }
        Job.onlyKeys(json, known.toArray(String[]::new));

        Map<String, String> props = new LinkedHashMap<>();
        if (json.has("props")) {
            json.getAsJsonObject("props").entrySet().forEach(e -> props.put(e.getKey(), e.getValue().getAsString()));
            Job.require(!props.isEmpty(), "\"props\" is empty");
        }
        Job.Step step = new Job.Step(index, Job.integer(json.get("at")), integer(json, "until"), integer(json, "by"),
                acts ? kind : null, acts ? null : kind, Job.text(json, "port"), props, Job.text(json, "state"),
                blockName(Job.text(json, "is")), Job.text(json, "item"), integer(json, "count"), integer(json, "power"),
                integer(json, "ticks"));

        Job.require(step.at() >= 0, "\"at\" is negative");
        Job.require(step.port() == null || ports.contains(step.port()), "unknown port: " + step.port());
        Job.require(step.until() == null || step.by() == null, "either \"until\" or \"by\"");
        Job.require(step.end() > step.at() || step.until() == null && step.by() == null,
                "\"until\" and \"by\" must be greater than \"at\"");
        Job.require(!NEED_UNTIL.contains(kind) || step.until() != null, "\"" + kind + "\" needs \"until\"");
        Job.require(rest || !"rest".equals(kind), "a circuit without a resting state cannot return to it");
        Job.require(step.power() == null || step.power() >= 0 && step.power() <= 15, "\"power\" goes from 0 to 15");
        Job.require(step.count() == null || step.count() >= (acts ? 1 : 0), "\"count\" too small");
        Job.require(step.ticks() == null || step.ticks() > 0, "\"ticks\" must be positive");
        return step;
    }

    /** As everywhere in the game, a name without a namespace belongs to “minecraft”. */
    private static String blockName(String name) {
        return name == null || name.contains(":") ? name : "minecraft:" + name;
    }

    private static Integer integer(JsonObject json, String key) {
        return json.has(key) ? Job.integer(json.get(key)) : null;
    }
}
