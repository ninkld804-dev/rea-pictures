# Compliance and ethics check (jurisdiction-neutral)

Run this before writing "Make it better". It produces a risk checklist; it is never legal advice. Laws and platform policies differ by country and change often, so this file does not hardcode any country's statutes. When unsure, say "check the current rules of the regulator and the platform, or ask a qualified adviser".

## Contents
- Universal checks
- Procedure
- Where to look (pointers, verify current rules)
- Output form
- Accessibility

## Universal checks
These hold in most markets [H]. Whether a given point is a legal duty or only a platform rule depends on the market.
- Truthful and substantiated: every objective claim (performance, price, results, "best", "#1", "clinically proven") needs evidence the advertiser can produce.
- High-risk claim areas: health, medical, weight-loss, cosmetics that sound like drugs, supplements, financial returns, loans, crypto, gambling. Treat "cure", "instant", "guaranteed", "lose X kg in Y days" and "risk-free" as flags.
- Disclosure: paid partnerships, sponsored posts, affiliate links, influencer endorsements and ads must be identifiable as such. Disguised ads are a flag.
- No deception: fake scarcity, fake countdowns, fake or incentivised-but-undisclosed reviews and ratings, fake "sold" counts, bait hooks whose payoff the content does not deliver.
- Before/after and testimonials: results must be real, typical or clearly labelled as not typical, and consistent with the claim. Many platforms restrict before/after in health and body-image ads.
- Children: ads aimed at children face stricter rules in many markets (no pressure to buy, no unsafe behavior, clear ad labelling).
- Intellectual property: never copy a competitor's or third party's logo, character, packaging, trade dress, music, photos or fonts without a license. Improvements must be original.
- Privacy: identifiable people in an ad usually need consent or a license. Never identify a real person by face or name them from the image; describe by role.
- Accessibility: contrast, alt text, not relying on color alone (see below).

## Procedure
1. Determine the target market(s) from context (platform, currency, language, user statement). If unclear and the creative has any risk flag, ask which country or countries it will run in. If the user does not answer, say the check is generic.
2. Identify the product category and claim types in the visual (use the inventory and OCR text).
3. Check the current rules for that market: the relevant regulators and the platform's ad policy. Search the web if a search tool is available.
4. For each rule you rely on, give the source URL and the date you checked it. Do not quote rules from memory.
5. If you cannot verify a rule, mark it "unverified" and say exactly what to check (which regulator, which policy page, which claim).
6. Output a risk checklist. Never give legal advice and never promise a creative is lawful or will be approved.

## Where to look (pointers, verify current rules)
Names only. Section numbers and thresholds change; find the current text on the regulator's own site. A missing market is not a free pass.

| Market | Start with |
|---|---|
| United States | FTC (advertising, endorsements, reviews); FDA (food, drugs, supplements, cosmetics) |
| European Union | Unfair Commercial Practices Directive; national consumer authorities; national ad self-regulators |
| United Kingdom | ASA and the CAP Code; CMA for consumer law |
| Canada | Competition Bureau; Ad Standards; Health Canada for health products |
| Australia | ACCC; TGA for therapeutic goods; Ad Standards |
| Japan | Consumer Affairs Agency |
| China | SAMR (State Administration for Market Regulation) |
| India | ASCI; CCPA |
| Brazil | CONAR; Procon / consumer defense bodies |
| Thailand | Thai FDA; OCPB (Office of the Consumer Protection Board) |
| Indonesia | BPOM |
| Platforms | Meta, TikTok and Google ad policies; marketplace seller policies (Amazon, Shopee, Lazada, Mercado Libre, others) |

## Output form
Risk flag: [phrase or element]; [why it is risky]; [market and rule checked, with URL and date checked, or "unverified: check X"]; [suggested safer wording].

## Accessibility
- Contrast: 4.5:1 for normal text, 3:1 for large text (WCAG 2.x) [P]. Use per-box values from `scripts/thumb_sim.py` when available.
- Always give alt text for the improved version (one or two plain sentences describing it).
- Do not rely on color alone to carry meaning.
