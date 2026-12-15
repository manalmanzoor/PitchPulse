// app/ui/replay_player.js
// The replay player. Python sends the whole match once (see replay_player.py); everything
// after that happens here in the browser, so playback never waits for Python.
//
// The one idea to understand: `pos` is where we are in the match, as a decimal number.
// pos = 12.4 means "40% of the way from ball 12 to ball 13". Playing just makes `pos` grow
// a little on every screen refresh, and render() draws whatever `pos` says.

const CHART_HEIGHT = 380;
const PAD = { left: 44, right: 14, top: 14, bottom: 34 };
const BALLS_PER_SECOND = 2;            // at 1x speed
const SVG = "http://www.w3.org/2000/svg";

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const root = parentElement.querySelector(".player");
  const $ = (name) => root.querySelector(`[data-el="${name}"]`);
  const balls = data.balls;
  const last = balls.length - 1;

  // Streamlit may call this function again for the same match. Carry on where we were.
  const saved = root._saved && root._saved.id === data.id ? root._saved : null;
  let pos = saved ? saved.pos : data.start;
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
      const mark = shape("circle", { cx: x(balls[m.i]), cy: y(balls[m.i].p), r: 11, class: "moment" }, chart);
      return { i: m.i, mark };
    });
    wicketMarks = balls.map((b, i) => {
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

    if (i !== shown) { shown = i; renderBall(i); }       // the words only change once per ball
    root._saved = { id: data.id, pos, calls, speed };
  }

  function renderBall(i) {
    const b = balls[i];
    $("scrubber").value = i;
    $("scrubber").style.setProperty("--done", (i / last) * 100 + "%");
    $("scrubber").setAttribute("aria-valuetext", `Over ${b.ball}, ${percent(b.p, b.over)}`);
    $("position").textContent = i === 0 ? "Before the first ball" : `Over ${b.ball}`;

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

  function updateButtons() {
    const b = balls[Math.min(last, Math.floor(pos))];
    $("play").setAttribute("aria-label", playing ? "Pause" : "Play");
    $("play").classList.toggle("is-playing", playing);
    $("play-text").textContent = playing ? "Pause" : pos >= last ? "Watch again" : "Play";
    for (const name of ["whatif", "ask"]) {
      $(name).disabled = playing || !b.canAsk;
      $(name).title = playing ? "Pause first" : b.canAsk ? "" : "Available once the chase is under way";
    }
    for (const button of root.querySelectorAll("[data-speed]")) {
      button.setAttribute("aria-pressed", String(Number(button.dataset.speed) === speed));
    }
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

    const stop = $("calls").checked && data.calls.find((c) => c.i > before && c.i <= pos && !(c.i in calls));
    if (stop) { pos = stop.i; pause(); render(); ask(stop); return; }
    if (pos >= last) pause();
    render();
    if (playing) frame = requestAnimationFrame(tick);
  }
  function play() {
    if (asking) return;                       // answer (or skip) the question first
    if (pos >= last) { pos = 0; calls = {}; }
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
      const p = balls[c.i].p, model = p >= 0.5 ? "chasing" : "defending";
      const mark = (pick) => `${data[pick].code} ${pick === winner ? "✓" : "✗"}`;
      const row = el("tr");
      row.append(el("td", "", `After ${c.over} overs`), el("td", "", mark(calls[c.i])),
                 el("td", "", `${mark(model)} (${percent(Math.max(p, 1 - p))})`));
      list.append(row);
    }
  }

  // ---- Share ----
  async function share() {
    const i = Math.floor(pos);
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
  $("bar").style.background = data.defending.colour;
  $("target").textContent = data.target;
  $("result-text").textContent = data.result;
  $("scrubber").max = last;
  // Marks under the timeline: wickets, key moments and every fifth over.
  const place = (node, i) => { node.style.left = (i / last) * 100 + "%"; return node; };
  $("marks").replaceChildren(
    ...balls.flatMap((b, i) => (b.wicket ? [place(el("i", "wicket"), i)] : [])),
    ...data.moments.filter((m) => !balls[m.i].wicket).map((m) => place(el("i", "key"), m.i)));
  $("ticks").replaceChildren(...[0, 5, 10, 15, 20].flatMap((over) => {
    const i = balls.findIndex((b) => b.x >= over);
    return i < 0 ? [] : [place(el("span", "", over === 0 ? "Start" : `${over} ov`), i)];
  }));
  $("chips").replaceChildren(...data.moments.map((m) => {
    const chip = el("button", "chip " + m.tone, `${balls[m.i].ball} ${m.label} ${signed(m.change)}`);
    on(chip, "click", () => goTo(m.i, m.i));
    return chip;
  }));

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
  render();
  updateButtons();

  // Streamlit calls this when the player leaves the page.
  return () => { pause(); off.abort(); resize.disconnect(); };
}
