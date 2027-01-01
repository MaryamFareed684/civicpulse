# Photo quality check (Member 1, Week 3)

The report form checks every photo in the browser before anything is uploaded.
Code: `web/lib/photoQuality.ts`. Nothing is sent anywhere for this check.

## What it checks

The photo is shrunk to at most 256 pixels on its longest side, turned to grey, and measured:

| Problem | Rule | Message shown |
|---|---|---|
| Too dark | average brightness below 40 (of 255) | "This photo is too dark to see the problem." |
| Too bright | average brightness above 225 | "This photo is too bright to see the problem." |
| Empty or covered | brightness variation (standard deviation) below 8 | "This photo looks empty or covered." |
| Blurry | sharpness score (variance of the Laplacian) below 80 | "This photo looks blurry." |
| Not readable | the browser cannot open the file | "This photo could not be opened." |

Only the first problem found is shown. The citizen can remove the photo and take a new one, or choose
"Use anyway" (not offered for photos that cannot be opened). Submitting is blocked until every flagged photo
has been removed or answered. "Use anyway" exists because some problems are hard to photograph, for example a
broken streetlight at night is dark.

## How the limits were chosen

The limits were measured on the 8 sample photos and on copies of them that were blurred, darkened or brightened
with Pillow. The same code was then run on those pixels and gave the expected answer every time.

| Photo | Brightness | Sharpness score | Result |
|---|---|---|---|
| 8 sample photos (lowest score) | 100 to 155 | 608 and up | OK |
| Pothole photo, mild blur (radius 2) | 135 | 169 | OK |
| Pothole photo, blur radius 4 | 134 | 15 | Blurry |
| Garbage photo, blur radius 8 | 155 | 7 | Blurry |
| Pothole photo, 20% brightness | 27 | 122 | Too dark |
| Garbage photo, 3x brightness | 252 | 406 | Too bright |
| Plain black / white / grey picture | 0 / 255 / 128 | 0 | Too dark / too bright / empty |

## Limits of this check

- It was tested on 8 photos and their degraded copies, not on real phone photos. Phone photos may need
  different limits. Change `THRESHOLDS` at the top of `photoQuality.ts` if it warns too often or too rarely.
- A photo of a plain surface (for example clean asphalt) can score low on sharpness even when it is in focus.
- The AI step also judges photo quality, and can send a report to a human reviewer (see the review flag).
