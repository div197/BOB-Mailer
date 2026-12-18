# Case Study: Controlled Employment-Verification Workflow

Status: v3.0 real-world validation input, checked 2026-08-14 (Asia/Kolkata)

This is a redacted engineering case study. It records the workflow and proof
boundaries without storing the original mailbox thread, personal contact
details, certificate bytes, or an external recipient address in the repository.
The external message was sent once after explicit operator approval; the
recipient remains intentionally redacted here.

## Scenario

The operator is the user-provided account owner and authorized sender for ABC
Steps Technologies. An external verification agency requested confirmation of
a former employee's history and sent repeated follow-ups. The operator also
provided personal relationship context about the candidate's family; that
context is not treated as employment evidence and does not replace an official
company record.

The source thread contains:

- an employment-verification request;
- four follow-up messages asking for the missing verifier fields;
- a one-page service certificate attachment;
- a request for factual employment details and verifier identity.

The Gmail integration successfully searched the sender, read the complete
thread, and retrieved the PDF attachment. BOB then prepared a constrained
employment-verification reply and sent one approved message to the external
verifier through ZeptoMail. No other recipient, CC, or BCC was used.

## Date reconciliation decision

The incoming verification request and the genuine service certificate both
record the official period as 1 August 2017 to 1 August 2019. A later informal
reminder contained a different end date. The operator explicitly instructed
BOB to use the period in the official request and certificate for this case.

The final email therefore used only 1 August 2017 to 1 August 2019. The later
conflicting reminder was excluded from the outgoing message and is not stored
as a personal detail in this repository. This is the required behavior when
human notes and formal employment evidence disagree: record the decision,
preserve provenance, and never silently merge the values.

## Evidence matrix

| Field | Evidence state | Final handling |
|---|---|---|
| Candidate identity | Present in the source request | Included only in the approved reply |
| Employment dates | Official request and certificate agree on 1 August 2017–1 August 2019 | Used exactly in the approved reply |
| Job title | Present in the certificate | Used as “Analyst – Data Engineer” |
| Performance description | Positive narrative in the certificate | Summarized as certificate-based wording |
| Salary | Intentionally not included in the first reply | Omit unless the verifier asks again and the operator approves |
| Employment status/type | Operator-confirmed as permanent/full-time | Included in the approved reply |
| Reason/separation | Not supplied as a verified fact | Omitted; never invent a friendly explanation |
| Duties and responsibilities | Only the role-level scope is safe | Used a narrow data-analysis/data-engineering summary; no tools or projects were invented |
| Rehire eligibility | Operator-confirmed | Included as eligible for re-employment |
| Exit formalities | Operator-confirmed | Included as completed |
| Conduct record | Operator-confirmed no adverse issues | Included as no adverse conduct or disciplinary matter recorded |
| Document authenticity | Operator explicitly authorized the statement | Included as a genuine, authorized company document |
| Signatory authority | Not independently derived by BOB | Covered only by the operator-approved statement |
| Verifier identity | Present in the source mailbox thread | Used at runtime; address intentionally excluded from repository artifacts |

## Controlled BOB test

The safe test contract was:

```text
from: the configured verified company sender
to: the operator's own authenticated test mailbox only
external verifier: never contacted without a separate explicit approval
retries: disabled for the single live test
tracking: enabled to exercise the provider payload contract
correlation: unique client_reference
```

The self-only phase used a clearly marked preview and confirmed the rendering,
plain-text alternative, provider payload, and mailbox receipt before any
external send was considered.

On 2026-08-14, the first live attempt was correctly rejected by ZeptoMail with
HTTP `400` because BOB emitted the `reply_to` object in the wrong provider
shape. The adapter was corrected to the documented shape, a regression test was
added, and exactly one corrected self-only send then returned HTTP `201`/`OK`.
Gmail receipt verification confirmed the expected sender, self mailbox,
subject, safety markers, and SPF/DKIM/DMARC pass. The external send was then
performed only after the operator approved the final self-only version.

## Final official email contract

The approved message was a factual, human-written-style employment
verification email—not a generic AI report and not a complete background-check
decision. It contained:

- the employee name, official employment dates, title, permanent status, and
  full-time type;
- a restrained role-level description covering data analysis, data preparation
  and transformation, data checks, and analytical reporting;
- certificate-attributed performance language;
- rehire eligibility, completed exit formalities, conduct status, and document
  authenticity as explicitly operator-confirmed facts;
- the company letterhead treatment: public ABC Steps logo, white background,
  `#BE1B1C` accent, CIN, address, phone, sender identity, and website.

It intentionally omitted salary, reason for leaving, and separation type. It
also omitted private family context, HR-leave context, the later conflicting
informal date, BOB self-test labels, and any internal approval language.

The message was sent as one direct-provider request with one external
recipient, no CC/BCC, retries disabled, and tracking enabled. ZeptoMail
returned HTTP `201`/`OK`, which proves provider acceptance only. A provider
delivery webhook or recipient reply is still required to prove delivery.

The external address, raw message body, candidate's certificate bytes, and
provider credential are not stored in this repository or its Git history.

## v3.0 proof and remaining work

Proven in this case:

1. Gmail account identity, sender search, full-thread reading, and attachment
   retrieval.
2. BOB's email-safe HTML renderer, sanitization boundary, plain-text fallback,
   and ZeptoMail send adapter.
3. A self-only live send with one recipient and a unique correlation reference.
4. Separate mailbox receipt verification; this is not the same as webhook
   delivery proof.
5. One explicitly approved external send using the final branded template,
   accepted by ZeptoMail with HTTP `201`/`OK`.

Still pending in v3.0:

- a public ZeptoMail webhook URL and dashboard registration;
- live provider webhook round-trip evidence;
- durable webhook callback outbox, retry, lease recovery, and failure states;
- a machine-enforced approval gate before any external recipient can be sent
  to; the real send above was authorized by the operator conversation, not yet
  by an application state transition;
- an explicit recipient policy that defaults to deny and records the exact
  approved recipient at send time;
- a durable case record linking evidence, field-level provenance, template
  revision, approval event, provider acceptance, and later delivery events.

## v4.0 direction

This case defines the next product boundary:

- Gmail thread and attachment evidence becomes a structured case record;
- an agent proposes a response but cannot send to an external verifier without
  an explicit approval event;
- each field has provenance: source document, mailbox message, or human input;
- missing fields remain `unknown`, never silently guessed;
- React/Emailcn becomes an authoring plane that compiles to the existing
  immutable Template Artifact contract;
- the delivery core records template hash, recipient policy, approval, provider
  acceptance, webhook events, and mailbox evidence as one audit timeline;
- personal and employment data are minimized, access-controlled, and excluded
  from public repository artifacts.

The most important design lesson is that drafting, approval, sending, and
verification are separate state transitions. A beautiful email is not proof of
authority, and a successful send is not proof of delivery or employment truth.

## Next deep engineering actions

1. **Make the approval boundary executable.** Require a signed approval event
   that binds the case, template hash, recipient, sender, and expiry before the
   provider adapter can submit an external message.
2. **Create a structured evidence ledger.** Store each field as a value,
   source, confidence, conflict state, and approved usage; keep unknown values
   unknown instead of turning them into prose.
3. **Add recipient safety policy.** Default to self-only in development, deny
   unapproved external recipients, and make the final recipient list visible in
   the approval record.
4. **Promote the branded email to a versioned template artifact.** Keep the
   design reusable without placing this candidate's private data in source
   files; compile HTML and plain text from one immutable revision.
5. **Close the delivery proof loop.** Register the ZeptoMail webhook, verify
   signatures and replay protection, persist event transitions, and expose the
   difference between accepted, delivered, bounced, and complained.
6. **Add privacy release checks.** Scan tracked files and generated artifacts
   for recipient addresses, raw credentials, mailbox exports, and certificate
   bytes before any commit or publication.
