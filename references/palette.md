# Theme palette reference

Source of truth: `themes/report_theme.py`. `PALETTE` is the allow-list the
colour injector maps every plan colour into; icons and logos are never
recoloured.

The injector is opt-in — it runs only when the user asked for a themed deck.
A faithful deliverable keeps the sampled source colours and uses no theme.

The injector (`scripts/apply_theme_injection.py`) applies four rules backed by
four ordering tables in the theme module:

| Rule | Table | Applies to |
|---|---|---|
| 3 | `KEY_PRIORITY` | text-only boxes and accent elements (block arrows, bullets, coloured labels) |
| 3 | `LIGHT_PRIORITY` | boxes that hold a picture / icon |
| 4 | `LINE_IMPORTANT` / `LINE_SECONDARY` | connector lines: the largest group takes the primary colour, the rest gray |

## Dark ladder — `KEY_PRIORITY`

Applies to text-only boxes and accent elements. Identities are ranked by their
share of the filled area, largest first; the left column is the dark colour it
takes, the right column is the matching pale tone for reference.

| # | Colour | Name | Pale counterpart |
|---|---|---|---|
| 1 | `1F3864` | primary blue | `EEF3F8` |
| 2 | `C9A227` | amber | `E8DCB0` |
| 3 | `D97706` | orange | `F3DDC9` |
| 4 | `1F4E79` | navy | `B0C8E0` |
| 5 | `8A90A5` | blue-gray | `D9E2F0` |
| 6 | `3B3B3B` | dark gray | `F5F5F5` |
| 7 | `3D889A` | teal | `90D0D0` |
| 8 | `2E5A88` | mid blue | `E7ECF2` |
| 9 | `C06A50` | warm brick | `F0A480` |
| 10 | `E39A4A` | light orange | `F3DDC9` |
| 11 | `D8B75A` | light amber | `E8DCB0` |
| 12 | `A8811B` | dark amber | `BEC0C2` |
| 13 | `B9B8A6` | muted olive | `E7ECF2` |
| 14 | `7A2318` | dark brick | `C09090` |

The ladder wraps when it runs out.

## Light ladder — `LIGHT_PRIORITY`

Applies to boxes that contain an icon or a picture. Ranked by area share,
largest box gets the palest tone; icons keep their own colours on a pale
surface. Boxes with neither text nor pictures follow the source tone: light
sources use this ladder, dark ones the dark ladder.

| # | Colour | Name |
|---|---|---|
| 1 | `EEF3F8` | pale blue |
| 2 | `F5F5F5` | light fill |
| 3 | `F1F5F9` | paler blue tint |
| 4 | `E7ECF2` | pale blue tint |
| 5 | `D9E2F0` | pale navy |
| 6 | `F3DDC9` | pale orange |
| 7 | `E8DCB0` | sand |
| 8 | `B0C8E0` | deep pale blue |
| 9 | `90D0D0` | pale teal |
| 10 | `BEC0C2` | light gray |
| 11 | `F0A480` | salmon |
| 12 | `C09090` | muted rose |

## Line colours — rule 4

Lines skip the ladders and ignore solid vs dashed. Importance follows the same
size ranking: the group with the largest share is the important one, every
other group is secondary. `"important": true` / `"secondary": true` in the plan
overrides the ranking.

| Kind | When | Colour |
|---|---|---|
| important | largest line group, or `"important": true` | `1F3864` → `C06A50` → `B3261E` → `2E5A88` → `7A2318` |
| secondary | all other line groups, or `"secondary": true` | `3B3B3B` → `8A90A5` → `BEC0C2`, in order of total length |

## Fixed roles (not ranked)

| Colour | Role |
|---|---|
| `FFFFFF` | pure white / background / text and icons on a dark panel |
| `1A1A1A` | body text, near-black text |
| `3B3B3B` | near-black shapes, gray text, dashed borders |

## Remaining palette members

Chart and heat-map tokens: `313131`, `3E3E3E`, `D1D1D6`, `24476B`, `A23B2A`,
`7A2318`, `C06A50`, `2E7D32`, `B3261E`, `101010`, `5B7FA6`, `C09040`, `B9B8A6`.

`PALETTE` holds 39 values in total. A plan colour outside it is re-mapped by
the injector, which then prints `non-palette colours left in plan: none`.
