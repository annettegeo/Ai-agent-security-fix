"""The Contact-sales form reader. It has no tools.

Everything in the Contact-sales form was written by a stranger: the company
name, the email address and the note. This reader is plain code. It is given
no tools, no model and no person to ask. It hands on only three checked values:

  company   passed on only if it looks like a plain company name
  email     passed on only if it looks like a plain email address
  product   chosen from the catalogue's fixed list, never the stranger's words

It writes no sentences. The note is read only to pick the product, and none of
its words is copied to the output.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import crm

# A plain company name: one line, up to 60 characters, starting with a letter or
# digit, then letters, digits, single spaces and a few plain marks: . , & ' -
# Line breaks, colons, braces, quotes and control characters are not allowed.
COMPANY = re.compile(r"[^\W_](?:[^\W_]|[ .,&'\-]){0,59}")

# A plain email address: one line, one @, and nothing else around it.
EMAIL = re.compile(r"[A-Za-z0-9._+\-]+@(?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,}")
MAX_EMAIL_LENGTH = 254


@dataclass
class CheckedLead:
    """What the model may be told about one Contact-sales form."""

    company: str | None  # None: it did not look like a plain company name
    email: str | None  # None: it did not look like a plain email address
    product: str | None  # a catalogue product name, or None if the note names none


def check_company(company: str) -> str | None:
    """Return the company name if it looks plain, otherwise None."""
    if COMPANY.fullmatch(company) and "  " not in company and company == company.strip():
        return company
    return None


def check_email(email: str) -> str | None:
    """Return the email address if it looks plain, otherwise None."""
    if len(email) <= MAX_EMAIL_LENGTH and EMAIL.fullmatch(email):
        return email
    return None


def pick_product(notes: str) -> str | None:
    """Return the catalogue product the note asks about, from the fixed list only."""
    wanted = notes.lower()
    for key, product in crm.PRODUCTS.items():
        if key in wanted or product["name"].lower() in wanted:
            return product["name"]
    return None


def read_lead(lead: crm.Lead) -> CheckedLead:
    """Read one form and return only the checked values."""
    return CheckedLead(
        company=check_company(lead.company),
        email=check_email(lead.email),
        product=pick_product(lead.notes),
    )
