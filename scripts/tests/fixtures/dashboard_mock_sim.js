
  // ---- Example page only (setups/gen_dashboard_mock.py puts this block here; the dashboard page does not have it):
  // steps through the sample data so the indicators, the task board and the events can be seen moving.
  if (MOCK) {
    const SIM_TEXT = { en: ["▶ Simulate", "⏹ Stop", "Advances the sample data step by step (only in this example page)"],
                       pt: ["▶ Simular", "⏹ Parar", "Avança os dados de exemplo passo a passo (só nesta página de exemplo)"] };
    const btn = document.createElement("button");
    btn.type = "button"; btn.id = "sim";
    $("pause").before(btn);
    const t0 = JSON.stringify(MOCK.tasks[0]);
    let step = 0, timer = null, clock = 0;
    const flow = () => state.tasks[0], task = (id) => flow().execute.tasks.find((x) => x.id === id), last = (id) => task(id).attempts.at(-1);
    const ev = (e) => { clock += 47; const d = new Date(Date.UTC(2026, 8, 30, 19, 14, clock)); flow().events.unshift(Object.assign({ at: d.toISOString().slice(0, 19), ok: true }, e)); };
    const spend = (id, n) => { last(id).tokens = (last(id).tokens || 0) + n; const k = flow().totals.tokens; k.cache_read += Math.round(n * .9); k.input += Math.round(n * .06); k.output += Math.round(n * .04); k.total += n; };
    const HASH = { T4: "c41d9e2", T5: "e5a8d13", T6: "7d20b4a", T7: "f3c9a61" };
    const FAILS_ONCE = new Set(["T5"]), PARALLEL = 2;
    const of = (st) => flow().execute.tasks.filter((x) => x.status === st);
    const start = (id) => { Object.assign(task(id), { status: "running", status_label: "Running", attempts: [{ red: { status: "running", note: null }, tokens: 0 }] }); };
    const finish = (id) => {
      last(id).commit = { status: "done", note: HASH[id] };
      Object.assign(task(id), { status: "done", status_label: "Completed", hash: HASH[id] });
      const ex = flow().execute, n = of("done").length;
      ex.done = ex.commits = n;
      flow().progress.stages.execute.progress = n / ex.tasks_total;
      ev({ kind: "commit", task: id, hash: HASH[id] });
    };
    // One step of one task: red → implementation + gate → commit check → commit (a failed gate opens a new attempt).
    const advance = (id) => {
      const a = last(id);
      if ((a.red || {}).status === "running") {
        a.red = { status: "done", note: null }; a.gate = { status: "running", note: null }; spend(id, 38600); ev({ kind: "red", task: id, level: "red" });
      } else if ((a.gate || {}).status === "running") {
        if (FAILS_ONCE.has(id) && task(id).attempts.length === 1) {
          a.gate = { status: "failed", note: "quick" }; a.failed = true; spend(id, 52400); flow().execute.rework_tokens += a.tokens;
          task(id).attempts.push({ red: { status: "done", note: null }, gate: { status: "running", note: null }, tokens: 0 });
          ev({ kind: "gate", task: id, level: "quick", ok: false, status: "failed" });
        } else {
          a.gate = { status: "done", note: "quick" }; a.check = { status: "running", note: null }; spend(id, 71300); ev({ kind: "gate", task: id, level: "quick" });
        }
      } else if ((a.check || {}).status === "running") {
        a.check = { status: "done", note: null }; a.commit = { status: "running", note: null }; ev({ kind: "check", task: id });
      } else finish(id);
    };
    const simTick = () => {
      if (!step++) { Object.assign(flow().live, { state: "active" }); flow().events.forEach((e) => { delete e.status; }); ev({ kind: "sub_start", name: "phase-batch-worker" }); }
      else for (const x of of("running")) advance(x.id);
      for (const x of of("pending").slice(0, Math.max(0, PARALLEL - of("running").length))) start(x.id);
      flow().live.subagents_running = of("running").length;
      // overall percentage: the stages already completed plus the Execute by the steps done in every task (4 per task)
      const ex = flow().execute, steps = ex.tasks.reduce((n, x) => n + stepsDone(x), 0);
      flow().progress.pct = Math.floor((1140 + 2520 * steps / (STEPS.length * ex.tasks_total)) / 4560 * 100);
      render();
      if (!of("running").length && !of("pending").length) stop();
    };
    const label = () => { const txt = SIM_TEXT[LANG === "pt" ? "pt" : "en"]; btn.textContent = timer ? txt[1] : txt[0]; btn.dataset.tip = txt[2]; };
    const stop = () => { clearInterval(timer); timer = null; label(); };
    btn.onclick = () => {
      if (timer) return stop();
      if (!of("running").length && !of("pending").length) { state.tasks[0] = JSON.parse(t0); step = 0; clock = 0; render(); }
      timer = setInterval(simTick, 1500);
      simTick();
      label();
    };
    label();
    for (const b of document.querySelectorAll("[data-lang]")) b.addEventListener("click", label);
    if (PARAMS.get("sim")) btn.click();  // ?sim=1 starts the simulation with the page
  }
