// In-app reader for README.md and docs/music-theory.md.
// Opens in a <dialog> so music keeps playing while you read, works offline in
// the PWA, and lets demo links update the live player directly.

import readmeMd from "../README.md?raw";
import theoryMd from "../docs/music-theory.md?raw";

const DOCS = {
  theory: { label: "Music theory", md: theoryMd },
  readme: { label: "README", md: readmeMd },
};

const esc = (s) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

function slug(text) {
  return text
    .toLowerCase()
    .replace(/<[^>]+>/g, "")
    .replace(/[^\w\s-]/g, "")
    .trim()
    .replace(/\s+/g, "-");
}

function inline(text) {
  let out = esc(text);
  out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
  out = out.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, label, url) => {
    if (url.startsWith("#")) return `<a href="${url}">${label}</a>`;
    if (url.includes("john-schreiber.github.io/infinite-glass/#")) {
      const hash = url.slice(url.indexOf("#"));
      return `<a href="${hash}" data-demo="1">${label}</a>`;
    }
    if (/^https?:\/\//i.test(url)) {
      return `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`;
    }
    return label;
  });
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  out = out.replace(/\*([^*]+)\*/g, "<em>$1</em>");
  out = out.replace(/\[\^([^\]]+)\]/g, '<sup class="fn">[$1]</sup>');
  return out;
}

function renderMarkdown(md) {
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i++;
      continue;
    }

    // Fenced code block
    if (line.startsWith("```")) {
      const buf = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) {
        buf.push(esc(lines[i]));
        i++;
      }
      i++;
      out.push(`<pre><code>${buf.join("\n")}</code></pre>`);
      continue;
    }

    // Heading
    const h = line.match(/^(#{1,4})\s+(.*)$/);
    if (h) {
      const level = h[1].length;
      out.push(`<h${level} id="doc-${slug(h[2])}">${inline(h[2])}</h${level}>`);
      i++;
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,})$/.test(line.trim())) {
      out.push("<hr>");
      i++;
      continue;
    }

    // Table
    if (line.includes("|") && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])) {
      const splitRow = (r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
      const head = splitRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
        rows.push(splitRow(lines[i]));
        i++;
      }
      out.push(
        `<div class="table-wrap"><table><thead><tr>${head.map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${rows
          .map((r) => `<tr>${r.map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`)
          .join("")}</tbody></table></div>`,
      );
      continue;
    }

    // Blockquote
    if (line.startsWith(">")) {
      const buf = [];
      while (i < lines.length && lines[i].startsWith(">")) {
        buf.push(inline(lines[i].replace(/^>\s?/, "")));
        i++;
      }
      out.push(`<blockquote>${buf.join(" ")}</blockquote>`);
      continue;
    }

    // Unordered or ordered list
    if (/^\s*([-*]|\d+\.)\s+/.test(line)) {
      const ordered = /^\s*\d+\.\s+/.test(line);
      const tag = ordered ? "ol" : "ul";
      const items = [];
      while (i < lines.length && (/^\s*([-*]|\d+\.)\s+/.test(lines[i]) || (items.length && /^\s{2,}\S/.test(lines[i])))) {
        if (/^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
          items.push(inline(lines[i].replace(/^\s*([-*]|\d+\.)\s+/, "")));
        } else if (/^\s*```/.test(lines[i])) {
          const indent = lines[i].match(/^(\s*)/)[1].length;
          const buf = [];
          i++;
          while (i < lines.length && !/^\s*```/.test(lines[i])) {
            buf.push(esc(lines[i].slice(Math.min(indent, lines[i].match(/^(\s*)/)[1].length))));
            i++;
          }
          items[items.length - 1] += `<pre><code>${buf.join("\n")}</code></pre>`;
        } else {
          items[items.length - 1] += " " + inline(lines[i].trim());
        }
        i++;
      }
      out.push(`<${tag}>${items.map((x) => `<li>${x}</li>`).join("")}</${tag}>`);
      continue;
    }

    // Footnote definition
    const fn = line.match(/^\[\^([^\]]+)\]:\s*(.*)$/);
    if (fn) {
      const buf = [fn[2]];
      i++;
      while (i < lines.length && lines[i].trim() && !lines[i].startsWith("[^")) {
        buf.push(lines[i].trim());
        i++;
      }
      out.push(`<p class="fn-def"><strong>[${esc(fn[1])}]</strong> ${inline(buf.join(" "))}</p>`);
      continue;
    }

    // Paragraph
    const buf = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|>|-{3,}|\s*[-*]\s|\s*\d+\.\s|\[\^)/.test(lines[i])) {
      buf.push(lines[i].trim());
      i++;
    }
    out.push(`<p>${inline(buf.join(" "))}</p>`);
  }
  return out.join("\n");
}

let showCurrent = null;

function setupDocs() {
  const dialog = document.getElementById("docs");
  const body = document.getElementById("docs-body");
  const tabs = document.querySelectorAll("[data-doc]");
  if (!dialog || !body) return;

  let current = "theory";
  function show(key) {
    current = key;
    for (const tab of tabs) tab.ariaPressed = String(tab.dataset.doc === key);
    body.innerHTML = renderMarkdown(DOCS[key].md);
    body.scrollTop = 0;
  }

  for (const tab of tabs) {
    tab.addEventListener("click", () => show(tab.dataset.doc));
  }

  showCurrent = () => {
    if (!body.innerHTML) show(current);
    if (!dialog.open) dialog.showModal();
  };

  document.getElementById("docs-close")?.addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });

  body.addEventListener("click", (event) => {
    const link = event.target.closest("a");
    if (!link) return;
    const href = link.getAttribute("href") || "";
    if (link.dataset.demo) {
      event.preventDefault();
      location.hash = href;
      dialog.close();
    } else if (href.startsWith("#")) {
      event.preventDefault();
      const target = body.querySelector(`#doc-${CSS.escape(href.slice(1))}`);
      target?.scrollIntoView({ behavior: "smooth" });
    }
  });
}

setupDocs();

export function openDocs() {
  showCurrent?.();
}
