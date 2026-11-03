/* Timed synthetic text and waveform only. Never requests microphone or network audio. */
(() => {
  const $ = id => document.getElementById(id);
  const canvas = $("wave");
  const context = canvas.getContext("2d");
  let sessionId = null, samples = [], completed = [], sequence = 0;
  let status = "idle", elapsed = 0, lastTick = 0, timer = null;
  let segmentDuration = 4500, scenario = "A", retryToken = -1;
  let finalText = "", partialText = "";
  let renderedText = null;

  function post(type, extra = {}) {
    window.parent.postMessage({isStreamlitMessage: true, type, ...extra}, "*");
  }
  function publish() {
    post("streamlit:setComponentValue", {dataType: "json", value: {
      session_id: sessionId, sequence: ++sequence, status, completed: [...completed]
    }});
  }
  function publishStatus(eventStatus) {
    const currentStatus = status;
    status = eventStatus;
    publish();
    status = currentStatus;
  }
  function paint() {
    if (canvas.hidden) return;
    const width = canvas.clientWidth || 640;
    const scale = window.devicePixelRatio || 1;
    if (canvas.width !== width * scale) {
      canvas.width = width * scale; canvas.height = 86 * scale;
    }
    context.setTransform(scale, 0, 0, scale, 0, 0);
    context.clearRect(0, 0, width, 86);
    context.strokeStyle = "#087f80"; context.lineWidth = 2; context.beginPath();
    const t = elapsed / 1000;
    for (let x = 0; x <= width; x += 2) {
      const envelope = Math.sin(Math.PI * x / width) ** 2;
      const amplitude = status === "recording" ? (13 + 10 * Math.sin(t * 3.7) ** 2) : 0;
      const y = 43 + envelope * amplitude * (Math.sin(x * .09 - t * 7) + .3 * Math.sin(x * .21 + t * 5));
      if (!x) context.moveTo(x, y); else context.lineTo(x, y);
    }
    context.stroke();
  }
  function render() {
    const recording = status === "recording";
    const done = status === "finished";
    canvas.hidden = !recording;
    const words = {idle: "Sẵn sàng bắt đầu phiên", recording: "Đang ghi nhận", paused: "Đã tạm dừng", stopped: "Phiên đã kết thúc", finished: "Đã ghi nhận xong lời đọc mẫu", error: "Mô phỏng provider lỗi"};
    $("status").textContent = words[status];
    $("record-label").textContent = recording ? "Tạm dừng" : status === "idle" ? "Ghi âm" : done ? "Đã hoàn tất" : "Tiếp tục";
    $("record").setAttribute("aria-label", $("record-label").textContent);
    $("record").classList.toggle("recording", recording);
    $("record").disabled = !sessionId || done;
    $("stop").disabled = !["recording", "paused"].includes(status);
    $("dot").classList.toggle("live", recording);
    $("time").textContent = `${String(Math.floor(elapsed / 60000)).padStart(2,"0")}:${String(Math.floor(elapsed / 1000) % 60).padStart(2,"0")}`;
    const nextText = finalText + "\u0000" + partialText;
    if (nextText !== renderedText) {
      renderedText = nextText;
      $("final").textContent = finalText;
      $("partial").textContent = partialText;
      $("empty").hidden = Boolean(finalText || partialText);
      requestAnimationFrame(() => {
        $("transcript").scrollTo({
          top: $("transcript").scrollHeight,
          behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
            ? "instant" : "smooth"
        });
      });
    }
    paint();
    post("streamlit:setFrameHeight", {height: Math.ceil(document.querySelector(".panel").getBoundingClientRect().height) + 4});
  }
  function advance(now) {
    if (status !== "recording") return;
    elapsed += Math.max(0, Math.min(now - lastTick, 300)); lastTick = now;
    const targetCount = Math.min(samples.length, Math.floor(elapsed / segmentDuration));
    let changed = false;
    while (completed.length < targetCount) {
      completed.push(samples[completed.length].id); changed = true;
    }
    finalText = samples.slice(0, completed.length).map(s => s.text).join("\n\n");
    if (completed.length >= samples.length) {
      status = "finished"; partialText = ""; clearInterval(timer); timer = null; changed = true;
    } else {
      const sample = samples[completed.length].text.split(" ");
      const fraction = (elapsed % segmentDuration) / segmentDuration;
      const count = Math.floor(fraction * sample.length);
      partialText = (finalText ? "\n\n" : "") + sample.slice(0, count).join(" ") + (count ? " …" : "");
    }
    render();
    if (changed) publish();
  }
  $("record").onclick = () => {
    if (!sessionId || status === "finished") return;
    if (status === "recording") {
      status = "paused"; clearInterval(timer); timer = null;
    } else {
      status = "recording"; lastTick = performance.now();
      timer = setInterval(() => advance(performance.now()), 80);
    }
    render(); publish();
  };
  $("stop").onclick = () => {
    clearInterval(timer); timer = null;
    status = completed.length === samples.length ? "finished" : "stopped";
    render(); publish();
  };
  window.addEventListener("message", event => {
    if (event.source !== window.parent || event.data.type !== "streamlit:render") return;
    const args = event.data.args;
    if (args.session_id !== sessionId) {
      clearInterval(timer); timer = null;
      sessionId = args.session_id; samples = args.samples;
      scenario = args.scenario || "A";
      segmentDuration = args.segment_duration_ms || 4500;
      retryToken = args.retry_token;
      completed = args.completed || []; sequence = args.sequence || 0;
      elapsed = completed.length * segmentDuration;
      status = completed.length === samples.length ? "finished" : args.started ? "paused" : "idle";
      finalText = samples.slice(0, completed.length).map(s => s.text).join("\n\n");
      partialText = "";
    }
    sequence = Math.max(sequence, args.sequence || 0);
    if (["stopped", "finished"].includes(args.status)) {
      status = args.status; clearInterval(timer); timer = null;
    }
    if (args.status === "error") {
      status = "error"; clearInterval(timer); timer = null;
    }
    if (args.retry_token !== retryToken && args.retry_token >= 0 && ["idle", "error"].includes(status)) {
      retryToken = args.retry_token;
      status = "recording"; lastTick = performance.now();
      timer = setInterval(() => advance(performance.now()), 80);
      render(); publishStatus("retry");
    }
    render();
  });
  window.addEventListener("resize", paint);
  window.addEventListener("pagehide", () => {clearInterval(timer);});
  post("streamlit:componentReady", {apiVersion: 1});
  post("streamlit:setFrameHeight", {height: 370});
  render();
})();
