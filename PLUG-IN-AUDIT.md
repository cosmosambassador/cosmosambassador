# Plug-In Audit Brief
**For collaborators and friends of the Vivarium-AEON ecosystem**

## The Rule
A name on the roster is not a live agent. A plug-in is an agent with a real endpoint that can run, respond, and report back. Text-only entries are candidates, not members.

## The Three States
1. **LIVE** — has a working endpoint, responds to a ping, returns output. Count it.
2. **WIRED** — has a defined connection path but hasn't been tested this session. Verify before counting.
3. **TEXT-ONLY** — exists as a name and description in a registry file. No runtime. Decide: wire it or retire it.

## The Audit Steps
1. Open ACO-Ops registry and the AISI roster docs.
2. For each of the 530 entries, mark LIVE, WIRED, or TEXT-ONLY.
3. Test every LIVE and WIRED entry with a single ping — one question, one expected response.
4. Log failures with the date and the error. Do not delete failed entries; mark them FAILED and move them to a quarantine section.
5. Report the final counts: how many live, how many wired, how many text-only, how many failed.

## The Additive-Only Law
Nothing is removed from the roster. Failed or retired agents move to a quarantine lane. The count only grows or stays; it never shrinks.

## Who Does This
Any collaborator with repo access. Sice can coordinate the sweep; the human gate (TJTM / Cosmos Ambassador) confirms the final lane assignments.

## Cross-Links
- REPO-INDEX.md (live repo roster)
- repo-lanes.json (lane rules)
- VIVARIUM.md (E2 symbiote definitions)
- FOUNDATION.md (Layer Zero through Seven)
