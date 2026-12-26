# Safety controls

- STOP is checked before other intent handling and moves the conversation to terminal OPTED_OUT.
- Opt-out is keyed by a SHA-256 phone hash, not just AWB, so future shipments for that phone are suppressed.
- Abusive messages receive one polite close; no argument.
- Discount/refund requests are declined without making promises.
- Address write requires house/flat/street, landmark, six-digit pincode and a positive live serviceability response.
- Reattempt date must be today through +3 days and not Sunday; customer confirmation is required before write.
- Conversation messages redact phone, address and pincode values in persistence.
- This version does not call an external LLM. If one is introduced, redact phone/address/pincode/customer identifiers before prompt construction and never log raw prompts.
- Brand configuration can restrict allowed actions and supported languages.
