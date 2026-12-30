"use strict";
const find = selector => document.querySelector(selector);
const main = find("main");
const folds = [...main.querySelectorAll(".fold")];
const changes = [...main.querySelectorAll(".change")];
const layout = find("#layout");
const compact = matchMedia("(max-width:52rem)");
function updateLayout() {
  main.classList.toggle("unified", layout.value === "unified" || (layout.value === "auto" && compact.matches));
}
compact.addEventListener("change", updateLayout);
layout.onchange = updateLayout;
updateLayout();

find("#info").onclick = event => {
  const panel = find("#metadata");
  panel.hidden = !panel.hidden;
  event.currentTarget.setAttribute("aria-expanded", String(!panel.hidden));
};
const expand = find("#expand");
expand.hidden = !folds.length;
function updateFolds() {
  expand.textContent = folds.every(fold => fold.open) ? "折叠上下文" : "展开全部";
}
for (const fold of folds) fold.ontoggle = updateFolds;
expand.onclick = () => {
  const open = folds.some(fold => !fold.open);
  for (const fold of folds) fold.open = open;
  updateFolds();
};

let current = -1;
function navigate(step) {
  changes[current]?.classList.remove("current");
  current = current < 0 && step < 0 ? changes.length - 1 : (current + step + changes.length) % changes.length;
  const target = changes[current];
  target.classList.add("current");
  find("#count").textContent = (current + 1) + " / " + changes.length;
  const offset = find("header").offsetHeight + Math.min(110, innerHeight * 0.13);
  window.scrollBy(0, target.getBoundingClientRect().top - offset);
}
find("#prev").disabled = find("#next").disabled = !changes.length;
find("#prev").onclick = () => navigate(-1);
find("#next").onclick = () => navigate(1);

// Large comparisons omit unchanged rows. Keep links in source coordinates.
function sourceLines(side) {
  return new Map([...main.querySelectorAll("." + side)].map(row => [Number(row.dataset.n), row]));
}
const lines = {old: sourceLines("old"), new: sourceLines("new")};
let side, anchor, start, end, dragging, touchButton;
function clearRange() {
  for (const row of main.querySelectorAll(".selected")) row.classList.remove("selected");
  find("#manual").hidden = true;
  start = end = null;
  side = dragging = null;
}
function select(row, extend) {
  const key = row.classList.contains("old") ? "old" : "new";
  const n = Number(row.dataset.n);
  if (!extend || side !== key) {
    clearRange();
    anchor = n;
    side = key;
  }
  if (n === (anchor === start ? end : start)) return;
  start = Math.min(anchor, n);
  end = Math.max(anchor, n);
  for (const selected of main.querySelectorAll(".selected")) selected.classList.remove("selected");
  for (let i = start; i <= end; ++i) lines[side].get(i)?.classList.add("selected");
}

async function writeLink(url) {
  try {
    await navigator.clipboard.writeText(url);
    return true;
  } catch {
    // Embedded viewers may support the native copy event without the async Clipboard API.
    let handled = false;
    function onCopy(event) {
      if (!event.clipboardData) return;
      event.clipboardData.setData("text/plain", url);
      event.preventDefault();
      handled = true;
    }
    document.addEventListener("copy", onCopy);
    try {
      return document.execCommand("copy") && handled;
    } catch {
      return false;
    } finally {
      document.removeEventListener("copy", onCopy);
    }
  }
}

let timer;
async function copyLink() {
  const range = start === end ? String(start) : start + "-" + end;
  const url = new URL(location.href);
  url.hash = side + "-" + range;
  history.replaceState(null, "", url);
  const message = find("#message");
  const copied = await writeLink(url.href);
  if (location.href !== url.href) return;
  const manual = find("#manual");
  manual.hidden = copied;
  if (!copied) manual.href = url.href;
  message.textContent = copied ? "已复制行链接" : "复制失败，可右键或长按行链接";
  clearTimeout(timer);
  timer = setTimeout(() => { message.textContent = ""; }, 1800);
}

function openLink() {
  clearRange();
  const match = /^#(old|new)-([1-9]\d*)(?:-([1-9]\d*))?$/.exec(location.hash);
  if (!match) return;
  const rows = lines[match[1]];
  const first = Number(match[2]);
  const last = Number(match[3] || match[2]);
  if (last < first || !rows.has(first) || !rows.has(last)) return;
  select(rows.get(first), false);
  select(rows.get(last), true);
  for (const fold of folds) {
    if (fold.querySelector(".selected")) fold.open = true;
  }
  rows.get(first).scrollIntoView({block: "center"});
}
window.addEventListener("hashchange", openLink);
openLink();

main.onpointerdown = event => {
  const button = event.target.closest(".number");
  touchButton = event.pointerType === "touch" ? button : null;
  if (!button || event.button !== 0 || touchButton) return;
  event.preventDefault();
  button.focus({preventScroll: true});
  select(button.parentElement, event.shiftKey);
  dragging = event.pointerId;
  main.setPointerCapture(dragging);
};
main.onpointermove = event => {
  if (event.pointerId !== dragging) return;
  const row = document.elementFromPoint(event.clientX, event.clientY)?.closest(".line");
  if (row?.classList.contains(side)) select(row, true);
};
main.onpointerup = event => {
  if (event.pointerId === dragging) copyLink();
};
main.onlostpointercapture = () => { dragging = null; };
main.onclick = event => {
  const button = event.target.closest(".number");
  if (!button) return;
  const touch = button === touchButton;
  touchButton = null;
  if (touch || !event.detail) {
    button.focus({preventScroll: true});
    select(button.parentElement, event.shiftKey || (touch && start === end));
    copyLink();
  }
};
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && side) {
    clearRange();
    history.replaceState(null, "", location.href.split("#")[0]);
  }
});
