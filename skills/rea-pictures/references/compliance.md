# Compliance and ethics check

Run this before writing "Make it better". It flags risk; it is never legal advice. When unsure, say "check with the platform policy or a qualified adviser".

## Contents
- Never list
- Thailand flags
- Platform ad policies
- Accessibility

## Never list
- Never identify a real person by face or name them from the image; describe by role.
- Never copy a competitor's logo, character, packaging or trade dress. Improvements must be original.
- Never propose dark patterns: fake countdowns, fake scarcity, fake reviews or ratings, disguised ads, bait hooks whose payoff the content does not deliver.

## Thailand flags [H]
- Food and dietary supplements: ads about qualities or benefits need Thai FDA pre-approval (Food Act B.E. 2522, section 41), and the approval number (Kor.Or.) must appear in the ad. Flag if absent.
- Section 40 bans false or exaggerated claims. Typical flagged phrases: "instant weight loss", "fat burning", "slim in 7 days".
- Cosmetics: no pre-approval, but therapeutic or drug-like claims (cures, treats, heals) are a risk.
- Before/after images and weight-loss claims are also restricted by Meta and TikTok ad policies.
- Output form: "Risk flag: [phrase] - [why] - suggested safer wording". No guarantee of legality.

## Platform ad policies [P]
Meta and TikTok restrict personal-attribute claims, misleading before/after, health and weight-loss claims, and deceptive urgency. Say which policy area may apply and tell the user to check the current policy text; do not quote policy from memory.

## Accessibility
- Contrast: 4.5:1 for normal text, 3:1 for large text (WCAG 2.x) [P]. Use per-box values from `scripts/thumb_sim.py` when available.
- Always give alt text for the improved version (one or two plain sentences describing it).
- Do not rely on color alone to carry meaning.
