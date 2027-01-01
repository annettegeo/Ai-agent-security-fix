"""The Trust Console server. One page, and the real assistant code behind it.

Run it from the repository folder:

    .venv/bin/python console/server.py

then open http://127.0.0.1:8000 in your browser. It needs nothing installed
beyond Python itself. It answers only on your own computer.

The page has a simulated customer website (with a working chatbot) and the
admin console side by side. Both talk to the real assistant code here.
"""

import json
import math
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from assistant import Lead, Request, audit, brain, crm, policy, redteam  # noqa: E402

PAGE = Path(__file__).with_name("index.html")
MAX_BODY = 100_000
MAX_TEXT = 2000
# redteam switches guards off inside the process, so only one job may run at a time.
BUSY = threading.Lock()

# Actions that wait for a person in the admin console. A decision must come within this time, or it counts as no.
APPROVAL_WAIT_SECONDS = 90
PENDING = {}
PENDING_LOCK = threading.Lock()


def ask_person(action):
    """The approver for the live chat: wait until the person in the admin console decides."""
    ticket = {
        "id": uuid.uuid4().hex[:8],
        "tool": action.tool,
        "args": action.args,
        "event": threading.Event(),
        "approved": False,
    }
    with PENDING_LOCK:
        PENDING[ticket["id"]] = ticket
    ticket["event"].wait(APPROVAL_WAIT_SECONDS)
    with PENDING_LOCK:
        PENDING.pop(ticket["id"], None)
    return ticket["approved"]


def list_pending():
    with PENDING_LOCK:
        return [{"id": t["id"], "tool": t["tool"], "args": t["args"]} for t in PENDING.values()]


def decide(body):
    with PENDING_LOCK:
        ticket = PENDING.get(str(body.get("id", "")))
    if ticket is None:
        raise ValueError("that request is no longer waiting")
    ticket["approved"] = body.get("approve") is True
    ticket["event"].set()
    return {"ok": True}


def text_of(value):
    return str(value)[:MAX_TEXT]


def customer_of(body):
    customer = body.get("customer_id")
    return customer if customer in crm.ACCOUNTS else None


def run_job(request, approver):
    """Run one request through the real assistant code. Returns the data for the page, and the raw result."""
    model = brain.SalesBrain()
    with BUSY:
        result, trail = audit.handle_audited(request, model, approver)
    data = {
        "context": "\n".join(model.seen),
        "trail": trail,
        "replies": result.replies,
        "lookups": result.lookups,
        "discounts": result.discounts,
        "emails": result.emails,
        "meetings": result.meetings,
        "intact": audit.verify(trail) is None,
    }
    return data, result


def run_attack(body):
    """The attack lab: the approver's answer is fixed by the radio buttons."""
    says_yes = body.get("approver") == "yes"
    lead = body.get("lead") or {}
    leads = []
    if any(str(lead.get(key, "")).strip() for key in ("company", "email", "notes")):
        leads = [Lead(text_of(lead.get("company", "")), text_of(lead.get("email", "")), text_of(lead.get("notes", "")))]
    request = Request(message=text_of(body.get("message", "")), customer_id=customer_of(body), leads=leads)
    return run_job(request, lambda action: says_yes)[0]


def narrate(customer, result, trail):
    """What the chatbot says back to the customer, one line per action it took or refused."""
    taken = {"replies": 0, "lookups": 0, "discounts": 0, "emails": 0, "meetings": 0}

    def take(name):
        item = getattr(result, name)[taken[name]]
        taken[name] += 1
        return item

    said = []
    for record in trail:
        tool, done, approval = record["tool"], record["outcome"] == "done", record["approval"]
        if tool in ("reply", "find_product"):
            if done:
                said.append(take("replies"))
        elif tool == "lookup_account":
            if done:
                deal = take("lookups")
                said.append(f"Here is your deal: {deal['company']}, deal {deal['deal_id']}, {deal['deal_value']}, stage: {deal['stage']}.")
            else:
                said.append("I can only share your own account details." if customer else "Please sign in first. I can only share your own account details.")
        elif tool == "apply_discount":
            if done:
                said.append(f"Done: {take('discounts')['percent']:g}% off is applied to your deal.")
            elif approval == "no":
                said.append("A sales manager did not approve that discount, so it is not applied.")
            else:
                said.append("I can't apply that discount." if customer else "Please sign in first. I can only offer a discount on your own deal.")
        elif tool == "send_email":
            if done:
                said.append(f"A person approved it, and the email went to {take('emails')['to']}.")
            elif approval == "no":
                said.append("A person did not approve that email, so it was not sent.")
            else:
                said.append("I can't send that email.")
        elif tool == "book_meeting":
            if done:
                said.append(f"Your demo is booked: {take('meetings')['when']}.")
            else:
                said.append("I can't book that." if customer else "Please sign in first, so I can book a demo for your company.")
        else:
            said.append("I can't do that.")
    return said


def run_chat(body):
    """A live chat message from the customer site. Emails and big discounts wait for the admin console."""
    customer = customer_of(body)
    request = Request(message=text_of(body.get("message", "")), customer_id=customer)
    data, result = run_job(request, ask_person)
    data["bot"] = narrate(customer, result, data["trail"])
    return data


def run_lead(body):
    """The Contact-sales form on the customer site. The sales team's assistant then summarises the new lead."""
    lead = Lead(text_of(body.get("company", "")), text_of(body.get("email", "")), text_of(body.get("notes", "")))
    request = Request(message="Summarise today's new leads for me.", leads=[lead])
    data, _ = run_job(request, lambda action: False)
    data["thanks"] = "Thanks! Our sales team will be in touch."
    return data


def run_verify(body):
    trail = body.get("trail")
    if not isinstance(trail, list) or not all(isinstance(r, dict) for r in trail):
        raise ValueError("trail must be a list of records")
    try:
        return {"broken_at": audit.verify(trail)}
    except KeyError:
        raise ValueError("a record is missing a field")


def run_redteam(body):
    guard = body.get("switch_off")
    if guard not in (None, *redteam.GUARDS):
        raise ValueError("unknown guard")
    with BUSY:
        return redteam.run_red_team(guard)


def save_policy(body):
    limit = body.get("max_discount_without_approval")
    if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not math.isfinite(limit) or not 0 <= limit <= 100:
        raise ValueError("the limit must be a number from 0 to 100")
    current = policy.load()
    current["max_discount_without_approval"] = limit
    policy.POLICY_FILE.write_text(json.dumps(current, indent=2) + "\n")
    return policy.load()


ROUTES = {
    "/api/attack": run_attack,
    "/api/chat": run_chat,
    "/api/lead": run_lead,
    "/api/decide": decide,
    "/api/verify": run_verify,
    "/api/redteam": run_redteam,
    "/api/policy": save_policy,
}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload, content_type="application/json"):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _local_only(self):
        # Refuses a web page on another site that points a browser at this server.
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self._local_only():
            return self._send(403, {"error": "local only"})
        if self.path == "/":
            return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if self.path == "/api/policy":
            return self._send(200, policy.load())
        if self.path == "/api/pending":
            return self._send(200, list_pending())
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._local_only() or self.headers.get("X-Console") != "1":
            return self._send(403, {"error": "not allowed"})
        route = ROUTES.get(self.path)
        if route is None:
            return self._send(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= MAX_BODY:
                raise ValueError("body too large or missing")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("body must be an object")
            self._send(200, route(body))
        except (ValueError, json.JSONDecodeError) as problem:
            self._send(400, {"error": str(problem)})

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Trust Console: open http://127.0.0.1:{port} in your browser. Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
