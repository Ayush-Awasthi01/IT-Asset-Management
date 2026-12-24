(() => {
  const root = document.documentElement;
  const theme = document.querySelector("#theme-toggle");
  root.dataset.bsTheme = localStorage.getItem("ops.theme") || "light";
  theme?.addEventListener("click", () => {
    root.dataset.bsTheme = root.dataset.bsTheme === "dark" ? "light" : "dark";
    localStorage.setItem("ops.theme", root.dataset.bsTheme);
  });
  document.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      const search = document.querySelector(".global-search input");
      if (search && search.offsetWidth) { e.preventDefault(); search.focus(); search.select(); }
    }
  });
  const grid = document.querySelector(".metric-grid");
  if (grid) {
    let moving;
    const cards = Array.from(grid.querySelectorAll("[data-metric]"));
    for (const id of (localStorage.getItem("ops.cards") || "").split("|")) {
      const card = cards.find(c => c.dataset.metric === id);
      if (card) grid.append(card);
    }
    for (const card of cards) {
      card.addEventListener("dragstart", () => {moving = card;});
      card.addEventListener("dragend", () => {moving = null;});
      card.addEventListener("dragover", e => e.preventDefault());
      card.addEventListener("drop", e => {
        e.preventDefault();
        if (!moving || moving === card) return;
        card.before(moving);
        localStorage.setItem("ops.cards", Array.from(grid.children).map(c=>c.dataset.metric).join("|"));
      });
    }
  }
  const unread = document.querySelector("#unread");
  if (unread) setInterval(async () => {
    if (document.hidden) return;
    try {
      const r = await fetch("/ops/unread", {redirect:"error"});
      if (!r.ok) return;
      const {count} = await r.json();
      unread.hidden = !count;
      unread.textContent = count;
    } catch {}
  }, 60000);
  document.querySelectorAll("[data-question]").forEach(b => b.onclick = () => {
    b.form.elements.question.value = b.dataset.question;
    b.form.requestSubmit();
  });
  for (const button of document.querySelectorAll("[data-scan]")) {
    const video = button.form.querySelector("video");
    const status = button.form.querySelector("[role=status]");
    function stop() {
      video.srcObject?.getTracks().forEach(t=>t.stop());
      video.srcObject = null;
      video.hidden=true;
      button.textContent="Scan with camera";
    }
    window.addEventListener("pagehide",stop);
    button.onclick = async () => {
      if (video.srcObject) return stop();
      try {
        const detector = new BarcodeDetector({formats:["qr_code"]});
        video.srcObject = await navigator.mediaDevices.getUserMedia({video:{facingMode:"environment"},audio:false});
        video.hidden=false;
        button.textContent="Stop camera";
        await video.play();
        const deadline=Date.now()+30000;
        while(video.srcObject && Date.now()<deadline) {
          const codes=await detector.detect(video);
          if (codes.length) {
            button.form.elements.code.value=codes[0].rawValue;
            status.textContent="Review the code, then select Count asset.";
            break;
          }
          await new Promise(resolve=>setTimeout(resolve,250));
        }
      } catch {
        status.textContent="Camera scanning is unavailable. Enter the printed asset tag or serial.";
      } finally {stop();}
    };
  }
})();
