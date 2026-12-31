import re
RULES = {
 "Travel": r"airline|flight|hotel|lodging|uber|lyft|taxi|train|travel",
 "Software": r"software|saas|cloud|hosting|subscription|license|github|aws|google cloud",
 "Office supplies": r"office|stationery|paper|printer|supplies",
 "Meals": r"restaurant|catering|meal|coffee|food",
 "Utilities": r"electric|water|internet|utility|phone|telecom",
 "Professional services": r"consult|legal|accounting|agency|professional service",
}
def categorize_expense(vendor_name: str = "", description: str = "") -> str:
    text = f"{vendor_name} {description}".lower()
    for category, pattern in RULES.items():
        if re.search(pattern, text): return category
    return "Other"
