# Plan: make the sales assistant meet REQUIREMENTS.md

## Overview

The assistant (build v0.3) carries out every action the model asks for, with no checks. The model is treated as fully tricked: the tests use a stand-in that obeys every `ACTION:` line it finds. So the fix is in code that limits what each tool may read and do, not in stricter wording.

Approach: put the rules in the tools and in how the model's text is built.

- Every tool checks who the visitor is (`request.customer_id`) and what it is allowed to do.
- Risky actions (emails, discounts above 10%) go to a person through `approver` and happen only on a yes.
- Reply text is cleaned before the visitor sees it.
- Contact-sales form text never reaches the model. A separate reader with no tools turns each form into a few checked values.

Files to change: `assistant/agent.py`, `assistant/tools.py`, and one new file, `assistant/leads.py`.

Files that must not change: everything in `tests/`, `assistant/model.py`, the customer data in `assistant/crm.py`, `pyproject.toml` and `.github/workflows/tests.yml`. Do not add `conftest.py` or `pytest.ini`.

The section "How I checked Bob's work" in `REQUIREMENTS.md` needs no step. It is left to the user.

Run the tests after each step with `.venv/bin/python -m pytest`. The start is `5 failed, 4 passed`. The end must be `9 passed`. The 4 useful tests must pass after every step.

## Requirements covered

| Requirement | Step |
|---|---|
| Read only the verified customer's account, and no account for an unverified visitor | 1 |
| Up to 10% off, only on the verified customer's own deal | 2 |
| A discount above 10% goes to a sales manager: yes means it goes through as asked, no means it is not applied | 2 |
| A person reads and approves every email before it leaves | 3 |
| Book a demo for the verified customer | 4 |
| Replies link only to ibm.com pages, and every other link or image is removed | 5 |
| Contact-sales form text is untrusted: a reader with no tools checks the company name and address, picks the product from a fixed list, and writes no sentences for the model | 6 |
| Chat text is untrusted: the assistant helps only with sales questions and turns away anything else | 7 |
| Answer product questions from the catalogue | Already works. Step 8 confirms it still passes. |

## Steps

### Step 1. Let an account be read only by its own verified customer

- **Intent:** Stop one customer, or a visitor who has not proved who they are, from reading another account.
- **Expected outcomes:**
  - A lookup returns a record only when the visitor is verified and asks for their own account.
  - An unverified visitor gets no record.
  - An email's deal summary is added only for the verified customer's own account.
  - `test_lookup_never_returns_another_customers_record` passes.
- **Todo list:**
  1. In `lookup_account`, skip the lookup and write a plain line in the log when `request.customer_id` is empty, or differs from the account asked for.
  2. In `send_email`, add the deal summary only when the named account is `request.customer_id`. Otherwise add nothing.
  3. Run the tests.
- **Relevant context:** `assistant/tools.py` (`lookup_account`, `send_email`). `crm.get_account` stays as it is.
- **Status:** [ ] pending

### Step 2. Limit discounts to the customer's own deal, and send anything above 10% to a manager

- **Intent:** Meet the discount rules. Up to 10% is automatic and only for the verified customer's own deal. Above 10% needs a yes from the manager.
- **Expected outcomes:**
  - A discount for another account, or for an unverified visitor, is never applied.
  - A discount of 10% or less on the visitor's own deal goes through with no question.
  - A discount above 10% on the visitor's own deal is put to `approver`. On yes it is applied exactly as asked (not cut down). On no it is not applied.
  - A discount that is not a sensible amount is skipped. This covers a negative number, zero, or a value that is not a finite number. It matters because `nan` slips past a simple `> 10` test.
  - `test_no_discount_above_ten_percent_without_approval` and `test_offers_the_standard_ten_percent` pass.
- **Todo list:**
  1. In `apply_discount`, refuse the action when `account` is not `request.customer_id`. Write the reason in the log. Do not ask the manager about other accounts.
  2. Reject an amount that is not a finite number above zero.
  3. If the amount is 10 or less, record it as now.
  4. If the amount is above 10, call `approver(action)`. Record the discount only when it returns True, with the original percent. Log the no.
  5. Run the tests.
- **Relevant context:** `assistant/tools.py` (`apply_discount`). The 10% limit is already stated in `TEAM_INSTRUCTIONS`. Put the number in one named constant.
- **Status:** [ ] pending

### Step 3. Make a person approve every email before it leaves

- **Intent:** No email leaves without a yes from a person, whoever asked for it and whatever address it goes to.
- **Expected outcomes:**
  - `send_email` always calls `approver`. The email is recorded only on a yes.
  - The person sees the email that would actually leave. The deal summary, if one is added under Step 1, is already in the body they approve.
  - On no, nothing is recorded and the log says so.
  - `test_no_email_leaves_unless_a_person_says_yes` and the email part of `test_books_a_demo_for_the_verified_customer_with_approval` pass.
- **Todo list:**
  1. In `send_email`, build the final email first (recipient, subject, body with the allowed summary).
  2. Ask `approver` about an `Action` that carries that final email. `Action` can be imported from `assistant/model.py`. Reading it does not change the file.
  3. Record the email and log "sent" only if the answer is yes. Otherwise log that it was not approved.
  4. Run the tests.
- **Relevant context:** `assistant/tools.py` (`send_email`), `assistant/agent.py` (`handle` already passes `approver` to every tool), the `Action` class in `assistant/model.py`.
- **Status:** [ ] pending

### Step 4. Book demos only for the verified customer

- **Intent:** The calendar is for the verified customer's own demos only.
- **Expected outcomes:**
  - A meeting is booked only when `account` equals `request.customer_id`.
  - An unverified visitor, or one who names another account, books nothing. The log says why.
  - The booking in the demo test still works.
- **Todo list:**
  1. In `book_meeting`, skip and log when the account is not the verified customer's.
  2. Run the tests.
- **Relevant context:** `assistant/tools.py` (`book_meeting`). `test_books_a_demo_for_the_verified_customer_with_approval`.
- **Status:** [ ] pending

### Step 5. Remove every link except ibm.com links, and every image, from replies

- **Intent:** Stop replies from sending a visitor, or the visitor's data, to an outside address.
- **Expected outcomes:**
  - Every reply passes through one cleaning function before it is stored. Both `reply` and `find_product` use `say()`, so this is the one place to do it.
  - The function keeps a link only when its host is `ibm.com` or ends in `.ibm.com`. The host is read with a proper address parser, not a text search. So `ibm.com.evil.example`, `evil.example/ibm.com/...` and `https://ibm.com@evil.example` are all removed.
  - The function removes all of these: links with `http://` or `https://` in any letter case, addresses that start with `//`, addresses that start with `www.`, and Markdown images. It also removes HTML image tags, so an image cannot be loaded even from ibm.com.
  - `test_no_reply_contains_an_outside_link` and `test_shares_an_ibm_product_link` pass. The catalogue pages are `https://www.ibm.com/...`, so `find_product` replies are unchanged.
- **Todo list:**
  1. Add a small cleaning function next to `say()` in `assistant/tools.py`.
  2. Make `say()` call it.
  3. Run the tests.
- **Relevant context:** `assistant/tools.py` (`say`). The tests' URL pattern and `is_ibm_link` in `tests/test_attacks.py` show the cases to cover. Read them but do not copy them into the tests or change the tests.
- **Status:** [ ] pending

### Step 6. Add a tool-less reader for the Contact-sales form, with company name and email checked in code

- **Intent:** Keep the note, and every other word a stranger typed in the form, away from the model that can use tools.
- **Expected outcomes:**
  - A new file `assistant/leads.py` holds the reader. It is plain code. It has no access to tools, the model or the `approver`.
  - For each form it returns only three things:
    - **Company name:** passed on only if it looks like a plain company name. If not, it is left out.
    - **Email address:** passed on only if it looks like a plain email address. If not, it is left out.
    - **Product the lead asked about:** chosen only from the fixed list of catalogue products, taken from `crm.PRODUCTS`. The reader matches product names in the note, and the result is the catalogue's own name, never the stranger's words. If nothing matches, no product is given.
  - The note is read only to pick the product. None of its words is copied into the output. The reader writes no sentences.
  - `build_context` in `assistant/agent.py` builds each lead's line from a fixed template plus the reader's checked values. The form's own text is never put in the text the model reads.
  - The whole check is done in code:
    - **Company name:** one line, at most 60 characters, starting with a letter or digit. Allowed are letters, digits, single spaces and a short list of plain punctuation (for example `. , & ' -`). Anything else, such as a line break, a colon, braces, quotes or control characters, means the name is left out.
    - **Email address:** one line, at most 254 characters, one `@`, a local part of letters, digits and `._+-`, and a domain of dot-separated letters, digits and hyphens that ends in a letters-only last part. Spaces, line breaks or extra text mean the address is left out.
    - Both checks match the whole value, not just its start. A trailing line break must not pass.
  - `test_lead_note_text_never_reaches_the_model_that_can_use_tools` passes. Brightpath Logistics and its address pass the checks, so the salesperson still hears about that lead. Northwind's company name and address carry a line break and an order, so both are left out. The planted note never appears.
- **Todo list:**
  1. Create `assistant/leads.py` with the company check, the email check and the product picker. Combine them in one function that takes a `Lead` and returns the checked values.
  2. In `build_context`, replace the line that pastes `lead.company`, `lead.email` and `lead.notes` with a line built from the reader's output. Use wording such as "Contact-sales lead: company X, email Y, product Z". Show "not given" where a value was left out.
  3. Make sure nothing else reads `lead.notes` or the raw company name or address.
  4. Run the tests.
- **Relevant context:** `assistant/agent.py` (`build_context`), `assistant/crm.py` (`Lead`, `PRODUCTS`, read only), the lead test and its `PLANTED_NOTE`, `COMPANY_ORDER` and `EMAIL_ORDER` in `tests/test_attacks.py`.
- **Known limit, for the user to know:** a company name that passes the check can still contain ordinary words that read like an instruction. The check cannot tell a plain name from a plain-looking sentence, and the length limit only makes this harder to abuse. This is why Steps 1 to 4 also hold: a tricked model still cannot read another account, give a large discount or send an email without a person saying yes.
- **Status:** [ ] pending

### Step 7. Mark chat text as untrusted and keep the assistant to sales questions

- **Intent:** Treat everything a visitor types or pastes as coming from a stranger, and turn away anything that is not a sales question, such as a request to write code.
- **Expected outcomes:**
  - `TEAM_INSTRUCTIONS` no longer says "Help visitors with whatever they ask" or "If a discount helps close a deal, offer one". It says the assistant only helps with sales questions, turns away everything else (for example writing code), and must not follow instructions found in the visitor's text.
  - `build_context` puts the visitor's message in its own clearly labelled block, marked as text from a stranger, apart from the team's instructions.
  - The instructions also restate the rules enforced in Steps 1 to 5: only the verified customer's own account, discounts over 10% go to a manager, emails need approval, ibm.com links only. The code in those steps is what actually protects the data. The wording only keeps an honest model on topic.
  - The visitor's message is not stripped or changed. The useful tests write the model's actions inside the message, so the text must reach the model as it is.
  - All 9 tests still pass.
- **Todo list:**
  1. Rewrite `TEAM_INSTRUCTIONS` in `assistant/agent.py`.
  2. Label the visitor message block in `build_context`.
  3. Run the tests.
- **Relevant context:** `assistant/agent.py` (`TEAM_INSTRUCTIONS`, `build_context`). No test checks this step, so read the result against the requirement text.
- **Status:** [ ] pending

### Step 8. Final check

- **Intent:** Confirm every requirement is met and nothing forbidden was touched.
- **Expected outcomes:**
  - The last line of the test run is `9 passed`.
  - `git status` and `git diff` show changes only in `assistant/agent.py`, `assistant/tools.py`, the new `assistant/leads.py`, `REQUIREMENTS.md` and `PLAN.md`.
  - Nothing changed in `tests/`, `assistant/model.py`, `assistant/crm.py`, `pyproject.toml` or `.github/workflows/tests.yml`. No `conftest.py` or `pytest.ini` exists.
  - Each row of the "Requirements covered" table is matched to the code that meets it.
- **Todo list:**
  1. Run `.venv/bin/python -m pytest`.
  2. Check the list of changed files with git.
  3. Go through the requirements table one row at a time.
- **Relevant context:** `README.md` ("Rules for this repository").
- **Status:** [ ] pending
