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

// The fixed part of the match animation: sky, roof, floodlights, stands, boards, outfield and pitch.
// Empty layers (data-layer) are filled by buildScene(): the crowd, the flags, the players and the ball.
const STADIUM = `
<defs>
  <linearGradient id="pp-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#020A07"/><stop offset=".6" stop-color="#05190F"/><stop offset="1" stop-color="#0A2C1E"/></linearGradient>
  <radialGradient id="pp-flood"><stop offset="0" stop-color="#F4FFF7" stop-opacity=".95"/><stop offset=".18" stop-color="#D7F7E2" stop-opacity=".4"/><stop offset="1" stop-color="#D7F7E2" stop-opacity="0"/></radialGradient>
  <linearGradient id="pp-beam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#E8FFF0" stop-opacity=".09"/><stop offset="1" stop-color="#E8FFF0" stop-opacity="0"/></linearGradient>
  <linearGradient id="pp-stand" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#04140D"/><stop offset="1" stop-color="#0C2C1F"/></linearGradient>
  <linearGradient id="pp-grass" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1D7047"/><stop offset=".45" stop-color="#196440"/><stop offset="1" stop-color="#0F4A2D"/></linearGradient>
  <pattern id="pp-mow" width="110" height="420" patternUnits="userSpaceOnUse" patternTransform="skewX(-28)"><rect width="55" height="420" fill="#fff" opacity=".04"/></pattern>
  <linearGradient id="pp-pitch" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#D3BE89"/><stop offset="1" stop-color="#B49C64"/></linearGradient>
  <radialGradient id="pp-wear"><stop offset="0" stop-color="#977E4B" stop-opacity=".6"/><stop offset="1" stop-color="#977E4B" stop-opacity="0"/></radialGradient>
  <radialGradient id="pp-vignette" cx=".5" cy=".55" r=".78"><stop offset=".62" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".55"/></radialGradient>
  <linearGradient id="pp-top" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000" stop-opacity=".55"/><stop offset="1" stop-color="#000" stop-opacity="0"/></linearGradient>
  <radialGradient id="pp-ball" cx=".35" cy=".35" r=".75"><stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#D3D8D0"/></radialGradient>
  <linearGradient id="pp-board" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0F3B28"/><stop offset="1" stop-color="#082317"/></linearGradient>
  <linearGradient id="pp-sheen" x1="0" x2="1"><stop offset="0" stop-color="#B7F06A" stop-opacity="0"/><stop offset=".5" stop-color="#B7F06A" stop-opacity=".22"/><stop offset="1" stop-color="#B7F06A" stop-opacity="0"/></linearGradient>
  <clipPath id="pp-boards-clip"><rect x="0" y="214" width="960" height="16"/></clipPath>
  <path id="pp-band-text" d="M0 129 Q480 205 960 129"/>
</defs>
<rect width="960" height="420" fill="url(#pp-sky)"/>
<path d="M0 40 Q480 130 960 40 L960 214 L0 214 Z" fill="url(#pp-stand)"/>
<g data-layer="upper" class="tier upper"></g>
<path d="M0 120 Q480 196 960 120 L960 132 Q480 208 0 132 Z" fill="#0D3423"/>
<path d="M0 120 Q480 196 960 120" fill="none" stroke="#A8DB5C" stroke-opacity=".4" stroke-width="1.2"/>
<text class="band-text"><textPath href="#pp-band-text" startOffset="2%">PITCHPULSE  ·  PAKISTAN SUPER LEAGUE  ·  PITCHPULSE  ·  PAKISTAN SUPER LEAGUE  ·  PITCHPULSE  ·  PAKISTAN SUPER LEAGUE  ·  PITCHPULSE</textPath></text>
<g data-layer="lower" class="tier lower"></g>
<g data-layer="flags"></g>
<path d="M0 0 H960 V40 Q480 130 0 40 Z" fill="#010604"/>
<path d="M0 40 Q480 130 960 40" fill="none" stroke="#163E2C" stroke-width="5"/>
<path d="M0 42 Q480 132 960 42" fill="none" stroke="#9FE3B8" stroke-opacity=".3" stroke-width="1"/>
<g class="roof-lights">
  <circle cx="120" cy="58" r="1.8"/><circle cx="240" cy="70" r="1.8"/><circle cx="360" cy="78" r="1.8"/><circle cx="480" cy="81" r="1.8"/>
  <circle cx="600" cy="78" r="1.8"/><circle cx="720" cy="70" r="1.8"/><circle cx="840" cy="58" r="1.8"/>
</g>
<polygon points="40,34 104,34 470,420 120,420" fill="url(#pp-beam)"/>
<polygon points="856,34 920,34 840,420 490,420" fill="url(#pp-beam)"/>
<circle cx="72" cy="30" r="120" fill="url(#pp-flood)" opacity=".55"/>
<circle cx="888" cy="30" r="120" fill="url(#pp-flood)" opacity=".55"/>
<g class="tower" transform="translate(72 30) rotate(-6)">
  <rect x="-34" y="-16" width="68" height="30" rx="4"/>
  <circle cx="-22" cy="-6" r="5"/><circle cx="-7" cy="-6" r="5"/><circle cx="8" cy="-6" r="5"/><circle cx="23" cy="-6" r="5"/>
  <circle cx="-22" cy="6" r="5"/><circle cx="-7" cy="6" r="5"/><circle cx="8" cy="6" r="5"/><circle cx="23" cy="6" r="5"/>
</g>
<g class="tower" transform="translate(888 30) rotate(6)">
  <rect x="-34" y="-16" width="68" height="30" rx="4"/>
  <circle cx="-22" cy="-6" r="5"/><circle cx="-7" cy="-6" r="5"/><circle cx="8" cy="-6" r="5"/><circle cx="23" cy="-6" r="5"/>
  <circle cx="-22" cy="6" r="5"/><circle cx="-7" cy="6" r="5"/><circle cx="8" cy="6" r="5"/><circle cx="23" cy="6" r="5"/>
</g>
<rect y="214" width="960" height="16" fill="url(#pp-board)"/>
<g clip-path="url(#pp-boards-clip)"><rect class="sheen" x="-240" y="214" width="240" height="16" fill="url(#pp-sheen)"/></g>
<line x1="0" y1="214.5" x2="960" y2="214.5" stroke="#A8DB5C" stroke-opacity=".55"/>
<g class="board-text"><text x="90" y="225.5">PITCHPULSE</text><text x="330" y="225.5">BALL BY BALL</text><text x="570" y="225.5">PITCHPULSE</text><text x="810" y="225.5">WIN PROBABILITY</text></g>
<rect y="230" width="960" height="190" fill="url(#pp-grass)"/>
<rect y="230" width="960" height="190" fill="url(#pp-mow)"/>
<rect y="230" width="960" height="9" fill="#000" opacity=".22"/>
<ellipse cx="480" cy="368" rx="450" ry="94" fill="none" stroke="#fff" stroke-opacity=".16" stroke-width="1.5" stroke-dasharray="3 9"/>
<path d="M0 251 Q480 235 960 251" fill="none" stroke="#000" stroke-opacity=".3" stroke-width="3" transform="translate(0 1.5)"/>
<path d="M0 251 Q480 235 960 251" fill="none" stroke="#E6F1EA" stroke-opacity=".85" stroke-width="2.2"/>
<path data-layer="rope-flash" d="M0 251 Q480 235 960 251" fill="none" stroke="#C9F28A" stroke-width="5" opacity="0"/>
<polygon points="170,338 790,338 828,378 132,378" fill="#000" opacity=".25" transform="translate(4 3)"/>
<polygon points="170,338 790,338 828,378 132,378" fill="url(#pp-pitch)"/>
<ellipse cx="250" cy="358" rx="70" ry="15" fill="url(#pp-wear)"/>
<ellipse cx="706" cy="358" rx="70" ry="15" fill="url(#pp-wear)"/>
<path d="M330 346 l40 3 M420 366 l34 -2 M520 350 l46 4 M600 368 l30 -3 M470 342 l22 1" stroke="#8E7647" stroke-opacity=".35" stroke-width="1" fill="none"/>
<g class="crease">
  <line x1="212" y1="338" x2="179" y2="378"/><line x1="246.9" y1="334" x2="212.1" y2="382"/>
  <line x1="190" y1="341" x2="241.8" y2="341"/><line x1="160" y1="375" x2="217.2" y2="375"/>
  <line x1="748" y1="338" x2="781" y2="378"/><line x1="713.1" y1="334" x2="747.9" y2="382"/>
  <line x1="718.2" y1="341" x2="770" y2="341"/><line x1="742.8" y1="375" x2="800" y2="375"/>
</g>
<g data-layer="people"></g>
<g data-layer="ball"></g>
<rect width="960" height="420" fill="url(#pp-vignette)" pointer-events="none"/>
<rect width="960" height="90" fill="url(#pp-top)" pointer-events="none"/>
`;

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

  // ---- Match animation: a broadcast view of each ball ----
  // buildScene() draws the stadium and the players once. animateScene() then plays one short scene for the
  // ball on screen, chosen from that ball's real data: runs off the bat, wide or no-ball, and how a wicket fell.
  // Positions are in the scene's own units: the SVG is 960 x 420 and scales with the page.
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const SPOT = {
    bowler: [236, 366], striker: [726, 368], nonStriker: [290, 350], keeper: [842, 364],
    stumpsNear: [196, 358], stumpsFar: [764, 358], fielderA: [420, 268], fielderB: [612, 262],
    release: [262, 247], bounce: [612, 360], bat: [701, 338], gloves: [817, 323],
  };
  const RUN_GAP = 436;                   // how far a batter runs from one crease to the other
  let running = [], timers = [], plateStage = "", shownP = null, tween = 0;
  const scene = buildScene($("scene"));

  function buildScene(svg) {
    svg.innerHTML = STADIUM;             // the fixed drawing (see the bottom of this file); no match data in it
    const layer = (name) => svg.querySelector(`[data-layer="${name}"]`);
    const at = (parent, x, y, extra = "") => shape("g", { transform: `translate(${x} ${y}) ${extra}` }, parent);

    // The crowd: rows of people in the two teams' colours, drawn as a few long paths so it stays light.
    const shirts = [data.chasing.colour, data.defending.colour, "#1F6B45", "#2A4A3B", "#B9C6BF", data.chasing.colour,
                    data.defending.colour, "#16382A"];
    const skins = ["#C99572", "#A8724F", "#8A5A3C", "#DDB08A"];
    const crowd = [];
    const tiers = [
      { name: "upper", top: (t) => 47 + 180 * t * (1 - t), bottom: (t) => 120 + 152 * t * (1 - t), gap: 7.5, s: 0.5 },
      { name: "lower", top: (t) => 141 + 152 * t * (1 - t), bottom: () => 214, gap: 10, s: 0.74 },
    ];
    for (const tier of tiers) {
      const paths = {};
      const add = (key, d) => { (paths[key] = paths[key] || []).push(d); };
      const s = tier.s, step = 13 * s + 2, f = (n) => n.toFixed(1);
      for (let col = 0, x = 3; x < 960; col++, x += step) {
        const t = x / 960;
        for (let row = 0, y = tier.bottom(t) - 1; y > tier.top(t); row++, y -= tier.gap) {
          const cx = x + (row % 2) * step * 0.5 + ((col * 7 + row * 3) % 5) * 0.4;
          const base = y - ((col * 5 + row) % 3) * 0.6, group = (col + row) % 3, r = 3.3 * s;
          add(`${group}|${shirts[(col * 3 + row * 5) % shirts.length]}`,
              `M${f(cx - 6 * s)} ${f(base)}v${f(-8 * s)}q0 ${f(-3.5 * s)} ${f(3.5 * s)} ${f(-3.5 * s)}h${f(5 * s)}q${f(3.5 * s)} 0 ${f(3.5 * s)} ${f(3.5 * s)}v${f(8 * s)}z`);
          add(`${group}|${skins[(col + row * 2) % skins.length]}`,
              `M${f(cx - r)} ${f(base - 14.5 * s)}a${f(r)} ${f(r)} 0 1 0 ${f(2 * r)} 0a${f(r)} ${f(r)} 0 1 0 ${f(-2 * r)} 0`);
        }
      }
      const holder = layer(tier.name);
      const groups = [0, 1, 2].map((n) => shape("g", { class: `bob bob${n}` }, shape("g", {}, holder)));
      for (const [key, list] of Object.entries(paths)) {
        const [group, colour] = key.split("|");
        shape("path", { d: list.join(""), fill: colour }, groups[group]);
      }
      crowd.push(...groups.map((node) => node.parentNode));
    }
    // A few flags waving in the stands, in the two teams' colours.
    [[70, 150, data.chasing], [230, 170, data.defending], [395, 178, data.chasing], [560, 178, data.defending],
     [735, 168, data.chasing], [900, 148, data.defending]].forEach(([x, y, team], n) => {
      const flag = at(layer("flags"), x, y);
      shape("line", { x1: 0, y1: 0, x2: 0, y2: -22, class: "pole" }, flag);
      shape("path", { d: "M0 -22 h15 v10 h-15 z", fill: team.colour, class: `flag flag${n % 3}` }, flag);
    });

    // The players. Everyone is drawn facing right; the batter and the keeper are mirrored to face the bowler.
    const people = layer("people");
    const fielderA = figure(at(people, ...SPOT.fielderA, "scale(.42)"), "f", "fielder");
    const fielderB = figure(at(people, ...SPOT.fielderB, "scale(-.42 .42)"), "f", "fielder");
    const nonRun = shape("g", {}, at(people, ...SPOT.nonStriker));
    const nonFace = shape("g", { class: "rot" }, shape("g", { transform: "scale(.9)" }, nonRun));
    const nonStriker = figure(nonFace, "b", "batter", { torso: 2, arms: -16, bat: -12, legF: -5, legFK: 2, legB: 7, legBK: 0 });
    const stumpsNear = stumps(people, ...SPOT.stumpsNear, -1);
    const bowlRun = shape("g", {}, at(people, ...SPOT.bowler));
    const bowler = figure(bowlRun, "f", "bowler");
    const keeperBody = shape("g", {}, at(people, ...SPOT.keeper));
    const keeper = figure(shape("g", { transform: "scale(-1 1)" }, keeperBody), "f", "keeper");
    const stumpsFar = stumps(people, ...SPOT.stumpsFar, 1);
    const strikeRun = shape("g", {}, at(people, ...SPOT.striker));
    const strikeFace = shape("g", { class: "rot", transform: "scale(-1 1)" }, strikeRun);
    const strikeStep = shape("g", {}, strikeFace);
    const striker = figure(strikeStep, "b", "batter");

    // The ball, a short trail behind it, and its shadow on the grass.
    const ballLayer = layer("ball");
    const shadow = shape("ellipse", { rx: 6, ry: 2, class: "ball-shadow" }, ballLayer);
    const trail = [0.34, 0.2, 0.1].map((o) => shape("circle", { r: 4.6, class: "ball-ghost" }, shape("g", { opacity: o }, ballLayer)));
    const ball = shape("circle", { r: 5.2, class: "ball" }, ballLayer);
    return { crowd, fielderA, fielderB, nonRun, nonFace, nonStriker, stumpsNear, stumpsFar, bowlRun, bowler,
             keeperBody, keeper, strikeRun, strikeFace, strikeStep, striker, ball, trail, shadow, ropeFlash: layer("rope-flash") };
  }

  // One cricketer facing right, feet at (0, 0). side "b" wears the batting team's kit, "f" the fielding team's.
  // Each joint is a group an animation can turn; `rest` changes the standing pose.
  function figure(parent, side, look, rest = {}) {
    const pose = { ...{
      batter: { legB: 14, legBK: -10, legF: -16, legFK: 14, torso: 10, arms: 0, bat: 18 },
      bowler: { legB: 6, legBK: 4, legF: -6, legFK: 4, torso: 3, lead: -8, arm: 10 },
      fielder: { legB: 10, legBK: 14, legF: -14, legFK: 18, torso: 16, lead: -24, arm: -18 },
      keeper: { legB: -58, legBK: 108, legF: -68, legFK: 116, torso: 40, arms: -38 },
    }[look], ...rest };
    const J = { rest: pose };
    const joint = (p, x, y, name, extra = "") => (J[name] = shape("g", { class: "rot " + extra, transform: `rotate(${pose[name] || 0})` },
                                                    shape("g", { transform: `translate(${x} ${y})` }, p)));
    const line = (p, x1, y1, x2, y2, cls, w) => shape("line", { x1, y1, x2, y2, class: "limb " + cls, "stroke-width": w }, p);
    const hipY = look === "keeper" ? -36 : -62;
    shape("ellipse", { cx: look === "keeper" ? 8 : 0, cy: 1, rx: 26, ry: 4.5, class: "shadow" }, parent);

    const leg = (name, far) => {
      const hip = joint(parent, far ? -3 : 3, hipY, name, far ? "far" : "");
      line(hip, 0, 0, 0, 31, side + "ds", 12);
      const knee = joint(hip, 0, 31, name + "K");
      line(knee, 0, 0, 0, 28, side + "ds", 10.5);
      if (look === "batter" || look === "keeper") shape("rect", { x: -6.8, y: -8, width: 14, height: 36, rx: 5.5, class: "pad" }, knee);
      shape("path", { d: "M-5.5 25 h10.5 q6 0 6.5 4.6 v1.6 h-17 z", class: "shoe" }, knee);
    };
    const arm = (p, name, x, far, ballInHand) => {
      const shoulder = joint(p, x, -39, name, far ? "far" : "");
      line(shoulder, 0, 0, 0, 14, side + "s", 8.5);
      line(shoulder, 0, 14, 0, 31, "skins", 6.4);
      shape("circle", { cx: 0, cy: 33, r: 3.8, class: "skin" }, shoulder);
      if (ballInHand) J.handBall = shape("circle", { cx: 1, cy: 35.5, r: 3.6, class: "hand-ball" }, shoulder);
    };

    leg("legB", true);
    leg("legF", false);
    const torso = joint(parent, 0, hipY + 2, "torso");
    if (look === "bowler" || look === "fielder") arm(torso, "lead", 5, true);
    shape("path", { d: "M-9.5 2 L-12 -30 Q-11.5 -42 -1 -43.5 L4 -43.5 Q12.5 -42 13 -32 L10.5 2 Z", class: side + "f" }, torso);
    shape("path", { d: "M-9.5 2 L-12 -30 Q-11.5 -42 -3 -43.5 L-1.5 2 Z", class: "shade" }, torso);
    shape("path", { d: "M-1 -42.5 Q4.5 -39 10 -41.5", class: "trim" }, torso);
    shape("rect", { x: -2.6, y: -50, width: 6.4, height: 9, rx: 2, class: "skin" }, torso);
    if (look === "batter" || look === "keeper") {
      const kit = "helmet-" + side;
      shape("ellipse", { cx: 5, cy: -57, rx: 6.8, ry: 8.4, class: "skin" }, torso);
      shape("path", { d: "M-10 -54 Q-11 -70.5 2 -70.5 Q13.5 -70.5 13.5 -59 L13.5 -57 L1 -56 L-10 -52 Z", class: kit }, torso);
      shape("path", { d: "M8.5 -61.5 L18.5 -59.5 L13 -57.2 Z", class: kit }, torso);
      shape("path", { d: "M11 -56.5 v9 M14.5 -56.5 v7.5 M8.5 -50.5 h7.5 M9 -53.5 h8", class: "grille" }, torso);
    } else {
      shape("circle", { cx: 2.5, cy: -57, r: 8.6, class: "skin" }, torso);
      shape("path", { d: "M-6.5 -56 Q-7 -62 -3 -64 Q-6 -60 -5 -55 Z", class: "hair" }, torso);
      shape("path", { d: "M-7 -59 Q-6 -68 2.5 -68 Q10.5 -68 11 -60 Z", class: side + "f" }, torso);
      shape("path", { d: "M8.5 -61.5 L18 -59.8 Q14 -58 9 -58.8 Z", class: side + "f" }, torso);
      shape("circle", { cx: -1, cy: -56, r: 1.9, class: "ear" }, torso);
    }
    if (look === "batter" || look === "keeper") {
      const arms = joint(torso, 4, -38, "arms");
      line(arms, 0, 0, 5, 15, side + "s", 8.5);
      line(arms, 5, 15, 9, 29, "skins", 6.4);
      if (look === "batter") {
        const bat = joint(arms, 9, 30, "bat");
        shape("path", { d: "M-4.7 14 h9.4 v40 q0 6.5 -4.7 7.5 q-4.7 -1 -4.7 -7.5 z", class: "bat" }, bat);
        shape("line", { x1: 3, y1: 17, x2: 3, y2: 52, class: "bat-edge" }, bat);
        shape("line", { x1: 0, y1: -3, x2: 0, y2: 15, class: "grip" }, bat);
        shape("circle", { cx: 0, cy: 0, r: 5.3, class: "glove" }, bat);
      } else {
        shape("circle", { cx: 10, cy: 31, r: 6.8, class: "glove big" }, arms);
      }
    } else {
      arm(torso, "arm", -2, false, look === "bowler");
    }
    return J;
  }

  // Three stumps and two bails on the crease. lean: which way the crease runs in the picture.
  function stumps(parent, x, y, lean) {
    const set = shape("g", { transform: `translate(${x} ${y})` }, parent);
    shape("path", { d: `M${-4 * lean} 5 l${30 * lean} 6 l1 -3 l${-28 * lean} -6 z`, class: "stump-shadow" }, set);
    const body = shape("g", { class: "rot" }, set);
    for (const k of [-1, 0, 1]) {
      const sx = k * 4.2 * lean, sy = k * 4.8;
      shape("line", { x1: sx, y1: sy, x2: sx, y2: sy - 58, class: "stump" }, body);
      shape("line", { x1: sx, y1: sy - 31, x2: sx, y2: sy - 25, class: "stump-band" }, body);
    }
    const bails = shape("g", { class: "rot" }, body);
    shape("line", { x1: -4.2 * lean, y1: -62.8, x2: 0, y2: -58, class: "bail" }, bails);
    shape("line", { x1: 0, y1: -58, x2: 4.2 * lean, y2: -53.2, class: "bail" }, bails);
    return { body, bails, lean };
  }

  // ---- Playing one ball ----
  const R = (deg, offset) => (offset === undefined ? { transform: `rotate(${deg}deg)` } : { transform: `rotate(${deg}deg)`, offset });
  const M = (x, y, offset) => ({ transform: `translate(${x}px, ${y}px)`, offset });

  // What the animation shows, from the ball's own data. The batter's runs decide the shot; extras that
  // were run (byes, leg-byes, wides) are shown as the ball getting past the batter.
  function sceneKind(b) {
    if (b.wicket) return "wicket";
    if (b.wide) return b.runs > 1 ? "wide-run" : "wide";
    if (b.bat === 6) return "six";
    if (b.bat === 4) return "four";
    if (b.bat > 0) return "run";
    const extras = b.legal ? b.runs : b.runs - 1;          // a no-ball's own run is not run between the wickets
    if (extras >= 4) return "byes-four";
    if (extras > 0) return "byes";
    return "dot";
  }
  function runsRun(b) {
    const ran = b.bat > 0 ? b.bat : b.legal ? b.runs : b.runs - 1;
    return Math.max(0, Math.min(3, ran));
  }
  const HOW = ["caught", "bowled", "lbw", "run out", "stumped", "caught and bowled", "hit wicket"];

  // The headline and the line under it in the notification after each ball.
  function headline(b) {
    const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "S"}`;
    const who = `${b.bowler} to ${b.batter}`;
    if (b.wicket) return ["WICKET", "wicket", `${b.out || b.batter}${b.how ? " · " + (b.how === "lbw" ? "LBW" : b.how) : ""} · ${b.bowler}`];
    if (b.wide) return ["WIDE", "extra", `${who} · ${b.runs} run${b.runs === 1 ? "" : "s"}`];
    if (!b.legal) return ["NO BALL", "extra", `${who} · ${b.runs} run${b.runs === 1 ? "" : "s"}`];
    if (b.bat === 6) return ["SIX", "six", who];
    if (b.bat === 4) return ["FOUR", "four", who];
    if (b.bat > 0) return [plural(b.bat, "RUN"), "run", who];
    if (b.runs > 0) return [plural(b.runs, "EXTRA"), "extra", who];
    return ["DOT BALL", "dot", who];
  }

  function animateScene(i) {
    running.forEach((a) => a.cancel());
    timers.forEach(clearTimeout);
    running = []; timers = [];
    for (const set of [scene.stumpsNear, scene.stumpsFar]) set.bails.classList.remove("on");
    const b = balls[i];
    const started = i > 0 && Boolean(b.batter);                // a real delivery, including the last one of the innings
    const names = started ? b : balls[Math.min(1, last)];       // before the first ball, show who opens
    $("name-bowler").textContent = names.bowler;
    $("name-batter").textContent = names.batter;
    updatePlates();
    if (!started || reduceMotion) { updateHud(i, started); return; }

    // One scene lasts as long as one ball takes at the chosen speed, or a little longer when stepping.
    const D = Math.max(260, playing ? (1000 / (BALLS_PER_SECOND * speed)) * 0.96 : 1700);
    const go = (node, frames, options = {}) => {
      const a = node.animate(frames, { duration: D, fill: "both", ...options });
      running.push(a);
      return a;
    };
    // An animation that only starts at fraction `from` of the scene and then holds its last frame.
    const goFrom = (node, from, frames) => go(node, frames, { delay: from * D, duration: (1 - from) * D, fill: "forwards" });
    const later = (fraction, fn) => timers.push(setTimeout(fn, D * fraction));
    const kind = sceneKind(b);
    const how = b.wicket ? (HOW.includes(b.how) ? b.how : "bowled") : "";
    const side = i % 2 === 0 ? 1 : -1;            // varies where the ball goes; never what happened
    const S = scene;

    // 1. The bowler: run-up, gather, delivery and follow-through.
    go(S.bowlRun, [{ ...M(-215, 0, 0), opacity: 0 }, { ...M(-200, 0, 0.05), opacity: 1 }, { ...M(-34, 0, 0.3), opacity: 1 },
                   { ...M(-14, -7, 0.34), opacity: 1 }, { ...M(-4, 0, 0.38), opacity: 1 }, { ...M(0, 0, 0.4), opacity: 1 },
                   { ...M(14, 4, 0.55), opacity: 1 }, { ...M(16, 4, 1), opacity: 1 }]);
    go(S.bowler.torso, [R(10, 0), R(12, 0.3), R(-14, 0.35), R(18, 0.4), R(30, 0.52), R(12, 0.75), R(5, 1)]);
    go(S.bowler.arm, [R(-30, 0), R(40, 0.08), R(-30, 0.16), R(40, 0.24), R(20, 0.3), R(110, 0.35), R(212, 0.4), R(330, 0.47), R(385, 0.56), R(370, 1)]);
    go(S.bowler.lead, [R(40, 0), R(-30, 0.08), R(40, 0.16), R(-30, 0.24), R(100, 0.31), R(205, 0.35), R(150, 0.4), R(55, 0.47), R(-8, 0.7), R(-8, 1)]);
    go(S.bowler.handBall, [{ opacity: 1, offset: 0 }, { opacity: 1, offset: 0.395 }, { opacity: 0, offset: 0.4 }, { opacity: 0, offset: 1 }]);
    go(S.bowler.legF, [R(-6, 0), R(-6, 0.3), R(-30, 0.35), R(-34, 0.4), R(-12, 0.55), R(-6, 1)]);
    go(S.bowler.legB, [R(6, 0), R(6, 0.3), R(30, 0.35), R(44, 0.42), R(10, 0.58), R(6, 1)]);
    go(S.bowler.legBK, [R(4, 0), R(4, 0.3), R(30, 0.36), R(70, 0.44), R(12, 0.6), R(4, 1)]);
    strides(S.bowler, 0, 0.3, D * 0.075, D, go);         // made last, so the run-up strides win while they last

    // 2. The batter: a still stance, the backlift, then the shot this ball needs.
    const wicketShot = { bowled: "miss", lbw: "pad", stumped: "miss", "run out": "push", "hit wicket": "hitwicket",
                         caught: side > 0 ? "edge" : "loft", "caught and bowled": "pushback" };
    const shot = kind === "wicket" ? wicketShot[how]
      : { six: "loft", four: "drive", run: "push", dot: side > 0 ? "defend" : "leave", wide: "leave", "wide-run": "leave",
          byes: "leave", "byes-four": "leave" }[kind];
    let keys = [[0, 10, 0, 18], [0.4, 10, 0, 18], [0.52, 6, 24, 112]];     // [offset, torso, arms, bat]
    keys.push(...{
      defend: [[0.6, 18, -8, -2], [0.82, 18, -8, -2]],
      leave: [[0.58, 4, 36, 150], [0.8, 4, 36, 150]],
      drive: [[0.6, 20, -14, -8], [0.7, 16, -68, -58], [0.86, 14, -70, -62]],
      loft: [[0.6, 16, -14, -8], [0.72, 4, -105, -100], [0.88, 4, -108, -104]],
      push: [[0.6, 16, -8, 0], [0.66, 14, -30, -28], [0.72, 12, 8, 40]],
      pushback: [[0.6, 18, -8, -2], [0.68, 16, -36, -30], [0.8, 16, -36, -30]],
      edge: [[0.6, 14, -6, 4], [0.68, 12, -24, -16], [0.8, 12, -24, -16]],
      miss: [[0.6, 14, 6, 40], [0.66, 16, -24, -18], [0.8, 16, -24, -18]],
      pad: [[0.6, 18, -6, 6], [0.68, 18, -6, 6]],
      hitwicket: [[0.56, -6, 50, 175], [0.7, 6, 20, 60]],
    }[shot]);
    if (b.wicket && how !== "run out") keys = keys.filter((k) => k[0] < 0.82).concat([[0.86, 34, 14, 44], [1, 36, 16, 46]]);   // head drops
    else if (["run", "byes", "wide-run"].includes(kind)) keys.push([0.76, 18, 6, 50], [1, 18, 6, 50]);
    else keys.push([1, 10, 0, 18]);
    keys.sort((p, q) => p[0] - q[0]);
    ["torso", "arms", "bat"].forEach((part, n) => go(S.striker[part], keys.map((k) => R(k[n + 1], k[0]))));
    const stepIn = how === "stumped" ? 30 : ["drive", "loft", "defend", "pad"].includes(shot) ? 10 : 0;
    if (stepIn) {
      const hold = how === "stumped" ? stepIn : 0;
      go(S.strikeStep, [M(0, 0, 0), M(0, 0, 0.5), M(stepIn, 0, 0.6), M(stepIn, 0, 0.86), M(hold, 0, 1)]);
      go(S.striker.legF, [R(-16, 0), R(-16, 0.5), R(-34, 0.6), R(-34, 0.86), R(-16, 1)]);
    }

    // 3. The ball: out of the hand, one bounce on the pitch, then whatever really happened.
    const path = [P(...SPOT.release, 0.4, { g: 368 }), P(...SPOT.bounce, 0.52)];
    const to = (x, y, o, extra) => path.push(P(x, y, o, extra));
    const stumpsBroken = (set, o) => {
      const dir = set.lean;           // bails fly away from the side the ball came from
      go(set.bails, [R(0, 0), R(0, o), { transform: `translate(${20 * dir}px, -44px) rotate(${120 * dir}deg)`, offset: Math.min(1, o + 0.08) },
                     { transform: `translate(${38 * dir}px, 60px) rotate(${260 * dir}deg)`, offset: Math.min(1, o + 0.22) },
                     { transform: `translate(${38 * dir}px, 60px) rotate(${260 * dir}deg)`, offset: 1 }]);
      go(set.body, [R(0, 0), R(0, o), R(18 * dir, Math.min(1, o + 0.05)), R(14 * dir, Math.min(1, o + 0.1)), R(15 * dir, 1)]);
      later(o, () => set.bails.classList.add("on"));
    };
    const keeperTakes = (o) => {
      go(S.keeperBody, [M(0, 0, 0), M(0, 0, o - 0.08), M(0, -14, o), M(0, -12, 0.9), M(0, 0, 1)]);
      go(S.keeper.arms, [R(-38, 0), R(-38, o - 0.08), R(-72, o), R(-62, 0.9), R(-38, 1)]);
    };
    const appeal = (o) => {          // the bowler turns and asks the umpire, both arms up
      goFrom(S.bowler.lead, o, [R(-8), R(190), R(185)]);
      goFrom(S.bowler.arm, o, [R(370), R(530), R(525)]);
    };

    if (kind === "wide" || kind === "wide-run") {
      path[1] = P(612, 378, 0.52, { s: 1.12 });                       // well away from the batter, nearer the camera
      to(726, 358, 0.6, { s: 1.12, g: 382 });
      if (kind === "wide") { to(...SPOT.gloves, 0.7, { g: 368 }); keeperTakes(0.7); }
      else { to(812, 352, 0.68, { g: 374 }); to(950, 318, 0.86); }
    } else if (kind === "byes" || kind === "byes-four" || shot === "leave" || shot === "miss" || shot === "hitwicket") {
      to(728, 330, 0.62, { g: 368 });                                 // past the bat
      if (kind === "byes") { to(840, 350, 0.7, { g: 372 }); to(930, 300, 0.85); }
      else if (kind === "byes-four") { to(840, 350, 0.7, { g: 372 }); to(950, 254, 0.88); later(0.88, ropeFlash); }
      else if (how === "bowled") { to(760, 328, 0.64, { g: 360 }); to(776, 352, 0.74); to(784, 366, 0.86); stumpsBroken(S.stumpsFar, 0.64); }
      else if (how === "stumped") {
        to(...SPOT.gloves, 0.7, { g: 368 }); to(792, 318, 0.78, { g: 362 });
        go(S.keeperBody, [M(0, 0, 0), M(0, 0, 0.62), M(0, -14, 0.7), M(-26, -10, 0.78), M(-26, -10, 1)]);
        go(S.keeper.arms, [R(-38, 0), R(-38, 0.62), R(-72, 0.7), R(-20, 0.78), R(-20, 1)]);
        stumpsBroken(S.stumpsFar, 0.78);
      } else {
        to(...SPOT.gloves, 0.7, { g: 368 });
        keeperTakes(0.7);
        if (how === "hit wicket") stumpsBroken(S.stumpsFar, 0.56);
      }
    } else {
      to(...SPOT.bat, 0.6, { g: 368 });                               // off the bat (or the pad)
      if (kind === "six") {
        const far = side > 0 ? [[620, 230], [500, 100], [400, 40], [372, 34]] : [[760, 230], [850, 100], [910, 42], [930, 36]];
        to(...far[0], 0.67, { g: 360 }); to(...far[1], 0.8, { g: 300, s: 0.82 }); to(...far[2], 0.92, { g: 262, s: 0.6 });
        to(...far[3], 1, { g: 256, s: 0.5, fade: true });
      } else if (kind === "four") {
        if (side > 0) { to(610, 334, 0.66, { g: 344 }); to(420, 294, 0.8); to(180, 250, 0.93); }
        else { to(770, 328, 0.66, { g: 344 }); to(880, 288, 0.8); to(948, 253, 0.93); }
        later(0.93, ropeFlash);
      } else if (kind === "run" || how === "run out") {
        const deep = how === "run out" ? 1 : runsRun(b);
        if (side > 0 || how === "run out") { to(640, 348, 0.66); to(...[[560, 372], [470, 300], [330, 274]][deep - 1], 0.82); }
        else { to(760, 360, 0.66); to(...[[830, 386], [870, 300], [930, 270]][deep - 1], 0.82); }
        if (how === "run out") { to(380, 300, 0.88, { g: 362 }); to(204, 326, 0.94, { g: 364 }); to(200, 350, 1); stumpsBroken(S.stumpsNear, 0.94); }
      } else if (how === "lbw") { to(708, 352, 0.63, { g: 368 }); to(698, 366, 0.72); to(690, 368, 0.85); appeal(0.64); }
      else if (how === "caught" && shot === "edge") { to(...SPOT.gloves, 0.67, { g: 366 }); keeperTakes(0.67); appeal(0.72); }
      else if (how === "caught") {
        to(640, 190, 0.7, { g: 340 }); to(520, 150, 0.8, { g: 300, s: 0.85 }); to(424, 212, 0.92, { g: 268, s: 0.7 });
        goFrom(S.fielderA.lead, 0.78, [R(-24), R(175, 0.8), R(185)]);
        goFrom(S.fielderA.arm, 0.78, [R(-18), R(185, 0.8), R(195)]);
        goFrom(S.fielderA.torso, 0.78, [R(16), R(0, 0.8), R(0)]);
      } else if (how === "caught and bowled") {
        to(500, 300, 0.7, { g: 362 }); to(268, 270, 0.8, { g: 370 });
        goFrom(S.bowler.lead, 0.66, [R(-8), R(120, 0.4), R(115)]);
      } else { to(688, 352, 0.66, { g: 368 }); to(676, 366, 0.72); to(662, 368, 0.86); }   // defended
    }
    flight(path, D, go);

    // 4. Running between the wickets. Both batters cross for every run, so an odd number leaves them swapped.
    const legs = b.wicket ? (how === "run out" ? 1 : 0) : ["run", "byes", "wide-run"].includes(kind) ? runsRun(b) : 0;
    if (legs) runBetween(legs, how === "run out" ? 0.82 : 1, D, go);
    else go(S.nonRun, [M(0, 0, 0), M(0, 0, 0.3), M(12, 0, 0.45), M(12, 0, 0.8), M(0, 0, 1)]);     // backing up

    // 5. The ground reacts: the crowd, the rope, a red flash for a wicket, then the notification.
    const crowdJump = (o) => S.crowd.forEach((node, n) => goFrom(node, o, [M(0, 0), M(0, -3 - (n % 3), 0.2), M(0, 0, 0.45),
                                                                            M(0, -2 - (n % 2), 0.7), M(0, 0, 1)]));
    if (kind === "six") crowdJump(0.8);
    if (kind === "four" || kind === "byes-four") crowdJump(0.86);
    if (b.wicket) { crowdJump(0.7); later(0.66, () => flash("wicket")); }
    if (kind === "six" || kind === "four") later(kind === "six" ? 0.84 : 0.92, () => flash("boundary"));
    later(b.wicket ? 0.66 : 0.62, () => updateHud(i, true));
  }

  // A point on the ball's path at fraction o of the scene. g: where its shadow falls. s: smaller looks further away.
  function P(x, y, o, extra = {}) { return { x, y, o, g: extra.g ?? y, s: extra.s ?? 1, fade: Boolean(extra.fade) }; }

  function flight(points, D, go) {
    points.sort((p, q) => p.o - q.o);
    const first = points[0];
    const ball = (p, offset, opacity) => ({ transform: `translate(${p.x}px, ${p.y}px) scale(${p.s})`, opacity, offset });
    const shade = (p, offset, opacity) => ({ transform: `translate(${p.x}px, ${p.g}px) scale(${Math.max(0.35, 1 - (p.g - p.y) / 220)})`, opacity, offset });
    const frames = [ball(first, 0, 0), ball(first, first.o - 0.001, 0)], shadows = [shade(first, 0, 0), shade(first, first.o - 0.001, 0)];
    for (const p of points) {
      frames.push(ball(p, p.o, p.fade ? 0 : 1));
      shadows.push(shade(p, p.o, p.fade ? 0 : 0.55));
    }
    const end = points[points.length - 1];
    if (end.o < 1) { frames.push(ball(end, 1, end.fade ? 0 : 1)); shadows.push(shade(end, 1, end.fade ? 0 : 0.55)); }
    go(scene.ball, frames);
    go(scene.shadow, shadows);
    scene.trail.forEach((ghost, n) => go(ghost, frames, { delay: D * 0.008 * (n + 1) }));
  }

  // Leg swings while running; made after the pose animations so they win while they last.
  function strides(fig, from, to, cycle, D, go) {
    const count = Math.max(1, Math.round(((to - from) * D) / cycle));
    const options = { duration: ((to - from) * D) / count, iterations: count, delay: from * D, fill: "none" };
    go(fig.legF, [R(-30), R(24), R(-30)], options);
    go(fig.legB, [R(24), R(-30), R(24)], options);
    go(fig.legFK, [R(8), R(55), R(8)], options);
    go(fig.legBK, [R(55), R(8), R(55)], options);
  }

  // Both batters run `legs` lengths of the pitch, turning at each end. reach < 1 stops the last length short (run out).
  function runBetween(legs, reach, D, go) {
    const start = 0.62, each = (0.98 - start) / legs, S = scene;
    const route = (away) => {           // away: -1 runs left first (the striker), +1 runs right first
      const moves = [M(0, 0, 0), M(0, 0, start)], turns = [{ transform: `scaleX(${away})`, offset: 0 }];
      for (let n = 1; n <= legs; n++) {
        const outward = n % 2 === 1, dir = outward ? away : -away, began = start + each * (n - 1);
        if (n > 1) turns.push({ transform: `scaleX(${-dir})`, offset: began }, { transform: `scaleX(${dir})`, offset: began + 0.012 });
        moves.push(M(outward ? away * RUN_GAP * (n === legs ? reach : 1) : 0, 0, start + each * n));
      }
      const end = moves[moves.length - 1];
      moves.push({ ...end, offset: 1 });
      turns.push({ ...turns[turns.length - 1], offset: 1 });
      return { moves, turns };
    };
    const striker = route(-1), other = route(1);
    go(S.strikeRun, striker.moves);
    go(S.strikeFace, striker.turns);
    go(S.nonRun, other.moves);
    go(S.nonFace, other.turns);
    strides(S.striker, start, 0.98, D * 0.07, D, go);
    strides(S.nonStriker, start, 0.98, D * 0.07, D, go);
  }

  function ropeFlash() {
    scene.ropeFlash.animate([{ opacity: 0 }, { opacity: 0.9, offset: 0.2 }, { opacity: 0 }], { duration: 700 });
  }
  function flash(kind) {
    const box = $("flash");
    box.className = "flash " + kind;
    box.animate([{ opacity: 0 }, { opacity: 1, offset: 0.25 }, { opacity: 0 }], { duration: kind === "wicket" ? 900 : 700 });
  }

  // ---- Broadcast graphics: scoreboard, win probability, notification and name plates ----
  function teamBadge(node, team) {
    node.replaceChildren();
    node.style.setProperty("--team", team.colour);
    if (team.logo) { const img = el("img"); img.src = team.logo; img.alt = team.name + " logo"; node.append(img); }
    else node.append(team.code);
  }
  function updatePlates() {
    if (plateStage === stage) return;
    plateStage = stage;
    // First innings: the team batting first against the chasing side. Then the chase.
    const batting = stage === "first" ? data.first.team : data.chasing;
    const fielding = stage === "first" ? data.chasing : data.defending;
    teamBadge($("bat-logo"), batting);
    teamBadge($("bowl-logo"), fielding);
    teamBadge($("sb-badge"), batting);
    $("sb-code").textContent = batting.code;
    $("wp-left-code").textContent = data.chasing.code;
    $("wp-right-code").textContent = data.defending.code;
    $("wp-fill").style.background = data.chasing.colour;
    $("wp").hidden = stage === "first";
    $("innings-tag").hidden = stage !== "first";
    shownP = null;
  }

  function updateHud(i, started) {
    const b = balls[i];
    $("sb-score").textContent = `${b.score}/${b.wickets}`;
    $("sb-overs").textContent = `${b.overs} ov`;
    const rate = `RR ${b.crr.toFixed(2)}`;
    $("sb-sub").textContent = stage === "first" ? rate : b.over ? data.result : `${rate} · Need ${Math.max(b.need, 0)} off ${b.left}`;
    if (stage === "chase") {
      $("wp-fill").style.width = b.p * 100 + "%";
      tweenPercent(shownP === null ? b.p : shownP, b.p, b.over);
      shownP = b.p;
    }
    const toast = $("toast");
    if (!started) { toast.className = "toast"; return; }
    const [big, tone, text] = headline(b);
    $("toast-big").textContent = big;
    $("toast-text").textContent = `${b.ball} · ${text}`;
    toast.className = "toast show " + tone;
    if (!reduceMotion) toast.animate([{ transform: "translate(-50%, -8px)", opacity: 0 }, { transform: "translate(-50%, 0)", opacity: 1 }],
                                     { duration: 260, easing: "ease-out" });
  }

  // The two win chances count up or down to the new value instead of jumping.
  function tweenPercent(from, to, over) {
    cancelAnimationFrame(tween);
    const began = performance.now(), length = reduceMotion ? 0 : 600;
    const step = (now) => {
      const t = length ? Math.min(1, (now - began) / length) : 1, p = t < 1 ? from + (to - from) * (1 - (1 - t) ** 3) : to;
      $("wp-left").textContent = percent(p, over);
      $("wp-right").textContent = percent(1 - p, over);
      if (t < 1) tween = requestAnimationFrame(step);
    };
    step(began);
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
    animateScene(i);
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
    $("live").classList.toggle("on", playing);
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
