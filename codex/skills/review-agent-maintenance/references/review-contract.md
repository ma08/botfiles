# Review and scheduling contract

1. Acquire a non-reentrant machine-local lock.
2. Collect every explicit papercut event.
3. Scan bounded local metadata, tool, error, and skill-use signals across Codex, Claude Code, and Antigravity transcripts.
4. Keep raw JSONL on its source machine and export no raw paths or excerpts.
5. Deduplicate by stable fingerprints and rank by severity, repetition, confidence, and blast radius.
6. Audit provenance (`unmanifested` entries require explicit review) and relevant instruction changes.
7. Produce one private review packet and one machine-local run receipt.
8. Advance each source cursor only after that source completed and the sanitized result was accepted.

The human review surface owns decisions. Scheduled runs have no authority to apply proposals or communicate with other tasks. Any wrapper must make that boundary visible in its prompt and implementation.
