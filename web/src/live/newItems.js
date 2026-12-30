/* app.js rebuilds whole lists. Only genuinely new entries may animate, and an entry
   rebuilt halfway through its entrance continues instead of restarting. */
export const ENTRANCE_MS = 480;

/** Returns, per key, the age in ms of a running entrance, or null when settled. */
export function createTracker(now = () => performance.now(), life = ENTRANCE_MS) {
  let scope;
  let born = new Map();
  return (nextScope, keys) => {
    const opening = scope !== nextScope;
    if (opening) {
      scope = nextScope;
      born = new Map();
    }
    const t = now();
    return keys.map((key) => {
      if (!born.has(key)) born.set(key, opening ? -Infinity : t);
      const age = t - born.get(key);
      return age < life ? age : null;
    });
  };
}

export const currentEpisode = () => sessionStorage.getItem("gp-episode") || "";

/** Repeated comments keep separate keys; the list is newest first. */
export function commentKeys(rows) {
  const seen = new Map();
  return rows
    .slice()
    .reverse()
    .map((text) => {
      const n = (seen.get(text) || 0) + 1;
      seen.set(text, n);
      return `${n}|${text}`;
    })
    .reverse();
}

export const commentText = (row) => `${row.querySelector("strong")?.textContent}: ${row.querySelector("p")?.textContent}`;

function animateList(id, selector, keysOf) {
  const root = document.getElementById(id);
  const track = createTracker();
  const mark = () => {
    const items = [...root.querySelectorAll(selector)];
    track(currentEpisode(), keysOf(items)).forEach((age, i) => {
      if (age === null) return;
      items[i].classList.add("is-new");
      items[i].style.animationDelay = `-${Math.round(age)}ms`;
    });
  };
  new MutationObserver(mark).observe(root, { childList: true });
  mark();
}

/** Mirrors #current-line, word by word, only when the words change. */
function startLyric() {
  const source = document.getElementById("current-line");
  const target = document.getElementById("lyric");
  let shown = null;
  const mirror = () => {
    const [who, ...aside] = [...source.querySelectorAll(":scope > span")].map((n) => n.textContent);
    const text = source.querySelector("p")?.textContent || "";
    const signature = [who, text, ...aside].join("\n");
    if (signature === shown) return;
    const sameWords = shown?.split("\n")[1] === text;
    shown = signature;
    const make = (tag, cls, content) => Object.assign(document.createElement(tag), { className: cls, textContent: content });
    const line = make("p", "lyric-text", "");
    const words = text.split(/\s+/).filter(Boolean);
    const step = Math.min(45, 700 / Math.max(1, words.length));
    words.forEach((word, i) => {
      const span = make("span", sameWords ? "word" : "word is-new", word);
      span.style.animationDelay = `${Math.round(i * step)}ms`;
      line.append(span, " ");
    });
    line.classList.toggle("long", text.length > 170);
    target.replaceChildren(make("p", "lyric-who", who || ""), line, ...aside.map((a) => make("p", "lyric-aside", a)));
  };
  new MutationObserver(mirror).observe(source, { childList: true });
  mirror();
}

export function startNewItems() {
  animateList("transcript", ".turn", (items) => items.map((n) => n.dataset.index));
  animateList("comments", ".comment", (items) => commentKeys(items.map(commentText)));
  // A chapter counts as new again when it becomes the active one.
  animateList("beats", ".beat", (items) => items.map((n, i) => `${i}${n.classList.contains("active") ? ":active" : ""}`));
  startLyric();
}
