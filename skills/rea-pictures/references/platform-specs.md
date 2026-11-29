# Platform specs and safe zones

Last verified: 2026-11. Specs change often; treat numbers as a starting point and re-check the official page before giving a hard recommendation. Tags: [P] official platform guidance, [H] practitioner heuristic.

## Contents
- Meta (Facebook / Instagram)
- TikTok
- YouTube
- Regional platforms (LINE, marketplaces, WeChat, Xiaohongshu, KakaoTalk)
- Which script checks what

## Meta (Facebook / Instagram)
- Stories / Reels / 9:16 feed video safe zone [P], from Meta's Business Help page on safe zones for 9:16 ads in Stories, Reels, Feed and Facebook in-stream Reels (Instagram 9:16 feed video uses the same): keep text, logo and CTA out of the top 14%, the bottom 35% and 6% on each side, plus a lower-right area 21% of the width from the right edge and 40% of the height from the bottom. Numbers read from Meta's official diagram. Ads Manager has a "safe zone guide" overlay toggle; use it. The script's `meta-reels-disclaimer` (full-width 40% bottom) is not on Meta's page, probably a misreading of the 40% lower-right area; treat it as a stricter, unofficial option. Some older Facebook pages say 20% at the bottom; design for 35%.
- Text share [P]: Meta removed its 20% text rule, but its Help Center still says images with less than 20% text tend to perform better. Use as a guide, not a rule.
- Common ratios [H]: 1:1 and 4:5 for feed, 9:16 for Stories / Reels, 1.91:1 for link ads.

## TikTok
- Recommended canvas [P]: 9:16, 1080x1920.
- Safe zones [P], measured from TikTok's official In-Feed Standard LTR template (Feed.png, 2880x5120, drawn in 720x1280 units, downloaded 2026-11-29): top 160, bottom 440, left 80, right 80, plus a lower-right unsafe column from x=520 to the right edge and from y=560 down. At 1080x1920 the script uses top 240, bottom 660, left 120, right 120, plus a rail 300 px wide measured from the right edge (the 120 px margin included) and 1080 px tall from the bottom. Zones change with caption length and add-ons (music bar, buttons, shop tags); a longer caption or a product anchor pushes the bottom margin higher. Version 1.5.0 used a 180 px rail, which was 120 px too narrow.
- Safe zone with an anchor [P], measured from TikTok's official In-Feed with Anchor, Standard LTR template (4 files for 1 to 4 caption lines, drawn in 540x960 units, downloaded 2026-11-29): top 126, left 60, right 60, and a lower-right rail 120 wide from the right edge (margin included) and 760 tall from the bottom. At 1080x1920 the script (`--platform tiktok-anchor`) uses top 252, left 120, right 120, rail 240 px wide and 1520 px tall. The bottom depends on the caption length:

| Caption lines | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Bottom at 1080x1920 (px) | 812 | 878 | 946 | 1014 |

  `tiktok-anchor` defaults to 4 lines, the worst case; pass `--caption-lines 1` to `4` to use the exact bottom. Use it for ads with a product or link anchor or long captions. The `--caption-lines` flag works only with `tiktok-anchor`.
- Content guidance [P]: state the content proposition in the first 3 seconds, hook within the first 6 seconds, 5-10 on-screen words per second, use captions.
- Early branding [P]: a TikTok x System1 study (May 2025, 8,000 heavy users, 6 countries) found ads with brand recognition in the first 2 seconds generated 57% more happiness and 19% less attention decay; well-branded early content gave +25% brand choice. Industry-commissioned, directional.

## YouTube
- Thumbnail [P]: 1280x720, 16:9. It is judged at small sizes (suggested-video lists, mobile search), so test readability at roughly 150 px wide.
- Shorts: 9:16 vertical. Keep text and logo clear of the bottom caption/channel area and right-hand button column. The script uses top 288, bottom 672, left 48, right 192 on 1080x1920 [P], read from the YouTube Vertical Video Ads safe zone image on Google's "About video ad specs" page (support.google.com/google-ads/answer/13547298). These are ad margins; organic Shorts may be looser.
- Attention [R]: one eye-tracking study of YouTube search results (Bitzenbauer et al., arXiv 2307.16326; 24 German pre-service physics teachers) found thumbnails got 35.39% of dwell time versus 9.58% for titles. Small, specialized sample: directional only.
- Blog claims such as "faces raise CTR 20-30%" are [H], not facts.

## Regional platforms
Sources conflict and rules differ by seller tier, category and country; confirm on the platform's current help page or seller center. Anything not marked [P] below is approximate.

### Marketplaces
- Amazon [P/H]: the main image is expected on a pure white background with the product filling most of the frame (commonly cited as about 85%), no text, badges or watermarks on the main image, and a minimum size for zoom (commonly cited as 1000 px on the longest side). Check Amazon's current image requirements for the category.
- Shopee [P/H]: main image 1:1, min 500x500, max 2 MB, up to 9 images, product should fill at least 70% of the frame.
- Lazada [P/H]: main image 1:1, product should fill at least 80%, no collage on the main image.
- Mercado Libre: main image on a white or clean background, no text or logos on the main photo (commonly stated); check the platform's current help page for exact size and fill.
- White background is recommended in most marketplaces, and stricter for premium or brand-store tiers (for example Shopee Mall, LazMall) [H].
- TikTok Shop: product images follow marketplace conventions (1:1, clean product); videos follow TikTok rules above. Verify in the seller center.
- For style conventions (price badges, double-date campaigns, regional layouts) see regional-conventions.md.

### Messaging and social platforms
- LINE Official Account rich menu [P]: JPEG or PNG, max 1 MB; large 2500x1686 px, compact 2500x843 px. Keep tap areas visually distinct and text large; the menu is viewed on phones in a chat context [H].
- WeChat (Official Accounts, Moments): check the platform's current help page for cover and image sizes.
- Xiaohongshu: vertical covers with a large title are a common convention [H]; check the platform's current help page for sizes.
- KakaoTalk: check the platform's current help page for message and banner sizes.

## Which script checks what
| Question | Script |
|---|---|
| Text content, boxes, text share of the frame | `scripts/ocr_text.py` (text_area_ratio; `--out ocr.json`) |
| Text/logo/CTA inside a platform's unsafe zone | `scripts/safe_zone_check.py --platform meta-stories-reels / meta-reels-disclaimer / tiktok-infeed / tiktok-anchor [--caption-lines N] / youtube-shorts` |
| Readable at small size, per-box WCAG contrast | `scripts/thumb_sim.py` |
| Predicted attention hotspots | `scripts/saliency.py` |
| Dominant colors, brightness, contrast | `scripts/extract_palette.py` |
| Hook frames (0-3 s), scene cuts, manifest | `scripts/video_frames.py` |

Product fill and 1:1 checks (marketplaces) have no script: measure by eye from the inventory and mark [O].
