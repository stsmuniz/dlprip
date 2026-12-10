// DLPRIP — landing page: link de download da versão mais recente, copiar exemplos e ampliar capturas.
(() => {
  "use strict";

  const REPO = "stsmuniz/dlprip";
  const btn = document.getElementById("download-btn");
  const meta = document.getElementById("download-meta");

  const portable = document.getElementById("portable-link");
  const portableMeta = document.getElementById("portable-meta");

  // Links internos "Baixar para Windows" e "versão portátil" seguem os do topo.
  const syncLinks = () => {
    document.querySelectorAll(".js-download-link").forEach((a) => { a.href = btn.href; });
    document.querySelectorAll(".js-portable-link").forEach((a) => { a.href = portable.href; });
  };
  syncLinks();

  // Exibe a versão no formato SemVer. Tags antigas na forma da PEP 440 (v1.0.0rc1) viram 1.0.0-rc.1.
  const PRE = { a: "alpha", b: "beta", rc: "rc" };
  const toSemver = (tag) => tag.replace(/^v/, "")
    .replace(/^(\d+\.\d+\.\d+)(a|b|rc)(\d+)$/, (_m, base, kind, n) => `${base}-${PRE[kind]}.${n}`);

  // Atualiza os links com a versão mais nova publicada (inclui release candidatas): o botão
  // oferece o instalador; versões sem instalador oferecem o zip. Se a API do GitHub falhar,
  // os links fixos do HTML continuam valendo.
  fetch(`https://api.github.com/repos/${REPO}/releases?per_page=10`, {
    headers: { Accept: "application/vnd.github+json" },
  })
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
    .then((releases) => {
      for (const rel of releases) {
        if (rel.draft) continue;
        const assets = rel.assets || [];
        const setup = assets.find((a) => /windows-x64-setup\.exe$/i.test(a.name));
        const zip = assets.find((a) => /windows-x64\.zip$/i.test(a.name));
        const main = setup || zip;
        if (!main) continue;
        const version = toSemver(rel.tag_name);
        const mb = Math.round(main.size / (1024 * 1024));
        const kind = setup ? `instalador de ${mb} MB · não pede administrador`
                           : `arquivo .zip de ${mb} MB · não precisa instalar`;
        btn.href = main.browser_download_url;
        meta.textContent = `Versão ${version}${rel.prerelease ? " (release candidata)" : ""} · ${kind}`;
        if (setup && zip) {
          portable.href = zip.browser_download_url;
        } else {
          portableMeta.hidden = true;
        }
        syncLinks();
        return;
      }
    })
    .catch(() => {});

  // Link para uma pergunta frequente (ex.: #streaming) abre a resposta.
  const openTarget = () => {
    const el = location.hash && document.getElementById(location.hash.slice(1));
    if (el && el.tagName === "DETAILS") el.open = true;
  };
  window.addEventListener("hashchange", openTarget);
  openTarget();

  // Copiar exemplos.
  document.querySelectorAll(".copy-btn").forEach((b) => {
    b.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(b.dataset.copy);
        b.textContent = "Copiado";
        b.classList.add("done");
      } catch {
        // Sem acesso à área de transferência: seleciona o texto para copiar manualmente.
        const range = document.createRange();
        range.selectNodeContents(b.previousElementSibling);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
        b.textContent = "Ctrl+C";
      }
      setTimeout(() => { b.textContent = "Copiar"; b.classList.remove("done"); }, 1800);
    });
  });

  // Ampliar capturas.
  const box = document.getElementById("lightbox");
  const boxImg = box.querySelector("img");
  document.querySelectorAll(".zoom").forEach((z) => {
    z.addEventListener("click", () => {
      const img = z.querySelector("img");
      boxImg.src = z.dataset.full;
      boxImg.alt = img.alt;
      box.showModal();
    });
  });
  box.querySelector(".lightbox-close").addEventListener("click", () => box.close());
  box.addEventListener("click", (e) => { if (e.target === box) box.close(); });
})();
