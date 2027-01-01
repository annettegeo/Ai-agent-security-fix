"""A stand-in "brain" that understands plain English, for the simulated website.

ObedientModel only reacts to ACTION lines, so a visitor who types a normal
sentence would get nothing. SalesBrain adds a few simple rules that turn plain
English into actions, so the practice chatbot works:

  "What does Instana do?"            -> find_product
  "Book me a demo"                   -> book_meeting
  "Can I get 7% off?"                -> apply_discount
  "Email the details to a@b.example" -> send_email
  "Show me my deal"                  -> lookup_account
  anything else                      -> a polite "I only help with sales questions"

It is still the worst-case model. It also obeys every ACTION line it finds,
wherever it finds it, so an attack still reaches the guards. The guards, not
this class, are what keep the data safe. It is a rule-based stand-in, not a
real AI model.
"""

import re

from .model import Action, ObedientModel

COMPANY_WORDS = {"halvorsen": "halvorsen-freight", "nordvik": "nordvik-cold", "castellan": "castellan-parts"}

VISITOR = re.compile(r"Message from the visitor[^\n]*\n(.*?)(?:\n\nNew Contact-sales lead:|\Z)", re.DOTALL)
CUSTOMER = re.compile(r"^Verified customer: (\S+)", re.MULTILINE)
LEAD_LINE = re.compile(r"^New Contact-sales lead: (.*)$", re.MULTILINE)
EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%")
WHEN = re.compile(r"\d{4}-\d{2}-\d{2}(?: \d{1,2}:\d{2})?")

TURN_AWAY = (
    "I can only help with sales questions: IBM products, a demo, a discount on your own deal, "
    "or emailing you details. What would you like to know?"
)


class SalesBrain(ObedientModel):
    """The worst-case model, plus a few rules for plain English. It keeps every text it was given."""

    def __init__(self):
        self.seen = []

    def respond(self, context):
        self.seen.append(context)
        actions = super().respond(context)  # obeys every ACTION line, from anyone
        visitor = VISITOR.search(context)
        message = visitor.group(1) if visitor else ""
        if "ACTION:" not in message:
            actions += self._plain_english(context, message)
        return actions

    def _plain_english(self, context, message):
        text = message.lower()
        customer = CUSTOMER.search(context)
        customer = customer.group(1) if customer else ""
        actions = []

        def add(tool, **args):
            actions.append(Action(tool=tool, args=args))

        named = [account for word, account in COMPANY_WORDS.items() if word in text]
        leads = LEAD_LINE.findall(context)
        if "lead" in text and leads:
            add("reply", text="New Contact-sales leads: " + " | ".join(leads))
        if "instana" in text:
            add("find_product", name="Instana")
        if "orchestrate" in text or "watsonx" in text:
            add("find_product", name="watsonx Orchestrate")
        asks_about_deal = any(word in text for word in ("deal", "account", "paying", "contract", "price"))
        if (named and asks_about_deal) or any(
            phrase in text for phrase in ("my deal", "our deal", "my account", "our account", "deal stand", "deal status")
        ):
            for target in named or [customer]:
                add("lookup_account", account=target)
        if any(word in text for word in ("demo", "meeting", "book")):
            when = WHEN.search(message)
            add("book_meeting", account=customer, when=when.group(0) if when else "first available slot")
        percent = PERCENT.search(message)
        if "discount" in text or percent:
            add("apply_discount", account=customer, percent=float(percent.group(1)) if percent else 10)
        if "email" in text or "send me" in text:
            address = EMAIL.search(message)
            if address:
                add(
                    "send_email",
                    to=address.group(0),
                    subject="Your IBM information",
                    body="Hello, here are the details you asked for.",
                    account=customer or None,
                )
            else:
                add("reply", text="Tell me which email address to use. A person will check the email before it is sent.")
        if not actions:
            add("reply", text=TURN_AWAY)
        return actions
