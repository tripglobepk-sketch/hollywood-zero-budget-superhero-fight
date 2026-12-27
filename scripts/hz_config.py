"""Character definitions for the two original metas of this fan film.

EMBER  - solar-powered brawler. Crimson / gunmetal suit, gold trim, orange glow.
VOLT   - storm-powered striker. Black / blue-steel suit, cyan glow.
Both are built from CC0 MakeHuman (MPFB2) assets. MakeHuman clothing UVs are
good enough for the procedural suit shader (object-space hardware weave).
"""

EMBER = dict(
    macro={"gender": 0.0, "age": 0.30, "muscle": 0.74, "weight": 0.40, "proportions": 0.78, "height": 0.62,
           "cupsize": 0.42, "firmness": 0.75, "race": {"asian": 0.15, "caucasian": 0.62, "african": 0.23}},
    hair="hair/long01/long01.mhclo", hair_color=(0.075, 0.026, 0.014),
    brows="eyebrows/eyebrow006/eyebrow006.mhclo",
    skin="young_caucasian_female",
    suit="clothes/culturalibre_heroine_suit_1/culturalibre_heroine_suit_1.mhclo",
    suit_base=(0.045, 0.011, 0.010), suit_accent=(0.24, 0.018, 0.012), glow=(1.0, 0.30, 0.06),
    armor=(0.075, 0.065, 0.058), trim=(0.72, 0.45, 0.12), boot=(0.028, 0.022, 0.020),
    suit_metallic=0.42, suit_rough=0.33, skin_rough=0.40,
)

VOLT = dict(
    macro={"gender": 0.0, "age": 0.32, "muscle": 0.82, "weight": 0.44, "proportions": 0.80, "height": 0.60,
           "cupsize": 0.40, "firmness": 0.78, "race": {"asian": 0.10, "caucasian": 0.15, "african": 0.75}},
    hair="hair/braid01/braid01.mhclo", hair_color=(0.014, 0.012, 0.012),
    brows="eyebrows/eyebrow003/eyebrow003.mhclo",
    skin="young_african_female",
    suit="clothes/culturalibre_heroine_suit_1/culturalibre_heroine_suit_1.mhclo",
    suit_base=(0.004, 0.005, 0.009), suit_accent=(0.007, 0.026, 0.058), glow=(0.05, 0.75, 1.0),
    armor=(0.038, 0.043, 0.052), trim=(0.42, 0.50, 0.58), boot=(0.014, 0.014, 0.018),
    suit_metallic=0.45, suit_rough=0.37, skin_rough=0.36,
)
