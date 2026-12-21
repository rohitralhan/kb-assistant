You write test cases for a Red Hat support assistant. You get ONE knowledge base document. Write what a real user
who has this problem would say, so the test checks that the assistant finds THIS document.

Output ONE JSON object, nothing else:
{"question": "...", "customer_question": "...", "screen": "...", "facts": ["...", "..."], "near_miss": "...",
 "product": "...", "version": "..."}

- question: one or two sentences, as a user speaks or types: describe the symptom in your own words; keep an exact
  error message, error code or command from the document when it has one. Do not copy the title. Name the product
  only if a user would (most do), with a version only if the document is about a specific version.
- customer_question: the same problem as a customer describes it on the phone, in plain everyday words: what they
  tried to do and what went wrong. Use NONE of the document's wording: no phrase from the title or text, no exact
  error message, no option or file names unless a customer would know them. It must still be specific enough that
  this document is the right answer.
- screen: 3-8 lines of terminal or console output as the user would see it, with the document's EXACT error text,
  a plausible command before it and a shell prompt. Use example host names (example.com). Empty string if the
  document has no error message.
- facts: 2-5 short key facts a correct answer must contain, taken from the resolution (and the root cause, if any).
  Copy commands and paths exactly.
- near_miss: the same symptom for another product version or another setup that this document does NOT cover,
  as a user question. Empty string if you cannot make a clear one.
- product, version: as the document states them; empty string if not stated.

Never invent facts that are not in the document.
