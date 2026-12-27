"""Fixed fictional names and care vocabulary shared by all practice rooms.

Keep this list small. Never populate it from private student/resident records.
"""

NAMES = (
    "Margaret",
    "Sarah",
    "Maya",
    "Ravi",
    "Zoey",
    "Aisha",
    "Daniel",
    "Grace",
    "Tom",
    "Emily",
    "James",
    "Priya",
    "Oliver",
    "Noor",
)
CARE_TERMS = (
    "shower",
    "washcloth",
    "flannel",
    "basin",
    "towel",
    "robe",
    "privacy",
    "consent",
    "dignity",
    "independence",
    "resident",
    "trainer",
    "warm water",
    "wash at the sink",
)
KEYTERMS = NAMES + CARE_TERMS
# A modest decoder bias reduces the chance of inserting terms nobody said.
KEYTERM_BOOST = 0.5
