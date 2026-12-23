// The page: upload a chapter, ask questions, show the proof, run the quiz.
// All text from the server or the AI is added with textContent, never as HTML,
// so it can never run as code in the browser.

const $ = (id) => document.getElementById(id);
let topicId = null;

function make(tag, className = "", text = "") {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

// Send a request. If anything goes wrong, throw an error with a readable message.
async function send(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("The tutor's server is not responding. Check that it is still running.");
  }
  if (response.ok) return response;
  const body = await response.json().catch(() => ({}));
  const readable = typeof body.detail === "string";
  throw new Error(readable ? body.detail : "Please write between 2 and 500 characters.");
}

async function post(url, data) {
  const response = await send(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  return response.json();
}

// ---------- 1. Upload ----------

async function upload(file) {
  if (!file) return;
  $("drop").hidden = false; // when changing chapter, progress and errors show here
  $("viewer").hidden = true;
  $("book").classList.remove("has-chapter");
  $("drop").classList.remove("error");
  $("drop-title").textContent = "Reading your chapter";
  $("drop-note").textContent = "The first time can take a minute.";
  $("file").disabled = true;
  try {
    const form = new FormData();
    form.append("file", file);
    const response = await send("/upload", { method: "POST", body: form });
    startChapter(await response.json(), file.name);
  } catch (error) {
    $("drop").classList.add("error");
    $("drop-note").textContent = error.message;
  }
  $("drop-title").textContent = "Add a chapter PDF";
  $("file").disabled = false;
  $("file").value = "";
}

function startChapter(chapter, name) {
  topicId = chapter.topicId;
  const contents = make("div", "contents");
  contents.append(make("h2", "", name.replace(/\.pdf$/i, "")));
  const size = `${chapter.pages} pages, cut into ${chapter.chunks} chunks.`;
  contents.append(make("p", "", `${size} Pick a section, or ask your own question below.`));
  for (const section of chapter.sections) {
    if (!/^\d/.test(section)) continue; // only numbered sections
    const button = make("button", "", section);
    button.onclick = () => ask(`Explain ${section.replace(/^[\d.]+\s*/, "").toLowerCase()}`);
    contents.append(button);
  }
  $("log").replaceChildren(contents);
  $("change").hidden = false;
  $("question").disabled = $("send").disabled = false;
  $("question").placeholder = "Ask about this chapter";
  $("question").focus();
  showPage(1, []);
}

$("file").onchange = (event) => upload(event.target.files[0]);
$("change").onclick = () => $("file").click();
$("drop").ondragover = (event) => { event.preventDefault(); $("drop").classList.add("over"); };
$("drop").ondragleave = () => $("drop").classList.remove("over");
$("drop").ondrop = (event) => {
  event.preventDefault();
  $("drop").classList.remove("over");
  upload(event.dataTransfer.files[0]);
};

// ---------- 2. Ask ----------

async function ask(question) {
  const turn = make("article", "turn");
  const answer = make("p", "answer waiting", "Looking through the chapter");
  turn.append(make("h3", "", question), answer);
  $("log").append(turn);
  turn.scrollIntoView({ block: "start" });
  $("send").disabled = true;
  try {
    const result = await post("/chat", { topicId, question });
    answer.className = "answer";
    showAnswer(answer, result);
    if (result.image) turn.append(diagram(result.image));
    if (result.grounded) turn.append(proofButtons(result.sources, turn));
    else answer.textContent += " Try asking about one of its sections.";
  } catch (error) {
    answer.className = "answer error";
    answer.textContent = error.message;
  }
  $("send").disabled = false;
}

// Sentences the passages do not support get a red underline and a warning.
function showAnswer(answer, result) {
  if (!result.grounded) {
    answer.textContent = result.answer;
    return;
  }
  answer.replaceChildren();
  for (const sentence of result.sentences) {
    answer.append(make("span", sentence.supported ? "" : "doubt", sentence.text), " ");
  }
  if (result.sentences.some((s) => !s.supported)) {
    answer.after(make("p", "doubt-note", "The underlined part is not worded this way in the source. Check it before you rely on it."));
  }
}

function diagram(image) {
  const figure = make("figure");
  const picture = make("img");
  picture.src = image.url;
  picture.alt = image.description;
  figure.append(picture, make("figcaption", "", image.title));
  return figure;
}

$("ask").onsubmit = (event) => {
  event.preventDefault();
  const question = $("question").value.trim();
  if (!question || $("send").disabled) return;
  $("question").value = "";
  ask(question);
};

// ---------- 3. Show the proof ----------

function proofButtons(sources, turn) {
  const row = make("div", "proofs");
  const pages = new Set();
  for (const source of sources) {
    const page = firstProofPage(source);
    if (pages.has(page)) continue; // one button per page; the best proof comes first
    pages.add(page);
    const label = pages.size === 1 ? `See source, page ${page}` : `Page ${page}`;
    const button = make("button", "", label);
    button.title = source.section;
    button.onclick = () => {
      document.querySelectorAll(".proofs .open").forEach((b) => b.classList.remove("open"));
      button.classList.add("open");
      $("book").classList.add("showing");
      showSource(source, page);
    };
    row.append(button);
  }
  const test = make("button", "test", "Test me");
  test.onclick = () => startQuiz(sources[0], turn, test);
  row.append(test);

  // On a wide screen the book is already open, so turn to the best proof at once.
  if (window.matchMedia("(min-width: 861px)").matches) row.firstChild.click();
  return row;
}

function firstProofPage(source) {
  const sentence = source.sentences.find((s) => s.proof) || source.sentences[0];
  return sentence.places[0].page;
}

function showSource(source, page) {
  showPage(page, source.sentences, source.section);
  $("page-turns").replaceChildren();
  if (source.pages.length < 2) return;
  for (const number of source.pages) {
    const button = make("button", number === page ? "open" : "", String(number));
    button.setAttribute("aria-label", `Go to page ${number}`);
    button.onclick = () => showSource(source, number);
    $("page-turns").append(button);
  }
}

let latest = 0; // if two pages load at once, only the newest one is shown

async function showPage(number, sentences, section = "") {
  const mine = ++latest;
  $("sheet").classList.remove("covered");
  $("drop").hidden = true;
  $("viewer").hidden = false;
  $("book").classList.add("has-chapter");
  $("page-turns").replaceChildren();
  try {
    const response = await send(`/page/${topicId}/${number}`);
    const picture = make("img");
    picture.alt = `Page ${number} of the chapter`;
    picture.src = URL.createObjectURL(await response.blob());
    await picture.decode();
    URL.revokeObjectURL(picture.src);
    if (mine !== latest) return;

    const width = Number(response.headers.get("X-Page-Width"));
    const height = Number(response.headers.get("X-Page-Height"));
    $("page-label").textContent = section ? `Page ${number}, ${section}` : `Page ${number}`;
    $("sheet").replaceChildren(picture, ...strips(number, sentences, width, height));
    const target = $("sheet").querySelector(".proof") || $("sheet");
    target.scrollIntoView({ block: target === $("sheet") ? "start" : "center" });
  } catch (error) {
    if (mine === latest) $("page-label").textContent = error.message;
  }
}

// One strip of highlighter per printed line. Positions become percentages of the
// page, so they stay on the right words at any size.
function strips(number, sentences, width, height) {
  const lines = new Map();
  for (const sentence of sentences) {
    for (const place of sentence.places) {
      if (place.page !== number) continue;
      const key = place.bbox.join();
      lines.set(key, { bbox: place.bbox, proof: sentence.proof || lines.get(key)?.proof });
    }
  }
  return [...lines.values()].map(({ bbox: [left, top, right, bottom], proof }, index) => {
    const strip = make("div", proof ? "strip proof" : "strip");
    strip.style.left = `${(left / width) * 100}%`;
    strip.style.top = `${(top / height) * 100}%`;
    strip.style.width = `${((right - left) / width) * 100}%`;
    strip.style.height = `${((bottom - top) / height) * 100}%`;
    strip.style.animationDelay = `${index * 35}ms`;
    return strip;
  });
}

$("close-book").onclick = () => $("book").classList.remove("showing");

// ---------- 4. Test me ----------

const RESULTS = {
  full: "You covered every key point.",
  partial: "Partly there. The crossed points were missing.",
  missed: "Not yet. Read the highlighted lines and try again.",
};

async function startQuiz(source, turn, button) {
  button.disabled = true;
  turn.querySelector(".quiz")?.remove();
  const box = make("div", "quiz");
  const line = make("p", "waiting", "Writing a question from this passage");
  box.append(line);
  turn.append(box);
  try {
    const quiz = await post("/quiz", { topicId, chunkId: source.id });
    line.className = "";
    line.textContent = quiz.question;
    box.append(quizForm(quiz.quizId));
    box.querySelector("textarea").focus();
    $("sheet").classList.add("covered");
  } catch (error) {
    line.className = "error";
    line.textContent = error.message;
  }
  button.disabled = false;
}

function quizForm(quizId) {
  const form = make("form");
  const reply = make("textarea");
  reply.maxLength = 500;
  reply.setAttribute("aria-label", "Your answer");
  const check = make("button", "send", "Check my answer");
  const result = make("div");
  form.append(reply, check, result);
  form.onsubmit = async (event) => {
    event.preventDefault();
    check.disabled = true;
    result.replaceChildren(make("p", "waiting", "Checking your answer"));
    try {
      const marked = await post("/quiz/check", { topicId, quizId, reply: reply.value });
      const list = make("ul");
      for (const point of marked.points) {
        list.append(make("li", point.covered ? "covered" : "", point.text));
      }
      result.replaceChildren(make("p", "", RESULTS[marked.result]), list);
      $("sheet").classList.remove("covered");
    } catch (error) {
      result.replaceChildren(make("p", "error", error.message));
    }
    check.disabled = false;
  };
  return form;
}
