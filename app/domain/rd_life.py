"""Nutzungsdauer kapitalisierter Forschung und Entwicklung je Branche (Modell 2.1).

Quelle: Damodaran, Arbeitsblatt R&DConv.xls (Tabelle „Industry Name – Amortization Period“), abgerufen 2026 unter
https://pages.stern.nyu.edu/~adamodar/pc/R&DConv.xls. Damodaran ordnet jeder Branche eine Abschreibungsdauer von
2, 3, 5 oder 10 Jahren zu – je nachdem, wie lange Forschung dort typischerweise Erträge bringt. Die Tabelle hat
kein Datum und gilt für alle Stichtage gleich; die Branchennamen stammen aus Value Line.

Die Zuordnung der FMP-Branchen (Feld „industry“ im Profil) zu Damodarans Branchen ist eine eigene Entscheidung
(siehe docs/methodik.md). Wo keine Damodaran-Branche passt, wird eine seiner Grobgruppen verwendet.
Unbekannte oder fehlende Branche: Standardwert RD_LIFE_YEARS aus valuation.py (5 Jahre).
"""

from app.domain.valuation import RD_LIFE_YEARS

# Damodaran, R&DConv.xls: Branche -> Abschreibungsdauer in Jahren (Zeilen 2 bis 99, unverändert übernommen)
DAMODARAN_RD_LIFE: dict[str, int] = {
    "Advertising": 2, "Aerospace/Defense": 10, "Air Transport": 10, "Aluminum": 5, "Apparel": 3,
    "Auto & Truck": 10, "Auto Parts (OEM)": 5, "Auto Parts (Replacement)": 5, "Bank": 2, "Bank (Canadian)": 2,
    "Bank (Foreign)": 2, "Bank (Midwest)": 2, "Beverage (Alcoholic)": 3, "Beverage (Soft Drink)": 3,
    "Building Materials": 5, "Cable TV": 10, "Canadian Energy": 10, "Cement & Aggregates": 10,
    "Chemical (Basic)": 10, "Chemical (Diversified)": 10, "Chemical (Specialty)": 10, "Coal/Alternate Energy": 5,
    "Computer & Peripherals": 5, "Computer Software & Svcs": 3, "Copper": 5, "Diversified Co.": 5, "Drug": 10,
    "Drugstore": 3, "Educational Services": 3, "Electric Util. (Central)": 10, "Electric Utility (East)": 10,
    "Electric Utility (West)": 10, "Electrical Equipment": 10, "Electronics": 5, "Entertainment": 3,
    "Environmental": 5, "Financial Services": 2, "Food Processing": 3, "Food Wholesalers": 3,
    "Foreign Electron/Entertn": 5, "Foreign Telecom.": 10, "Furn./Home Furnishings": 3, "Gold/Silver Mining": 5,
    "Grocery": 2, "Healthcare Info Systems": 3, "Home Appliance": 5, "Homebuilding": 5, "Hotel/Gaming": 3,
    "Household Products": 3, "Industrial Services": 3, "Insurance (Diversified)": 3, "Insurance (Life)": 3,
    "Insurance (Prop/Casualty)": 3, "Internet": 3, "Investment Co. (Domestic)": 3, "Investment Co. (Foreign)": 3,
    "Investment Co. (Income)": 3, "Machinery": 10, "Manuf. Housing/Rec Veh": 5, "Maritime": 10,
    "Medical Services": 3, "Medical Supplies": 5, "Metal Fabricating": 10, "Metals & Mining (Div.)": 5,
    "Natural Gas (Distrib.)": 10, "Natural Gas (Diversified)": 10, "Newspaper": 3, "Office Equip & Supplies": 5,
    "Oilfield Services/Equip.": 5, "Packaging & Container": 5, "Paper & Forest Products": 10,
    "Petroleum (Integrated)": 5, "Petroleum (Producing)": 5, "Precision Instrument": 5, "Publishing": 3,
    "R.E.I.T.": 3, "Railroad": 5, "Recreation": 5, "Restaurant": 2, "Retail (Special Lines)": 2,
    "Retail Building Supply": 2, "Retail Store": 2, "Securities Brokerage": 2, "Semiconductor": 5,
    "Semiconductor Cap Equip": 5, "Shoe": 3, "Steel (General)": 5, "Steel (Integrated)": 5,
    "Telecom. Equipment": 10, "Telecom. Services": 5, "Textile": 5, "Thrift": 2, "Tire & Rubber": 5, "Tobacco": 5,
    "Toiletries/Cosmetics": 3, "Trucking/Transp. Leasing": 5, "Utility (Foreign)": 10, "Water Utility": 10,
}

# Damodarans Grobgruppen (R&DConv.xls) – für FMP-Branchen ohne passende Einzelbranche
DAMODARAN_RD_GROUPS: dict[str, int] = {
    "Non-technological Service": 2, "Retail/Tech Service": 3, "Light Manufacturing": 5,
    "Heavy Manufacturing": 10, "Research with Patenting": 10, "Long Gestation Period": 10,
}

# FMP-Branche (Profil, Feld "industry") -> Damodaran-Branche bzw. Grobgruppe. Eigene Zuordnung, geprüft am 20.11.2026.
FMP_TO_DAMODARAN: dict[str, str] = {
    # Basic Materials
    "Agricultural Inputs": "Chemical (Diversified)",
    "Aluminum": "Aluminum",
    "Chemicals": "Chemical (Basic)",
    "Chemicals - Specialty": "Chemical (Specialty)",
    "Construction Materials": "Cement & Aggregates",
    "Copper": "Copper",
    "Gold": "Gold/Silver Mining",
    "Industrial Materials": "Metals & Mining (Div.)",
    "Paper, Lumber & Forest Products": "Paper & Forest Products",
    "Silver": "Gold/Silver Mining",
    "Steel": "Steel (General)",
    # Communication Services
    "Advertising Agencies": "Advertising",
    "Broadcasting": "Entertainment",
    "Electronic Gaming & Multimedia": "Computer Software & Svcs",
    "Entertainment": "Entertainment",
    "Internet Content & Information": "Internet",
    "Publishing": "Publishing",
    "Telecommunications Services": "Telecom. Services",
    # Consumer Cyclical
    "Apparel - Footwear & Accessories": "Shoe",
    "Apparel - Manufacturers": "Apparel",
    "Apparel - Retail": "Retail (Special Lines)",
    "Auto - Dealerships": "Retail (Special Lines)",
    "Auto - Manufacturers": "Auto & Truck",
    "Auto - Parts": "Auto Parts (OEM)",
    "Auto - Recreational Vehicles": "Manuf. Housing/Rec Veh",
    "Department Stores": "Retail Store",
    "Furnishings, Fixtures & Appliances": "Furn./Home Furnishings",
    "Gambling, Resorts & Casinos": "Hotel/Gaming",
    "Home Improvement": "Retail Building Supply",
    "Leisure": "Recreation",
    "Luxury Goods": "Apparel",
    "Packaging & Containers": "Packaging & Container",
    "Personal Products & Services": "Non-technological Service",      # Grobgruppe: keine passende Einzelbranche
    "Residential Construction": "Homebuilding",
    "Restaurants": "Restaurant",
    "Specialty Retail": "Retail (Special Lines)",
    "Travel Lodging": "Hotel/Gaming",
    "Travel Services": "Internet",               # F&E nur bei den Buchungsplattformen (Booking, Expedia, Airbnb)
    # Consumer Defensive
    "Agricultural Farm Products": "Food Processing",
    "Beverages - Alcoholic": "Beverage (Alcoholic)",
    "Beverages - Non-Alcoholic": "Beverage (Soft Drink)",
    "Beverages - Wineries & Distilleries": "Beverage (Alcoholic)",
    "Discount Stores": "Retail Store",
    "Education & Training Services": "Educational Services",
    "Food Confectioners": "Food Processing",
    "Food Distribution": "Food Wholesalers",
    "Grocery Stores": "Grocery",
    "Household & Personal Products": "Household Products",
    "Packaged Foods": "Food Processing",
    "Tobacco": "Tobacco",
    # Energy
    "Coal": "Coal/Alternate Energy",
    "Oil & Gas Drilling": "Oilfield Services/Equip.",
    "Oil & Gas Equipment & Services": "Oilfield Services/Equip.",
    "Oil & Gas Exploration & Production": "Petroleum (Producing)",
    "Oil & Gas Integrated": "Petroleum (Integrated)",
    "Oil & Gas Midstream": "Natural Gas (Diversified)",
    "Oil & Gas Refining & Marketing": "Petroleum (Integrated)",
    "Solar": "Coal/Alternate Energy",
    # Financial Services
    "Asset Management": "Investment Co. (Domestic)",
    "Asset Management - Bonds": "Investment Co. (Income)",
    "Asset Management - Global": "Investment Co. (Foreign)",
    "Asset Management - Income": "Investment Co. (Income)",
    "Asset Management - Leveraged": "Investment Co. (Domestic)",
    "Banks": "Bank",
    "Banks - Diversified": "Bank",
    "Banks - Regional": "Bank",
    "Financial - Capital Markets": "Securities Brokerage",
    "Financial - Conglomerates": "Financial Services",
    "Financial - Credit Services": "Financial Services",
    "Financial - Data & Stock Exchanges": "Financial Services",
    "Financial - Mortgages": "Thrift",
    "Insurance - Brokers": "Insurance (Diversified)",
    "Insurance - Diversified": "Insurance (Diversified)",
    "Insurance - Life": "Insurance (Life)",
    "Insurance - Property & Casualty": "Insurance (Prop/Casualty)",
    "Insurance - Reinsurance": "Insurance (Prop/Casualty)",
    "Insurance - Specialty": "Insurance (Prop/Casualty)",
    "Investment - Banking & Investment Services": "Securities Brokerage",
    "Shell Companies": "Financial Services",
    # Healthcare
    "Biotechnology": "Drug",
    "Drug Manufacturers - General": "Drug",
    "Drug Manufacturers - Specialty & Generic": "Drug",
    "Medical - Care Facilities": "Medical Services",
    "Medical - Devices": "Medical Supplies",
    "Medical - Diagnostics & Research": "Precision Instrument",   # überwiegend Hersteller von Laborgeräten
    "Medical - Distribution": "Retail/Tech Service",               # Grobgruppe: Großhandel
    "Medical - Equipment & Services": "Medical Supplies",
    "Medical - Healthcare Information Services": "Healthcare Info Systems",
    "Medical - Healthcare Plans": "Medical Services",
    "Medical - Instruments & Supplies": "Medical Supplies",
    "Medical - Pharmaceuticals": "Drug",
    # Industrials
    "Aerospace & Defense": "Aerospace/Defense",
    "Agricultural - Machinery": "Machinery",
    "Airlines, Airports & Air Services": "Air Transport",
    "Business Equipment & Supplies": "Office Equip & Supplies",
    "Conglomerates": "Diversified Co.",
    "Construction": "Building Materials",
    "Consulting Services": "Industrial Services",
    "Electrical Equipment & Parts": "Electrical Equipment",
    "Engineering & Construction": "Industrial Services",
    "Industrial - Distribution": "Industrial Services",
    "Industrial - Machinery": "Machinery",
    "Industrial - Pollution & Treatment Controls": "Environmental",
    "Integrated Freight & Logistics": "Trucking/Transp. Leasing",
    "Manufacturing - Metal Fabrication": "Metal Fabricating",
    "Manufacturing - Tools & Accessories": "Machinery",
    "Marine Shipping": "Maritime",
    "Railroads": "Railroad",
    "Rental & Leasing Services": "Trucking/Transp. Leasing",
    "Security & Protection Services": "Industrial Services",
    "Specialty Business Services": "Industrial Services",
    "Staffing & Employment Services": "Industrial Services",
    "Trucking": "Trucking/Transp. Leasing",
    "Waste Management": "Environmental",
    # Real Estate
    "REIT - Diversified": "R.E.I.T.",
    "REIT - Healthcare Facilities": "R.E.I.T.",
    "REIT - Hotel & Motel": "R.E.I.T.",
    "REIT - Industrial": "R.E.I.T.",
    "REIT - Mortgage": "R.E.I.T.",
    "REIT - Office": "R.E.I.T.",
    "REIT - Residential": "R.E.I.T.",
    "REIT - Retail": "R.E.I.T.",
    "REIT - Specialty": "R.E.I.T.",
    "Real Estate - Services": "R.E.I.T.",
    # Technology
    "Communication Equipment": "Telecom. Equipment",
    "Computer Hardware": "Computer & Peripherals",
    "Consumer Electronics": "Electronics",
    "Hardware, Equipment & Parts": "Electronics",
    "Information Technology Services": "Computer Software & Svcs",
    "Media & Entertainment": "Entertainment",
    "Semiconductors": "Semiconductor",
    "Software - Application": "Computer Software & Svcs",
    "Software - Infrastructure": "Computer Software & Svcs",
    "Software - Services": "Computer Software & Svcs",
    # Utilities
    "Diversified Utilities": "Electric Utility (East)",
    "General Utilities": "Electric Utility (East)",
    "Independent Power Producers": "Electric Utility (East)",
    "Regulated Electric": "Electric Utility (East)",
    "Regulated Gas": "Natural Gas (Distrib.)",
    "Regulated Water": "Water Utility",
    "Renewable Utilities": "Electric Utility (East)",
}

RD_LIFE_MAX = max(DAMODARAN_RD_LIFE.values())     # 10 Jahre: so viele Jahre F&E-Aufwand werden höchstens gebraucht


def rd_life(industry: str | None) -> tuple[int, str]:
    """Nutzungsdauer der F&E für eine FMP-Branche. Rückgabe: (Jahre, Quellenangabe für den Rechenweg)."""
    damodaran = FMP_TO_DAMODARAN.get(industry or "")
    if damodaran in DAMODARAN_RD_LIFE:
        return DAMODARAN_RD_LIFE[damodaran], f"Damodaran-Branche „{damodaran}“ (FMP: {industry})"
    if damodaran in DAMODARAN_RD_GROUPS:
        return DAMODARAN_RD_GROUPS[damodaran], f"Damodaran-Grobgruppe „{damodaran}“ (FMP: {industry})"
    reason = f"Branche „{industry}“ nicht zugeordnet" if industry else "keine Branche im Profil"
    return RD_LIFE_YEARS, f"Standardwert – {reason}"