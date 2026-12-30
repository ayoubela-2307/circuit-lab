// 3D view of a circuit, without any library. view.py gives the textures, the shape of each state and the place of the blocks.
(async () => {
  "use strict";
  const root = document.getElementById("view");
  const {low, size, cells, shapes, sides, ports, textures, background, smooth, replay} = JSON.parse(document.getElementById("view-data").textContent);
  const canvas = root.querySelector("canvas"), slider = root.querySelector(".cut"), through = root.querySelector("[type=checkbox]"), info = root.querySelector(".info");
  const hint = info.textContent, FIELD = Math.tan(.35), RESOLUTION = 64;
  // Kept between two drawings: otherwise, the view would be empty when printed. Opaque: the page must not show through.
  const gl = canvas.getContext("webgl2", {preserveDrawingBuffer: true, alpha: false});
  if (!gl) throw new Error("no WebGL2");

  // --- Textures: one layer each, all of the same size

  const images = await Promise.all(textures.map(async source => {
    const image = new Image();
    image.src = source;
    await image.decode();
    return image;
  }));
  const scratch = Object.assign(document.createElement("canvas"), {width: RESOLUTION, height: RESOLUTION});
  const pencil = scratch.getContext("2d", {willReadFrequently: true});
  pencil.imageSmoothingEnabled = false;
  gl.bindTexture(gl.TEXTURE_2D_ARRAY, gl.createTexture());
  gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 3, gl.RGBA8, RESOLUTION, RESOLUTION, images.length || 1);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  const looks = images.map((image, layer) => {
    // An animated texture is a vertical strip: only its first picture counts.
    const height = Math.min(image.width, image.height);
    pencil.clearRect(0, 0, RESOLUTION, RESOLUTION);
    pencil.drawImage(image, 0, 0, image.width, height, 0, 0, RESOLUTION, RESOLUTION);
    gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, layer, RESOLUTION, RESOLUTION, 1, gl.RGBA, gl.UNSIGNED_BYTE, scratch);
    const alphas = pencil.getImageData(0, 0, RESOLUTION, RESOLUTION).data.filter((_, i) => i % 4 === 3);
    return {opaque: alphas.every(a => a > 250), translucent: alphas.some(a => a > 15 && a < 250)};
  });
  gl.generateMipmap(gl.TEXTURE_2D_ARRAY);
  // Our drawings hold figures and arrows, which must stay readable from afar; the textures of the game are dots.
  gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, smooth ? gl.LINEAR_MIPMAP_LINEAR : gl.NEAREST_MIPMAP_LINEAR);
  gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MAG_FILTER, smooth ? gl.LINEAR : gl.NEAREST);
  const slanted = smooth && gl.getExtension("EXT_texture_filter_anisotropic");
  if (slanted) gl.texParameterf(gl.TEXTURE_2D_ARRAY, slanted.TEXTURE_MAX_ANISOTROPY_EXT, 8);
  gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

  // --- Drawing program

  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, `#version 300 es
      in vec3 place; in vec3 spot; in vec4 tint; uniform mat4 camera; out vec3 at; out vec4 color;
      void main() { gl_Position = camera * vec4(place, 1.); at = spot; color = tint; }`],
    [gl.FRAGMENT_SHADER, `#version 300 es
      precision highp float; precision highp sampler2DArray;
      in vec3 at; in vec4 color; uniform sampler2DArray images; uniform bool blended; out vec4 result;
      void main() {
        vec4 found = texture(images, at);
        if (found.a < (blended ? .02 : .35)) discard;
        result = vec4(found.rgb / found.a * color.rgb, blended ? found.a * color.a : 1.);
      }`]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  gl.useProgram(program);

  // --- Blocks

  const grid = new Int32Array(size[0] * size[1] * size[2]).fill(-1);
  const index = (x, y, z) => x + size[0] * (z + size[2] * y);
  // The place of each cell in the grid. A trial changes what is there; ``cells`` keeps the starting state.
  const seats = [];
  for (let i = 0; i < cells.length; i += 4) {
    seats.push(index(cells[i], cells[i + 1], cells[i + 2]));
    grid[seats[i / 4]] = cells[i + 3];
  }
  // Above the cut there is nothing left: what is below closes up.
  const at = (x, y, z) => x < 0 || y < 0 || z < 0 || x >= size[0] || y >= slider.value || z >= size[2] ? -1
    : grid[index(x, y, z)];
  const named = new Map(Object.entries(ports).map(([name, pos]) => [pos.join(), name]));

  for (const shape of shapes) {
    const corners = shape.faces.map(face => face[1]);
    shape.box = [Math.min, Math.max].map((pick, end) => [0, 1, 2].map(axis =>
      corners.flat().filter((_, i) => i % 3 === axis).reduce((a, b) => pick(a, b), end ? -9 : 9) + (end ? .04 : -.04)));
    // The sides that a full, opaque face blocks entirely.
    shape.closed = new Set(shape.faces.filter(([texture, places, , cull]) =>
      cull >= 0 && looks[texture].opaque && places.every(value => value === 0 || value === 1)).map(face => face[3]));
  }
  const opposite = sides.map(step => sides.findIndex(other => other.every((value, i) => value === -step[i] || !value && !step[i])));

  // What stays in its cell, then what a piston moves; opaque first, because the rest is laid over it.
  const [still, sliding] = [0, 1].map(() => [false, true].map(blended => ({blended, array: gl.createVertexArray(), count: 0})));
  const passes = [still[0], sliding[0], still[1], sliding[1]];

  /** Adds the faces of a block to the opaque or to the blended triangles, except those that ``hidden`` refuses. */
  function add(meshes, [x, y, z], shape, hidden) {
    // A wall made transparent hides nothing any more.
    const ghost = through.checked && shapes[shape].decor;
    for (const [texture, places, spots, cull, tint] of shapes[shape].faces) {
      if (cull >= 0 && hidden(texture, cull, ghost)) continue;
      const {vertices, corners} = meshes[ghost || looks[texture].translucent ? 1 : 0], first = vertices.length / 10;
      for (let corner = 0; corner < 4; corner++) {
        vertices.push(x + places[3 * corner], y + places[3 * corner + 1], z + places[3 * corner + 2],
          spots[2 * corner], spots[2 * corner + 1], texture, ...tint, ghost ? .14 : 1);
      }
      corners.push(first, first + 1, first + 2, first, first + 2, first + 3);
    }
  }

  const empty = () => [0, 1].map(() => ({vertices: [], corners: []}));

  function send(meshes, group) {
    group.forEach((pass, i) => {
      gl.bindVertexArray(pass.array);
      gl.bindBuffer(gl.ARRAY_BUFFER, pass.vertices ??= gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(meshes[i].vertices), gl.DYNAMIC_DRAW);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, pass.corners ??= gl.createBuffer());
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(meshes[i].corners), gl.DYNAMIC_DRAW);
      ["place", "spot", "tint"].forEach((name, rank) => {
        const where = gl.getAttribLocation(program, name);
        gl.enableVertexAttribArray(where);
        gl.vertexAttribPointer(where, rank === 2 ? 4 : 3, gl.FLOAT, false, 40, 12 * rank);
      });
      pass.count = meshes[i].corners.length;
    });
  }

  /** Rebuilds the triangles of the visible layers, without the faces that their neighbour hides. */
  function build() {
    const meshes = empty();
    for (let i = 0; i < cells.length; i += 4) {
      const x = cells[i], y = cells[i + 1], z = cells[i + 2], shape = grid[seats[i / 4]];
      if (shape < 0 || y >= slider.value) continue;
      add(meshes, [x, y, z], shape, (texture, cull, ghost) => {
        const step = sides[cull], beside = at(x + step[0], y + step[1], z + step[2]);
        const clear = beside >= 0 && through.checked && shapes[beside].decor && !ghost;
        return beside >= 0 && !clear && (shapes[beside].closed.has(opposite[cull]) || beside === shape && !looks[texture].opaque);
      });
    }
    send(meshes, still);
    root.querySelector(".top").textContent = slider.value;
    canvas.dataset.triangles = (still[0].count + still[1].count) / 3;
  }

  // --- Trial: the states come from the game; between two ticks, only what a piston moves is drawn on its way

  let clock = 0, applied = 0, shown = Infinity;

  /** Draws the trial at this time, in ticks. ``rebuilt``: the layers or the walls changed. */
  function show(time, rebuilt = false) {
    clock = time;
    if (replay) {
      const tick = Math.floor(time);
      if (tick < shown) {
        seats.forEach((seat, i) => { grid[seat] = cells[4 * i + 3]; });
        applied = 0;
        rebuilt = true;
      }
      for (; applied < replay.changes.length && replay.changes[applied][0] <= tick; applied++) {
        const changed = replay.changes[applied][1];
        for (let i = 0; i < changed.length; i += 2) grid[seats[changed[i]]] = changed[i + 1];
        rebuilt = true;
      }
      shown = tick;
      const meshes = empty();
      for (const [start, end, x, y, z, dx, dy, dz, shape] of replay.slides) {
        if (time < start || time >= end) continue;
        const left = (end - time) / (end - start), place = [x - dx * left, y - dy * left, z - dz * left];
        if (Math.floor(place[1] + .5) < slider.value) add(meshes, place, shape, () => false);
      }
      send(meshes, sliding);
      canvas.dataset.sliding = (sliding[0].count + sliding[1].count) / 3;
    }
    if (rebuilt) build();
    render();
  }

  // --- Camera, orbiting around a point

  let yaw = .7, pitch = .55, distance = 1, moved = false;
  const target = size.map(value => value / 2);

  function camera() {
    const [sin, cos, up, flat] = [Math.sin(yaw), Math.cos(yaw), Math.sin(pitch), Math.cos(pitch)];
    const forward = [-sin * flat, -up, -cos * flat];
    return {eye: target.map((value, i) => value - forward[i] * distance), forward, right: [cos, 0, -sin],
      top: [-sin * up, flat, -cos * up]};
  }

  /** The closest place from which the whole circuit can be seen, until the user moves. */
  function fit() {
    const {forward, right, top} = camera(), wide = FIELD * canvas.clientWidth / canvas.clientHeight;
    distance = 1.5;
    for (let i = 0; i < cells.length; i += 4) {
      // From the middle of the circuit to the middle of the block; it reaches .9 further at most.
      const place = size.map((value, axis) => cells[i + axis] + .5 - value / 2);
      const along = axis => axis.reduce((sum, value, rank) => sum + value * place[rank], 0);
      distance = Math.max(distance, 1.03 * (Math.max((Math.abs(along(right)) + .9) / wide,
        (Math.abs(along(top)) + .9) / FIELD) - along(forward) + .9));
    }
  }

  /** ``grow``: a picture to keep deserves more dots than the screen. */
  function render(grow = 1) {
    // A page opened in the background has no size yet: it is drawn once it has one.
    if (!canvas.clientWidth || !canvas.clientHeight) return;
    if (!moved) fit();
    const ratio = (window.devicePixelRatio || 1) * grow;
    const wanted = [canvas.clientWidth * ratio, canvas.clientHeight * ratio].map(Math.round);
    if (canvas.width !== wanted[0] || canvas.height !== wanted[1]) [canvas.width, canvas.height] = wanted;
    gl.viewport(0, 0, canvas.width, canvas.height);
    const {eye, forward, right, top} = camera(), near = .05, far = distance + Math.hypot(...size) * 2 + 10;
    const depth = (far + near) / (far - near), wide = 1 / (FIELD * canvas.width / canvas.height), high = 1 / FIELD;
    const along = axis => -axis.reduce((sum, value, i) => sum + value * eye[i], 0);
    const matrix = [0, 1, 2].flatMap(i => [right[i] * wide, top[i] * high, forward[i] * depth, forward[i]]);
    matrix.push(along(right) * wide, along(top) * high, along(forward) * depth - 2 * far * near / (far - near), along(forward));
    gl.uniformMatrix4fv(gl.getUniformLocation(program, "camera"), false, matrix);
    gl.clearColor(...background, 1);
    gl.depthMask(true);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    // Like the game: a face only shows from the front. The halo of a lit torch depends on it.
    gl.enable(gl.CULL_FACE);
    gl.depthFunc(gl.LEQUAL);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    for (const {blended, array, count} of passes) {
      // Glass and water are drawn last, without hiding what is behind them.
      blended ? gl.enable(gl.BLEND) : gl.disable(gl.BLEND);
      gl.depthMask(!blended);
      gl.uniform1i(gl.getUniformLocation(program, "blended"), blended);
      gl.bindVertexArray(array);
      gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_INT, 0);
    }
    root.querySelector(".north").style.transform = `rotate(${yaw}rad)`;
  }

  // --- Pointing at a block

  /** Between which distances the ray goes through this box. */
  function crossed(eye, ray, from, to) {
    let start = 0, end = Infinity;
    for (let i = 0; i < 3; i++) {
      const a = (from[i] - eye[i]) / ray[i], b = (to[i] - eye[i]) / ray[i];
      start = Math.max(start, Math.min(a, b));
      end = Math.min(end, Math.max(a, b));
    }
    return [start, end];
  }

  /** Follows the ray under the pointer, cell by cell, to the first block hit. */
  function pointed(event) {
    const frame = canvas.getBoundingClientRect(), {eye, forward, right, top} = camera();
    const h = ((event.clientX - frame.left) / frame.width * 2 - 1) * FIELD * frame.width / frame.height;
    const v = (1 - (event.clientY - frame.top) / frame.height * 2) * FIELD;
    // Never quite zero: we divide by each component.
    const ray = forward.map((value, i) => value + right[i] * h + top[i] * v || 1e-9);
    let [now, end] = crossed(eye, ray, [0, 0, 0], size);
    while (now < end) {
      const cell = eye.map((value, i) => Math.floor(value + ray[i] * (now + 1e-5))), shape = at(...cell);
      if (shape >= 0) {
        const [enter, leave] = crossed(eye, ray, ...shapes[shape].box.map(corner => corner.map((value, i) => value + cell[i])));
        if (enter <= leave) return [cell, shapes[shape]];
      }
      now = Math.max(now + 1e-4, Math.min(...ray.map((value, i) => (cell[i] + (value > 0) - eye[i]) / value)));
    }
    return null;
  }

  function describe(event) {
    const found = pointed(event);
    if (!found) return info.textContent = hint;
    const place = found[0].map((value, i) => value + low[i]), port = named.get(place.join());
    info.textContent = `${found[1].name} at (${place.join(", ")})` + (port ? `, port ${port}` : "");
  }

  // --- Mouse, fingers and keyboard

  const held = new Map();
  const turn = (dx, dy) => { moved = true; yaw -= dx * .008; pitch = Math.max(-1.55, Math.min(1.55, pitch + dy * .008)); };
  const zoom = factor => { moved = true; distance = Math.max(1.5, Math.min(distance * factor, Math.hypot(...size) * 8 + 20)); };
  const slide = (dx, dy) => {
    moved = true;
    const {right, top} = camera(), scale = distance * FIELD * 2 / canvas.clientHeight;
    target.forEach((_, i) => { target[i] += (top[i] * dy - right[i] * dx) * scale; });
  };

  canvas.onpointerdown = event => {
    canvas.setPointerCapture(event.pointerId);
    held.set(event.pointerId, event);
    describe(event);
  };
  canvas.onpointerup = canvas.onpointercancel = event => held.delete(event.pointerId);
  canvas.onpointermove = event => {
    const before = held.get(event.pointerId);
    if (!before) return describe(event);
    held.set(event.pointerId, event);
    const dx = event.clientX - before.clientX, dy = event.clientY - before.clientY;
    if (held.size > 1) {
      const other = [...held.values()].find(one => one.pointerId !== event.pointerId);
      const gap = one => Math.hypot(one.clientX - other.clientX, one.clientY - other.clientY) || 1;
      zoom(gap(before) / gap(event));
      slide(dx / 2, dy / 2);
    } else if (event.buttons & 2 || event.shiftKey) {
      slide(dx, dy);
    } else {
      turn(dx, dy);
    }
    render();
  };
  canvas.oncontextmenu = event => event.preventDefault();
  canvas.onwheel = event => {
    // Before a click in the view, the wheel scrolls the page.
    if (document.activeElement !== canvas) return;
    event.preventDefault();
    zoom(Math.exp(event.deltaY * .001));
    render();
  };
  canvas.onkeydown = event => {
    const act = {ArrowLeft: () => turn(-20, 0), ArrowRight: () => turn(20, 0), ArrowUp: () => turn(0, 20),
      ArrowDown: () => turn(0, -20), "+": () => zoom(.9), "-": () => zoom(1.1)}[event.key];
    if (!act) return;
    event.preventDefault();
    act();
    render();
  };
  function save() {
    const link = document.createElement("a");
    render(Math.max(1, Math.min(3, 4096 / Math.max(canvas.width, canvas.height))));
    link.href = canvas.toDataURL("image/png");
    link.download = `${document.title.replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "") || "circuit"}.png`;
    link.click();
    render();
  }

  root.querySelector(".save").onclick = save;
  through.onchange = slider.oninput = () => show(clock, true);
  slider.max = size[1];
  slider.value = size[1];
  show(0, true);
  if (replay) {
    const bar = root.querySelector(".trial"), play = bar.querySelector(".play"), line = bar.querySelector("[type=range]");
    const {changes, slides, actions, end} = replay;
    // Beyond this many ticks without anything new, the wait is shortened.
    const STILL = 10, moments = [...changes.map(([t]) => t), ...actions.map(([t]) => t), ...slides.map(slide => slide[1]), end]
      .sort((a, b) => a - b);
    let playing = false, before = 0, ticket = 0;
    // On a reload, some browsers put the slider back where it was.
    line.value = 0;

    const go = time => {
      show(time);
      const tick = Math.floor(time), last = actions.filter(([t]) => t <= tick);
      line.value = tick;
      bar.querySelector("output").textContent = tick;
      const same = last.filter(([t]) => t === last[last.length - 1][0]);
      bar.querySelector(".action").textContent = same.length ? `Tick ${same[0][0]}: ${same.map(([, words]) => words).join(", ")}` : "";
    };
    const set = on => { playing = on; play.textContent = on ? "Pause" : "Play"; };
    const frame = now => {
      if (!playing) return;
      // A tab left in the background must not jump to the end.
      let time = clock + Math.max(0, Math.min(now - before, 250)) / 50 * bar.querySelector("select").value;
      before = now;
      const next = moments.find(t => t > time) ?? end, past = moments.findLast(t => t <= time) ?? 0;
      if (time - past > STILL / 2 && next - time > STILL / 2) time = next - STILL / 2;
      if (time >= end) set(false);
      go(Math.min(time, end));
      ticket = requestAnimationFrame(frame);
    };
    const toggle = () => {
      if (!playing && clock >= end) go(0);
      set(!playing);
      before = performance.now();
      cancelAnimationFrame(ticket);
      ticket = requestAnimationFrame(frame);
    };
    const jump = time => { set(false); go(Math.max(0, Math.min(end, time))); };

    play.onclick = toggle;
    bar.querySelector(".back").onclick = () => jump(Math.ceil(clock) - 1);
    bar.querySelector(".next").onclick = () => jump(Math.floor(clock) + 1);
    line.oninput = () => jump(Number(line.value));
    canvas.addEventListener("keydown", event => {
      if (event.key !== " ") return;
      event.preventDefault();
      toggle();
    });
  }
  new ResizeObserver(() => render()).observe(canvas);
})().catch(error => {
  console.error(error);
  document.getElementById("view").innerHTML =
    '<p class="key">No 3D view: this browser cannot show it. The layers are enough.</p>';
});
