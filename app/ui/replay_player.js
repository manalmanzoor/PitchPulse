// app/ui/replay_player.js
// The replay player. Python sends the whole match once (see replay_player.py); everything
// after that happens here in the browser, so playback never waits for Python.
//
// The one idea to understand: `pos` is where we are in the match, as a decimal number.
// pos = 12.4 means "40% of the way from ball 12 to ball 13". Playing just makes `pos` grow
// a little on every screen refresh, and render() draws whatever `pos` says.

const CHART_HEIGHT = 380;
const PAD = { left: 44, right: 14, top: 14, bottom: 34 };
const BALLS_PER_SECOND = 0.7;          // at 1x speed: slow, so each ball can be watched; 2x and 4x are the fast options
const SVG = "http://www.w3.org/2000/svg";

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const root = parentElement.querySelector(".player");
  const $ = (name) => root.querySelector(`[data-el="${name}"]`);
  // Two innings can be played: the first (animation only) and the chase (animation + win chance).
  // `balls` and `last` always describe the innings on screen.
  const chase = data.balls;
  const first = data.first ? data.first.balls : null;
  let stage = "chase", balls = chase, last = chase.length - 1;

  // Streamlit may call this function again for the same match. Carry on where we were.
  const saved = root._saved && root._saved.id === data.id ? root._saved : null;
  const positions = saved ? saved.positions : { first: 0, chase: data.start };
  // A fresh match starts with the first innings. A shared link or "What if" return lands in the chase.
  if (first && (saved ? saved.stage === "first" : data.start === 0 && data.highlight === null)) {
    stage = "first"; balls = first; last = first.length - 1;
  }
  let pos = saved ? saved.pos : positions[stage];
  let calls = saved ? saved.calls : {};      // "make your call" answers: { ballIndex: "chasing" }
  let speed = saved ? saved.speed : 1;
  let playing = false, frame = 0, lastTime = 0, shown = -1, highlighted = null, asking = null;
  let width = 600;

  // One switch that removes every listener when the player is taken off the page.
  const off = new AbortController();
  const on = (el, event, fn) => el.addEventListener(event, fn, { signal: off.signal });

  // ---- Small helpers ----
  const percent = (p, over) => (!over && p >= 0.995 ? ">99%" : !over && p < 0.005 ? "<1%" : Math.round(p * 100) + "%");
  const signed = (change) => (change < 0 ? "−" : "+") + Math.abs(Math.round(change * 100)) + "%";
  const x = (b) => PAD.left + (b.x / 20) * (width - PAD.left - PAD.right);
  const y = (p) => PAD.top + (1 - p) * (CHART_HEIGHT - PAD.top - PAD.bottom);
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;   // textContent, so names can never act as HTML
    return node;
  };
  const shape = (tag, attributes, parent) => {
    const node = document.createElementNS(SVG, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (parent) parent.appendChild(node);
    return node;
  };

  // ---- The chart: the fixed parts are drawn once, then only the line and dot move ----
  const chart = $("chart");
  let line, fill, head, headText, ring, wicketMarks, momentMarks;

  function drawChart() {
    width = Math.max(280, $("chartbox").clientWidth);
    chart.replaceChildren();
    chart.setAttribute("viewBox", `0 0 ${width} ${CHART_HEIGHT}`);
    for (const p of [0, 0.25, 0.5, 0.75, 1]) {
      shape("line", { x1: PAD.left, x2: width - PAD.right, y1: y(p), y2: y(p), class: p === 0.5 ? "half" : "grid" }, chart);
      shape("text", { x: PAD.left - 8, y: y(p) + 4, "text-anchor": "end" }, chart).textContent = p * 100 + "%";
    }
    const step = width < 480 ? 5 : 2;
    for (let over = 0; over <= 20; over += step) {
      shape("text", { x: x({ x: over }), y: CHART_HEIGHT - 14, "text-anchor": "middle" }, chart).textContent = over;
    }
    shape("text", { x: width - PAD.right, y: CHART_HEIGHT - 1, "text-anchor": "end" }, chart).textContent = "overs";
    fill = shape("path", { class: "fill" }, chart);
    line = shape("polyline", { class: "line" }, chart);
    momentMarks = data.moments.map((m) => {
      const mark = shape("circle", { cx: x(chase[m.i]), cy: y(chase[m.i].p), r: 11, class: "moment" }, chart);
      return { i: m.i, mark };
    });
    wicketMarks = chase.map((b, i) => {
      if (!b.wicket) return null;
      const cx = x(b), cy = y(b.p), mark = shape("g", { class: "wicket" }, chart);
      shape("circle", { cx, cy, r: 7 }, mark);
      shape("path", { d: `M${cx - 3} ${cy - 3} l6 6 m0 -6 l-6 6` }, mark);
      return { i, mark };
    }).filter(Boolean);
    ring = shape("circle", { r: 13, class: "ring" }, chart);
    head = shape("circle", { r: 6, class: "head" }, chart);
    headText = shape("text", { class: "head-text" }, chart);
  }

  // ---- Draw the moment `pos` ----
  function render() {
    const i = Math.min(last, Math.floor(pos));
    const part = pos - i;
    const from = balls[i], to = balls[Math.min(last, i + 1)];

    if (stage === "chase") drawLine(i, part, from, to);
    if (i !== shown) { shown = i; renderBall(i); }       // the words only change once per ball
    root._saved = { id: data.id, pos, stage, positions, calls, speed };
  }

  function drawLine(i, part, from, to) {
    // The line: every ball so far, plus the bit on the way to the next ball.
    const points = balls.slice(0, i + 1).map((b) => [x(b), y(b.p)]);
    const tip = [x(from) + (x(to) - x(from)) * part, y(from.p + (to.p - from.p) * part)];
    points.push(tip);
    const text = points.map((p) => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");
    line.setAttribute("points", text);
    fill.setAttribute("d", `M${PAD.left},${y(0)} L${text.replaceAll(" ", " L")} L${tip[0]},${y(0)} Z`);
    head.setAttribute("cx", tip[0]);
    head.setAttribute("cy", tip[1]);
    // The number beside the dot. It moves to the left side when there is no room on the right.
    const roomRight = tip[0] < width - 70;
    headText.setAttribute("x", tip[0] + (roomRight ? 16 : -16));
    headText.setAttribute("y", Math.min(Math.max(tip[1] - 10, 18), y(0) - 8));
    headText.setAttribute("text-anchor", roomRight ? "start" : "end");
    headText.textContent = percent(from.p, from.over);
    for (const w of [...wicketMarks, ...momentMarks]) w.mark.style.display = w.i <= i ? "" : "none";
    const ringed = highlighted !== null && highlighted <= i ? balls[highlighted] : null;
    ring.style.display = ringed ? "" : "none";
    if (ringed) { ring.setAttribute("cx", x(ringed)); ring.setAttribute("cy", y(ringed.p)); }
  }

  // The first innings: same panel and animation, but a plain scoreboard instead of win chances.
  function renderFirstBall(i) {
    const b = balls[i];
    $("scrubber").value = i;
    $("scrubber").style.setProperty("--done", (i / last) * 100 + "%");
    $("scrubber").setAttribute("aria-valuetext", `Over ${b.ball}, ${b.score} for ${b.wickets}`);
    $("position").textContent = i === 0 ? "Before the first ball" : `Over ${b.ball}`;
    $("situation").textContent = `${b.score}/${b.wickets} · ${b.left} balls left`;
    renderLive(i);
    $("score").textContent = `${b.score}/${b.wickets}`;
    $("overs").textContent = `${b.overs} overs`;
    $("left").textContent = b.left;
    $("in-hand").textContent = 10 - b.wickets;
    $("crr").textContent = b.crr.toFixed(1);
    const feed = $("feed");
    feed.replaceChildren();
    for (let k = i; k > Math.max(0, i - 5); k--) {
      const ball = balls[k], row = el("li", ball.tone);
      row.append(el("b", "", ball.ball), el("span", "", ball.who), el("strong", "", ball.event), el("em", "", `${ball.score}/${ball.wickets}`));
      feed.append(row);
    }
    if (i === 0) feed.append(el("li", "", "Press play to start the first innings."));
    $("play").disabled = false;
    $("result").hidden = true;
    updateButtons();
    renderOverlay(i);
  }

  // The cards drawn over the animation: who is playing, the innings break, and the start of the chase.
  function renderOverlay(i) {
    const box = $("overlay");
    const kind = stage === "first" ? (i === 0 ? "intro" : i === last ? "break" : null) : (i === 0 ? "second" : null);
    if (!kind) { box.hidden = true; return; }
    const battingFirst = data.first ? data.first.team : data.defending;
    const badge = (team) => {
      const node = el("span", "tb");
      node.style.setProperty("--team", team.colour);
      if (team.logo) { const img = el("img"); img.src = team.logo; img.alt = team.name + " logo"; node.append(img); }
      else node.append(team.code);
      return node;
    };
    const parts = [];
    if (kind === "intro") {
      parts.push(el("small", "", "Today's match"));
      const teams = el("div", "teams");
      const side = (team) => { const d = el("div", "t"); d.append(badge(team), el("b", "", team.name)); return d; };
      teams.append(side(battingFirst), el("span", "vs", "VS"), side(battingFirst === data.chasing ? data.defending : data.chasing));
      parts.push(teams, el("h4", "", `${battingFirst.name} bat first`), el("p", "", "Press Play to start the first innings"));
    } else if (kind === "break") {
      parts.push(el("small", "", "Innings break"), el("h4", "", `${battingFirst.name} finished on ${data.first.final}`),
                 el("p", "", `${data.chasing.name} need ${data.target} to win`));
      const go = el("button", "go", "Start the chase");
      on(go, "click", play);
      parts.push(go);
    } else {
      parts.push(el("small", "", "Second innings"), el("h4", "", `${data.chasing.name} are chasing ${data.target}`),
                 el("p", "", `${data.defending.name} are defending`));
    }
    box.replaceChildren(el("div", "ov-box", ""), );
    box.firstChild.replaceChildren(...parts);
    box.hidden = false;
  }

  function renderBall(i) {
    if (stage === "first") return renderFirstBall(i);
    const b = balls[i];
    renderOverlay(i);
    $("scrubber").value = i;
    $("scrubber").style.setProperty("--done", (i / last) * 100 + "%");
    $("scrubber").setAttribute("aria-valuetext", `Over ${b.ball}, ${percent(b.p, b.over)}`);
    $("position").textContent = i === 0 ? "Before the first ball" : `Over ${b.ball}`;

    renderLive(i);

    $("situation").textContent = b.over ? data.result : `${b.score}/${b.wickets} · ${Math.max(b.need, 0)} needed off ${b.left}`;

    $("side-left").className = b.p >= 0.5 ? "lead" : "";          // the favourite is highlighted
    $("side-right").className = b.p <= 0.5 ? "lead" : "";
    $("bar-left").style.width = b.p * 100 + "%";
    $("p-left").textContent = percent(b.p, b.over);
    $("p-right").textContent = percent(1 - b.p, b.over);

    $("score").textContent = `${b.score}/${b.wickets}`;
    $("overs").textContent = `${b.overs} overs`;
    $("need").textContent = Math.max(b.need, 0);
    $("left").textContent = b.left;
    $("in-hand").textContent = 10 - b.wickets;
    $("crr").textContent = b.crr.toFixed(1);
    $("rrr").textContent = b.over ? "–" : b.rrr.toFixed(1);

    // Momentum: who gained over the last 6 balls? Less than 3 points either way is a draw.
    const swing = b.p - balls[Math.max(0, i - 6)].p;
    const who = swing > 0.03 ? "chasing" : swing < -0.03 ? "bowling" : "even";
    const badge = $("momentum");
    badge.className = "momentum " + who;
    badge.textContent = { chasing: "▲ Momentum: chasing team", bowling: "▼ Momentum: bowling side", even: "● Momentum: even" }[who];

    const feed = $("feed");
    feed.replaceChildren();
    for (let k = i; k > Math.max(0, i - 5); k--) {
      const ball = balls[k], row = el("li", ball.tone);
      row.append(el("b", "", ball.ball), el("span", "", ball.who), el("strong", "", ball.event),
                 el("em", "", `${percent(balls[k - 1].p)} → ${percent(ball.p, ball.over)}`));
      feed.append(row);
    }
    if (i === 0) feed.append(el("li", "", "Press play to start the chase."));

    $("play").disabled = false;
    updateButtons();
    $("result").hidden = i !== last;
    if (i === last) showCalls();
  }

  // ---- Match animation: one short scene per ball. The characters never change, only the names. ----
  const scene = { run: $("bowler-run"), arm: $("bowl-arm"), bat: $("bat-swing"), batter: $("batter-body"),
                  ball: $("ball"), pop: $("scene-pop"), burst: $("burst"), batterRun: $("batter-run"), runner: $("runner"), crowd: $("crowd") };
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const T = (x, y, offset, opacity = 1) => ({ transform: `translate(${x}px, ${y}px)`, offset, opacity });
  const R = (deg, offset) => ({ transform: `rotate(${deg}deg)`, offset });

  function animateScene(b, kind, started) {
    for (const node of Object.values(scene)) node.getAnimations().forEach((a) => a.cancel());
    const names = started ? b : balls[Math.min(1, last)];       // before the first ball, show who opens
    $("name-bowler").textContent = names.bowler;
    $("name-batter").textContent = names.batter;
    scene.pop.textContent = "";
    if (!started || reduceMotion) return;

    const D = Math.max(240, playing ? (1000 / (BALLS_PER_SECOND * speed)) * 0.95 : 900);
    const go = (node, frames, options = {}) => node.animate(frames, { duration: D, ...options });

    go(scene.run, [{ transform: "translateX(-90px)", offset: 0 }, { transform: "translateX(0)", offset: 0.33 }, { transform: "translateX(0)", offset: 1 }]);
    go(scene.arm, [R(0, 0), R(225, 0.33), R(360, 0.5), R(360, 1)]);

    const hit = ["run", "four", "six", "wicket"].includes(kind);
    go(scene.bat, hit ? [R(0, 0), R(-55, 0.45), R(75, 0.6), R(100, 0.72), R(0, 1)]
                : kind === "dot" ? [R(0, 0), R(-20, 0.45), R(28, 0.6), R(0, 0.8), R(0, 1)]
                : [R(0, 0), R(-30, 0.45), R(0, 0.7), R(0, 1)]);
    if (kind === "wicket") go(scene.batter, [R(0, 0), R(0, 0.6), R(-14, 0.72), R(6, 0.85), R(0, 1)]);

    // Running between the wickets: both batters cross for every run, so an odd number of runs ends with them swapped
    // (they look the same, so the swap is invisible) and an even number brings them back.
    if (kind === "run") {
      const legs = Math.min(b.runs, 3), gap = 352, frames = (sign) => [{ transform: "translateX(0)", offset: 0 }, { transform: "translateX(0)", offset: 0.55 },
        ...Array.from({ length: legs }, (_, n) => ({ transform: `translateX(${sign * gap * ((n + 1) % 2)}px)`, offset: 0.55 + (0.45 * (n + 1)) / legs }))];
      go(scene.batterRun, frames(-1));
      go(scene.runner, frames(1));
    }
    if (kind === "four" || kind === "six") {
      go(scene.crowd, [{ transform: "translateY(0)", offset: 0 }, { transform: "translateY(0)", offset: 0.6 }, { transform: "translateY(-7px)", offset: 0.7 },
        { transform: "translateY(0)", offset: 0.8 }, { transform: "translateY(-5px)", offset: 0.9 }, { transform: "translateY(0)", offset: 1 }]);
    }

    // The ball: leaves the bowler's hand, bounces on the pitch, then does what this ball did.
    const flight = [T(167, 123, 0, 0), T(167, 123, 0.31, 0), T(167, 123, 0.33), T(470, 222, 0.5)];
    const after = {
      dot: [T(586, 160, 0.6), T(572, 222, 0.7), T(560, 222, 1, 1)],
      run: [T(586, 160, 0.6), T(500, 200, 0.75), T(380, 224, 1, 1)],
      four: [T(586, 160, 0.6), T(300, 228, 0.75), T(120, 236, 0.9), T(55, 240, 1)],
      six: [T(586, 160, 0.6), T(480, 60, 0.78), T(380, -50, 1)],
      wicket: [T(586, 160, 0.6), T(575, 70, 0.78), T(552, 215, 1)],
      extra: [T(610, 205, 0.62), T(725, 200, 0.7), T(728, 206, 1)],
    }[kind];
    go(scene.ball, [...flight, ...after]);

    const text = { wicket: "OUT!", six: "SIX!", four: "FOUR!", run: "+" + b.runs, extra: "EXTRA +" + b.runs }[kind] || "";
    scene.pop.setAttribute("class", "pop " + kind);
    scene.pop.textContent = text;
    if (text) scene.pop.animate([{ opacity: 0, transform: "translateY(0) scale(.6)" }, { opacity: 1, transform: "translateY(-14px) scale(1.15)", offset: 0.3 },
      { opacity: 0, transform: "translateY(-46px) scale(1)" }], { duration: Math.max(600, D * 0.9), delay: D * 0.58, fill: "backwards" });
    if (["four", "six", "wicket"].includes(kind)) {
      scene.burst.style.stroke = kind === "six" ? "#B58CFF" : kind === "four" ? "#5BB4FF" : "#FF6B6B";
      scene.burst.animate([{ opacity: 0, transform: "scale(.3)", offset: 0 }, { opacity: 1, transform: "scale(1)", offset: 0.15 }, { opacity: 0, transform: "scale(3.4)", offset: 1 }], { duration: D * 0.4, delay: D * 0.6, fill: "backwards" });
    }
  }

  // ---- "What just happened": a big flash for the ball, this over's six balls, and two progress bars ----
  function renderLive(i) {
    const b = balls[i], prev = balls[Math.max(0, i - 1)];
    const started = i > 0 && !b.over;
    const kind = !started ? "idle" : b.wicket ? "wicket" : !b.legal ? "extra" : b.runs === 6 ? "six"
      : b.runs === 4 ? "four" : b.runs === 0 ? "dot" : "run";
    const big = { idle: b.over ? "FINISHED" : "READY", wicket: "WICKET!", extra: "EXTRA", six: "SIX!", four: "FOUR!",
                  dot: "DOT BALL", run: b.runs === 1 ? "1 RUN" : b.runs + " RUNS" }[kind];
    const box = $("event");
    box.className = "event " + kind;
    void box.offsetWidth;                       // restart the pop animation on every ball
    box.classList.add("pop");
    animateScene(b, kind, started);
    $("event-big").textContent = big;
    $("event-who").textContent = started ? b.who : b.over ? data.result
      : stage === "first" ? "Press play to start the first innings" : "Press play to start the chase";
    const change = stage === "chase" ? b.p - prev.p : 0;
    $("event-delta").textContent = started && Math.abs(change) >= 0.005
      ? `${change > 0 ? "▲" : "▼"} ${data.chasing.code} chance ${signed(change)}` : "";

    // This over: the balls bowled so far, then empty circles up to six.
    const dots = [];
    if (started) for (let k = i; k > 0 && balls[k].ovn === b.ovn; k--) dots.unshift(balls[k]);
    const nodes = dots.map((d, n) => {
      const cls = d.wicket ? "wicket" : !d.legal ? "extra" : d.runs === 6 ? "six" : d.runs === 4 ? "four" : d.runs === 0 ? "dot" : "run";
      const text = d.wicket ? "W" : !d.legal ? d.runs + "+" : d.runs === 0 ? "·" : String(d.runs);
      const node = el("i", cls + (n === dots.length - 1 ? " latest" : ""), text);
      node.title = d.event;
      return node;
    });
    const legalSoFar = dots.filter((d) => d.legal).length;
    for (let k = legalSoFar; k < 6; k++) nodes.push(el("i", "empty", ""));
    $("dots").replaceChildren(...nodes);
    $("over-label").textContent = started ? `This over (over ${b.ovn + 1})` : "This over";

    for (const name of ["runs-row", "runs-track", "prog-hint"]) $(name).hidden = stage === "first";   // no target yet
    const need = Math.max(b.need, 0);
    $("runs-text").textContent = `${b.score} of ${data.target}` + (need ? ` · ${need} to win` : " · target reached");
    $("runs-fill").style.width = Math.min(100, (b.score / data.target) * 100) + "%";
    $("balls-text").textContent = `${120 - b.left} of 120`;
    $("balls-fill").style.width = ((120 - b.left) / 120) * 100 + "%";
  }

  function updateButtons() {
    const b = balls[Math.min(last, Math.floor(pos))];
    $("play").setAttribute("aria-label", playing ? "Pause" : "Play");
    $("play").classList.toggle("is-playing", playing);
    $("play-text").textContent = playing ? "Pause" : pos >= last ? (stage === "first" ? "Start the chase" : "Watch again") : "Play";
    for (const name of ["whatif", "ask"]) {
      $(name).disabled = playing || !b.canAsk;
      $(name).title = playing ? "Pause first" : b.canAsk ? "" : "Available once the chase is under way";
    }
    for (const button of root.querySelectorAll("[data-speed]")) {
      button.setAttribute("aria-pressed", String(Number(button.dataset.speed) === speed));
    }
  }

  // ---- Switching between the two innings ----
  function switchStage(next) {
    pause();
    closeQuestion();
    positions[stage] = pos;
    stage = next;
    balls = stage === "first" ? first : chase;
    last = balls.length - 1;
    pos = positions[stage];
    shown = -1;
    highlighted = null;
    applyStage();
    render();
  }

  // Everything that only belongs to one innings is shown or hidden here.
  function applyStage() {
    const inFirst = stage === "first";
    // The batter's shirt is the batting team's colour; the bowler and keeper wear the other team's.
    root.style.setProperty("--chasing", (inFirst ? data.first.team : data.chasing).colour);
    root.style.setProperty("--defending", (inFirst ? data.chasing : data.defending).colour);
    for (const name of ["win-h", "win-card"]) $(name).hidden = inFirst;
    for (const name of ["target", "need", "rrr"]) $(name).parentElement.hidden = inFirst;
    $("momentum").hidden = inFirst;
    $("calls").closest("label").hidden = inFirst;
    for (const button of root.querySelectorAll("[data-stage]")) button.setAttribute("aria-pressed", String(button.dataset.stage === stage));
    drawTimeline();
  }

  // Marks under the timeline: wickets, key moments (chase only) and every fifth over.
  function drawTimeline() {
    $("scrubber").max = last;
    const place = (node, i) => { node.style.left = (i / last) * 100 + "%"; return node; };
    $("marks").replaceChildren(
      ...balls.flatMap((b, i) => (b.wicket ? [place(el("i", "wicket"), i)] : [])),
      ...(stage === "chase" ? data.moments.filter((m) => !chase[m.i].wicket).map((m) => place(el("i", "key"), m.i)) : []));
    $("ticks").replaceChildren(...[0, 5, 10, 15, 20].flatMap((over) => {
      const i = balls.findIndex((b) => b.x >= over);
      return i < 0 ? [] : [place(el("span", "", over === 0 ? "Start" : `${over} ov`), i)];
    }));
  }

  // ---- Playing ----
  function tick(now) {
    if (!playing) return;
    // If the tab was in the background, `now` jumps; never move more than a quarter second.
    // The first frame can be stamped just before Play was pressed, so never move backwards either.
    const seconds = Math.max(0, Math.min(0.25, (now - lastTime) / 1000));
    lastTime = now;
    const before = Math.floor(pos);
    pos = Math.min(last, pos + seconds * BALLS_PER_SECOND * speed);

    const stop = stage === "chase" && $("calls").checked && data.calls.find((c) => c.i > before && c.i <= pos && !(c.i in calls));
    if (stop) { pos = stop.i; pause(); render(); ask(stop); return; }
    if (pos >= last) pause();
    render();
    if (playing) frame = requestAnimationFrame(tick);
  }
  function play() {
    if (asking) return;                       // answer (or skip) the question first
    if (stage === "first" && pos >= last) { positions.chase = 0; calls = {}; switchStage("chase"); }   // after the innings break
    else if (pos >= last) { pos = 0; calls = {}; }
    highlighted = null;
    playing = true;
    lastTime = performance.now();
    frame = requestAnimationFrame(tick);
    updateButtons();
  }
  function pause() {
    playing = false;
    cancelAnimationFrame(frame);
    updateButtons();
  }
  function goTo(i, highlight = null) {
    pause();
    closeQuestion();
    pos = Math.max(0, Math.min(last, i));
    highlighted = highlight;
    render();
    updateButtons();
  }

  // ---- "Make your call" ----
  function ask(stop) {
    asking = stop;
    $("question-text").textContent = `After ${stop.over} overs: who wins from here?`;
    $("question").hidden = false;
    $("pick-chasing").focus();
  }
  function closeQuestion() { asking = null; $("question").hidden = true; }
  function answer(pick) {
    if (pick) calls[asking.i] = pick;
    else calls[asking.i] = "skipped";
    closeQuestion();
    play();
  }
  function showCalls() {
    const list = $("call-list");
    list.replaceChildren();
    const winner = data.chaseWon ? "chasing" : "defending";
    const made = data.calls.filter((c) => calls[c.i] && calls[c.i] !== "skipped");
    $("call-card").hidden = made.length === 0;
    for (const c of made) {
      const p = chase[c.i].p, model = p >= 0.5 ? "chasing" : "defending";
      const mark = (pick) => `${data[pick].code} ${pick === winner ? "✓" : "✗"}`;
      const row = el("tr");
      row.append(el("td", "", `After ${c.over} overs`), el("td", "", mark(calls[c.i])),
                 el("td", "", `${mark(model)} (${percent(Math.max(p, 1 - p))})`));
      list.append(row);
    }
  }

  // ---- Share ----
  async function share() {
    const i = stage === "chase" ? Math.floor(pos) : 0;
    // Streamlit Cloud adds "/~/+" to the address inside the app; visitors need it without.
    const link = `${location.origin}${location.pathname.replace("/~/+", "")}?match=${data.id}&ball=${i}`;
    try {
      await navigator.clipboard.writeText(link);
      $("share-text").textContent = "Link copied!";
    } catch {                                  // some browsers block copying: show the link instead
      $("link").hidden = false;
      $("link").value = link;
      $("link").select();
    }
    setTimeout(() => { $("share-text").textContent = "Share moment"; }, 2000);
  }

  // ---- Fill in the parts that stay the same for the whole match ----
  for (const side of ["chasing", "defending"]) {
    $(side).textContent = data[side].name;
    $("pick-" + side).textContent = data[side].name;
    $("pick-" + side).style.borderColor = data[side].colour;
  }
  $("bar-left").style.background = data.chasing.colour;
  $("runs-fill").style.background = data.chasing.colour;
  // Spectators sitting in rows on the stand, wearing the two teams' colours and some plain shirts.
  const shirts = [data.chasing.colour, data.defending.colour, "#C9D3CD", "#6E8177", data.chasing.colour, data.defending.colour, "#2E3D36"];
  const skins = ["#E0AC82", "#C68B63", "#8D5A3B", "#F0C8A0"];
  const people = [];
  for (let row = 0; row < 4; row++) {
    const base = 34 + row * 18;
    people.push(shape("rect", { x: 0, y: base - 2, width: 800, height: 18, fill: ["#0F1A15", "#12201A", "#152620", "#182B24"][row] }));
    for (let col = 0; col < 51; col++) {
      const cx = col * 16 + (row % 2) * 8 + ((col * 5 + row) % 3), jitter = (col * 7 + row * 3) % 3;
      people.push(shape("rect", { x: cx - 6.5, y: base - 11 + jitter, width: 13, height: 14, rx: 5, fill: shirts[(col * 3 + row * 2) % shirts.length], opacity: 0.85 }));
      people.push(shape("circle", { cx, cy: base - 15.5 + jitter, r: 4.6, fill: skins[(col + row * 3) % skins.length] }));
    }
  }
  $("crowd").replaceChildren(...people);
  $("target").textContent = data.target;
  $("result-text").textContent = data.result;
  $("chips").replaceChildren(...data.moments.map((m) => {
    const chip = el("button", "chip " + m.tone, `${chase[m.i].ball} ${m.label} ${signed(m.change)}`);
    on(chip, "click", () => goTo(m.i, m.i));
    return chip;
  }));

  // ---- Innings tabs ----
  if (first) {
    root.querySelector('[data-stage="first"]').textContent = `1st innings · ${data.first.team.name}`;
    root.querySelector('[data-stage="chase"]').textContent = `2nd innings · ${data.chasing.name}`;
    for (const button of root.querySelectorAll("[data-stage]")) {
      on(button, "click", () => { if (button.dataset.stage !== stage) switchStage(button.dataset.stage); });
    }
  } else {
    $("stages").hidden = true;
  }

  // ---- Controls ----
  on($("play"), "click", () => (playing ? pause() : play()));
  on($("back"), "click", () => goTo(Math.ceil(pos) - 1));
  on($("forward"), "click", () => goTo(Math.floor(pos) + 1));
  on($("restart"), "click", () => { calls = {}; goTo(0); });
  on($("instant"), "click", () => goTo(last));
  on($("scrubber"), "input", (e) => goTo(Number(e.target.value)));
  for (const button of root.querySelectorAll("[data-speed]")) {
    on(button, "click", () => { speed = Number(button.dataset.speed); updateButtons(); });
  }
  on($("pick-chasing"), "click", () => answer("chasing"));
  on($("pick-defending"), "click", () => answer("defending"));
  on($("pick-skip"), "click", () => answer(null));
  on($("share"), "click", share);
  // The only messages that go back to Python: "open What-If at this ball" and "ask the chat about it".
  on($("whatif"), "click", () => setTriggerValue("what_if", Math.floor(pos)));
  on($("ask"), "click", () => setTriggerValue("ask", Math.floor(pos)));

  on(document, "keydown", (e) => {
    const target = e.composedPath()[0];
    const tag = target.tagName;
    if (e.ctrlKey || e.metaKey || e.altKey || tag === "TEXTAREA" || (tag === "INPUT" && target.type !== "checkbox")
        || target.closest?.('[role="combobox"], [role="dialog"], [role="listbox"]')) return;
    if (e.key === "ArrowLeft") goTo(Math.ceil(pos) - 1);
    else if (e.key === "ArrowRight") goTo(Math.floor(pos) + 1);
    else if (e.key === " " && !["BUTTON", "A", "INPUT", "SUMMARY"].includes(tag)) playing ? pause() : play();
    else return;
    e.preventDefault();                        // stop the page scrolling
  });

  // ---- Tooltip: the ball nearest to the mouse, among those already shown ----
  on($("chartbox"), "pointermove", (e) => {
    const box = chart.getBoundingClientRect();
    const mx = e.clientX - box.left, my = e.clientY - box.top;
    let best = 0, bestDistance = Infinity;
    for (let i = 0; i <= Math.floor(pos); i++) {
      // Sideways distance counts most; height only separates balls at the same spot (wides).
      const d = Math.abs(x(balls[i]) - mx) * 10 + Math.abs(y(balls[i].p) - my);
      if (d < bestDistance) { bestDistance = d; best = i; }
    }
    const b = balls[best], tip = $("tip");
    tip.replaceChildren(el("b", "", percent(b.p, b.over)),
      el("span", "", best === 0 ? "Before the first ball" : `Over ${b.ball} · ${b.who}`),
      el("span", "", best === 0 ? "" : b.event),
      el("span", "", b.over ? "" : `${b.need} needed off ${b.left}`));
    tip.hidden = false;
    tip.style.left = Math.min(Math.max(x(b), 95), width - 95) + "px";
    const above = y(b.p) - tip.offsetHeight - 14;             // below the ball if there's no room above
    tip.style.top = (above > 0 ? above : y(b.p) + 14) + "px";
  });
  on($("chartbox"), "pointerleave", () => { $("tip").hidden = true; });

  // ---- Start ----
  closeQuestion();
  if (!saved && data.highlight !== null) highlighted = data.highlight;
  const resize = new ResizeObserver(() => { drawChart(); render(); });
  resize.observe($("chartbox"));
  drawChart();
  applyStage();
  render();
  updateButtons();

  // Streamlit calls this when the player leaves the page.
  return () => { pause(); off.abort(); resize.disconnect(); };
}
