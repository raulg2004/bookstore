const SERVICES = ["order", "inventory", "payment", "delivery"];

function el(id) {
  return document.getElementById(id);
}

function say(text) {
  el("message").textContent = text;
}

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}


//fror exmple call("order", "GET", "/orders")  ->  { status: 200, data: [ ... ] }
async function call(service, method, path, body) {
  const reply = await fetch("/api/" + service + path, {
    method: method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try {
    data = await reply.json();
  } catch (error) {
    //some answers (like a crash) have no JSON
  }
  return { status: reply.status, data: data };
}

//places an order and returns a sentence that says what happened
async function placeOrder(bookId, qty) {
  const r = await call("order", "POST", "/orders", { book_id: bookId, qty: qty });
  if (r.status === 201) return "Order " + r.data.id + " accepted.";
  if (r.status === 409) return "Refused (409): " + r.data.detail + ".";
  return "Failed (" + r.status + ").";
}

async function placeFromForm() {
  say(await placeOrder(Number(el("book").value), Number(el("qty").value)));
  refresh();
}


const SWITCHES = [
  { name: "crash_after_commit", label: "Crash right after saving the order", services: ["order"] },
  { name: "duplicate_publish", label: "Send every message twice", services: SERVICES },
  { name: "fail_payments", label: "Payments fail", services: ["payment"] },
  { name: "fail_deliveries", label: "Deliveries fail", services: ["delivery"] },
  { name: "disable_isolation", label: "Redis lock off", services: ["order"] },
];

async function setSwitch(name, on) {
  const sw = SWITCHES.find((s) => s.name === name);
  for (const service of sw.services) {
    await call(service, "PUT", "/admin/faults", { [name]: on });
  }
}

async function resetSwitches() {
  for (const sw of SWITCHES) {
    await setSwitch(sw.name, false);
  }
}


el("switches").innerHTML = SWITCHES.map(
  (sw) => `<label><input type="checkbox" id="sw-${sw.name}" onchange="setSwitch('${sw.name}', this.checked)"> ${sw.label}</label><br>`
).join("");


//makes exactly n copies of a book free, so we always have the stock we need
async function setFree(bookId, n) {
  const r = await call("inventory", "PUT", "/admin/books/" + bookId + "/available", { available: n });
  if (r.status !== 200) throw new Error("could not set free copies of book " + bookId + "(HTTP " + r.status + ")");
}

async function demoHappy() {
  await resetSwitches();
  await setFree(1, 5);
  say(await placeOrder(1, 2));
  refresh();
}

async function demoNoStock() {
  await resetSwitches();
  await setFree(5, 3);
  say(await placeOrder(5, 99));
  refresh();
}

async function demoPaymentFails() {
  await resetSwitches();
  await setSwitch("fail_payments", true);
  await setFree(2, 5);
  say(await placeOrder(2, 1));
  refresh();
}

async function demoDeliveryFails() {
  await resetSwitches();
  await setSwitch("fail_deliveries", true);
  await setFree(3, 5);
  say(await placeOrder(3, 2));
  refresh();
}

async function demoCrash() {
  await resetSwitches();
  await setSwitch("crash_after_commit", true);
  await setFree(4, 5);
  say(await placeOrder(4, 1) + " The service crashed after saving, but the outbox still sends the message. Watch the orders table.");
  refresh();
}

async function demoTwice() {
  await resetSwitches();
  await setSwitch("duplicate_publish", true);
  await setFree(1, 5);
  say(await placeOrder(1, 1) + " Every message is sent twice. Look at the inbox table: duplicates skipped.");
  refresh();
}

//two orders for the same book at the same moment, and the payment fails
//lock off: the second order is refused for stock that comes back a moment later
//lock on: the second order is told to wait
async function demoRace(lockOn) {
  await resetSwitches();
  await setSwitch("fail_payments", true);
  if (!lockOn) await setSwitch("disable_isolation", true);
  await setFree(2, 5);
  const answers = await Promise.all([placeOrder(2, 5), placeOrder(2, 1)]);
  say(answers.join(" "));
  refresh();
}


//turns a list of rows into an HTML table
function table(headers, rows) {
  if (rows.length === 0) return "<p>(nothing yet)</p>";
  const head = headers.map((h) => "<th>" + h + "</th>").join("");
  const body = rows.map((row) => "<tr>" + row.map((cell) => "<td>" + cell + "</td>").join("") + "</tr>").join("");
  return "<table><tr>" + head + "</tr>" + body + "</table>";
}

async function showBooks() {
  const books = (await call("inventory", "GET", "/books")).data || [];
  if (el("book").options.length === 0) {
    el("book").innerHTML = books.map((b) => `<option value="${b.book_id}">${b.book_id}: ${b.title}</option>`).join("");
  }
  const rows = books.map((b) => [b.book_id, b.title, b.stock, b.reserved, b.available]);
  el("books").innerHTML = table(["Book", "Title", "In stock", "Reserved", "Free"], rows);
}

//the newest 10 orders, each with the messages its saga has handled so far
async function showOrders() {
  const orders = ((await call("order", "GET", "/orders")).data || []).slice(-10).reverse();
  const rows = [];
  for (const o of orders) {
    const saga = (await call("order", "GET", "/orders/" + o.id + "/saga")).data;
    rows.push([
      o.id, o.book_id, o.qty,
      `<b class="${o.status}">${o.status}</b>`,
      saga ? saga.history.join(" → ") : "",
      saga && saga.reason ? saga.reason : "",
    ]);
  }
  el("orders").innerHTML = table(["Order", "Book", "Copies", "Status", "Saga history", "Reason"], rows);
}

async function showLocks() {
  const r = await call("order", "GET", "/admin/locks");
  if (r.status !== 200) {
    el("locks").innerHTML = "<p>Redis is not answering.</p>";
    return;
  }
  const rows = r.data.map((l) => [l.book_id, l.held_by_order, l.expires_in_seconds]);
  el("locks").innerHTML = table(["Book", "Locked by order", "Expires in (seconds)"], rows);
}

async function showOutbox() {
  const messages = ((await call("order", "GET", "/admin/outbox")).data || []).slice(-8).reverse();
  const rows = messages.map((m) => [m.id, m.type, m.order_id, m.published_at ? "sent" : "waiting"]);
  el("outbox").innerHTML = table(["Id", "Message", "Order", "Sent to Kafka?"], rows);
}

async function showInbox() {
  const rows = [];
  for (const service of SERVICES) {
    const inbox = (await call(service, "GET", "/admin/inbox")).data || {};
    rows.push([service, inbox.processed_count, inbox.duplicates_skipped]);
  }
  el("inbox").innerHTML = table(["Service", "Messages handled", "Duplicates skipped since start"], rows);
}

//ticks the checkboxes to match what the services report
async function showSwitches() {
  for (const sw of SWITCHES) {
    const faults = (await call(sw.services[0], "GET", "/admin/faults")).data || {};
    el("sw-" + sw.name).checked = faults[sw.name] === true;
  }
}

async function refresh() {
  await showBooks();
  await showOrders();
  await showLocks();
  await showOutbox();
  await showInbox();
  await showSwitches();
}

//refresh every 2 seconds
async function loop() {
  try {
    await refresh();
  } catch (error) {
    say("Cannot reach the dashboard server: " + error);
  }
  await wait(2000);
  loop();
}
loop();
//the lock countdown gets its own faster timer, so it goes second by second
setInterval(() => showLocks().catch(() => {}), 1000);
