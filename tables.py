"""Checked tables: facts that never change (or change very rarely), answered by Python instead of the AI's memory.

A 2B AI mixes up things like atomic numbers and capitals. These tables are complete (all 118 elements, every country,
all 8 planets), not just the questions in the accuracy test. Where a fact is complicated (Bolivia has two capitals),
the answer says so instead of picking one.
"""
import re

# ------------------------------------------------------------------ the elements (atomic number, symbol, name)
ELEMENTS = """1 H Hydrogen|2 He Helium|3 Li Lithium|4 Be Beryllium|5 B Boron|6 C Carbon|7 N Nitrogen|8 O Oxygen|9 F Fluorine|10 Ne Neon|
11 Na Sodium|12 Mg Magnesium|13 Al Aluminium|14 Si Silicon|15 P Phosphorus|16 S Sulfur|17 Cl Chlorine|18 Ar Argon|19 K Potassium|
20 Ca Calcium|21 Sc Scandium|22 Ti Titanium|23 V Vanadium|24 Cr Chromium|25 Mn Manganese|26 Fe Iron|27 Co Cobalt|28 Ni Nickel|
29 Cu Copper|30 Zn Zinc|31 Ga Gallium|32 Ge Germanium|33 As Arsenic|34 Se Selenium|35 Br Bromine|36 Kr Krypton|37 Rb Rubidium|
38 Sr Strontium|39 Y Yttrium|40 Zr Zirconium|41 Nb Niobium|42 Mo Molybdenum|43 Tc Technetium|44 Ru Ruthenium|45 Rh Rhodium|
46 Pd Palladium|47 Ag Silver|48 Cd Cadmium|49 In Indium|50 Sn Tin|51 Sb Antimony|52 Te Tellurium|53 I Iodine|54 Xe Xenon|
55 Cs Caesium|56 Ba Barium|57 La Lanthanum|58 Ce Cerium|59 Pr Praseodymium|60 Nd Neodymium|61 Pm Promethium|62 Sm Samarium|
63 Eu Europium|64 Gd Gadolinium|65 Tb Terbium|66 Dy Dysprosium|67 Ho Holmium|68 Er Erbium|69 Tm Thulium|70 Yb Ytterbium|
71 Lu Lutetium|72 Hf Hafnium|73 Ta Tantalum|74 W Tungsten|75 Re Rhenium|76 Os Osmium|77 Ir Iridium|78 Pt Platinum|79 Au Gold|
80 Hg Mercury|81 Tl Thallium|82 Pb Lead|83 Bi Bismuth|84 Po Polonium|85 At Astatine|86 Rn Radon|87 Fr Francium|88 Ra Radium|
89 Ac Actinium|90 Th Thorium|91 Pa Protactinium|92 U Uranium|93 Np Neptunium|94 Pu Plutonium|95 Am Americium|96 Cm Curium|
97 Bk Berkelium|98 Cf Californium|99 Es Einsteinium|100 Fm Fermium|101 Md Mendelevium|102 No Nobelium|103 Lr Lawrencium|
104 Rf Rutherfordium|105 Db Dubnium|106 Sg Seaborgium|107 Bh Bohrium|108 Hs Hassium|109 Mt Meitnerium|110 Ds Darmstadtium|
111 Rg Roentgenium|112 Cn Copernicium|113 Nh Nihonium|114 Fl Flerovium|115 Mc Moscovium|116 Lv Livermorium|117 Ts Tennessine|118 Og Oganesson"""
ELEMENTS = [tuple(x.split()) for x in ELEMENTS.replace("\n", "").split("|")]
BY_NAME = {name.lower(): (int(n), sym, name) for n, sym, name in ELEMENTS}
BY_NAME.update({"aluminum": BY_NAME["aluminium"], "cesium": BY_NAME["caesium"], "sulphur": BY_NAME["sulfur"]})
BY_SYMBOL = {sym: (int(n), sym, name) for n, sym, name in ELEMENTS}
BY_NUMBER = {int(n): (int(n), sym, name) for n, sym, name in ELEMENTS}
assert len(BY_NUMBER) == 118 and sorted(BY_NUMBER) == list(range(1, 119))

# ------------------------------------------------------------------ capitals (country: capital, or a note when it's complicated)
CAPITALS = """Afghanistan:Kabul|Albania:Tirana|Algeria:Algiers|Andorra:Andorra la Vella|Angola:Luanda|Antigua and Barbuda:Saint John's|
Argentina:Buenos Aires|Armenia:Yerevan|Australia:Canberra|Austria:Vienna|Azerbaijan:Baku|Bahamas:Nassau|Bahrain:Manama|Bangladesh:Dhaka|
Barbados:Bridgetown|Belarus:Minsk|Belgium:Brussels|Belize:Belmopan|Bhutan:Thimphu|Bosnia and Herzegovina:Sarajevo|Botswana:Gaborone|
Brazil:Brasília|Brunei:Bandar Seri Begawan|Bulgaria:Sofia|Burkina Faso:Ouagadougou|Cambodia:Phnom Penh|Cameroon:Yaoundé|Canada:Ottawa|
Cape Verde:Praia|Central African Republic:Bangui|Chad:N'Djamena|Chile:Santiago|China:Beijing|Colombia:Bogotá|Comoros:Moroni|
Democratic Republic of the Congo:Kinshasa|Republic of the Congo:Brazzaville|Costa Rica:San José|Croatia:Zagreb|Cuba:Havana|Cyprus:Nicosia|
Czech Republic:Prague|Denmark:Copenhagen|Djibouti:Djibouti|Dominica:Roseau|Dominican Republic:Santo Domingo|East Timor:Dili|Ecuador:Quito|
Egypt:Cairo|El Salvador:San Salvador|Equatorial Guinea:Malabo|Eritrea:Asmara|Estonia:Tallinn|Ethiopia:Addis Ababa|Fiji:Suva|Finland:Helsinki|
France:Paris|Gabon:Libreville|Gambia:Banjul|Georgia:Tbilisi|Germany:Berlin|Ghana:Accra|Greece:Athens|Grenada:Saint George's|
Guatemala:Guatemala City|Guinea:Conakry|Guinea-Bissau:Bissau|Guyana:Georgetown|Haiti:Port-au-Prince|Honduras:Tegucigalpa|Hungary:Budapest|
Iceland:Reykjavík|India:New Delhi|Iran:Tehran|Iraq:Baghdad|Ireland:Dublin|Italy:Rome|Jamaica:Kingston|Japan:Tokyo|Jordan:Amman|
Kazakhstan:Astana|Kenya:Nairobi|Kiribati:South Tarawa|Kuwait:Kuwait City|Kyrgyzstan:Bishkek|Laos:Vientiane|Latvia:Riga|Lebanon:Beirut|
Lesotho:Maseru|Liberia:Monrovia|Libya:Tripoli|Liechtenstein:Vaduz|Lithuania:Vilnius|Luxembourg:Luxembourg City|Madagascar:Antananarivo|
Malawi:Lilongwe|Maldives:Malé|Mali:Bamako|Malta:Valletta|Marshall Islands:Majuro|Mauritania:Nouakchott|Mauritius:Port Louis|
Mexico:Mexico City|Micronesia:Palikir|Moldova:Chișinău|Monaco:Monaco|Mongolia:Ulaanbaatar|Montenegro:Podgorica|Morocco:Rabat|
Mozambique:Maputo|Myanmar:Naypyidaw|Namibia:Windhoek|Nepal:Kathmandu|New Zealand:Wellington|Nicaragua:Managua|Niger:Niamey|Nigeria:Abuja|
North Korea:Pyongyang|North Macedonia:Skopje|Norway:Oslo|Oman:Muscat|Pakistan:Islamabad|Palau:Ngerulmud|Panama:Panama City|
Papua New Guinea:Port Moresby|Paraguay:Asunción|Peru:Lima|Philippines:Manila|Poland:Warsaw|Portugal:Lisbon|Qatar:Doha|Romania:Bucharest|
Russia:Moscow|Rwanda:Kigali|Saint Kitts and Nevis:Basseterre|Saint Lucia:Castries|Saint Vincent and the Grenadines:Kingstown|Samoa:Apia|
San Marino:San Marino|São Tomé and Príncipe:São Tomé|Saudi Arabia:Riyadh|Senegal:Dakar|Serbia:Belgrade|Seychelles:Victoria|
Sierra Leone:Freetown|Singapore:Singapore|Slovakia:Bratislava|Slovenia:Ljubljana|Solomon Islands:Honiara|Somalia:Mogadishu|
South Korea:Seoul|South Sudan:Juba|Spain:Madrid|Sudan:Khartoum|Suriname:Paramaribo|Sweden:Stockholm|Syria:Damascus|
Tajikistan:Dushanbe|Tanzania:Dodoma|Thailand:Bangkok|Togo:Lomé|Tonga:Nuku'alofa|Trinidad and Tobago:Port of Spain|Tunisia:Tunis|
Turkey:Ankara|Turkmenistan:Ashgabat|Tuvalu:Funafuti|Uganda:Kampala|Ukraine:Kyiv|United Arab Emirates:Abu Dhabi|United Kingdom:London|
United States:Washington, D.C.|Uruguay:Montevideo|Uzbekistan:Tashkent|Vanuatu:Port Vila|Vatican City:Vatican City|Venezuela:Caracas|
Vietnam:Hanoi|Zambia:Lusaka|Zimbabwe:Harare|Burundi:Gitega|Kosovo:Pristina"""
CAPITALS = dict(x.split(":", 1) for x in CAPITALS.replace("\n", "").split("|"))
# countries where "the capital" isn't one simple answer: say so, instead of picking one
COMPLICATED = {
    "Bolivia": "Bolivia has two capitals: Sucre is the constitutional capital, and La Paz is the seat of government",
    "South Africa": "South Africa has three capitals: Pretoria (government), Cape Town (parliament) and Bloemfontein (courts)",
    "Netherlands": "The capital of the Netherlands is Amsterdam, but the government sits in The Hague",
    "Switzerland": "Switzerland has no official capital, but Bern is its federal city, where the government sits",
    "Sri Lanka": "The official capital of Sri Lanka is Sri Jayawardenepura Kotte, and Colombo is its biggest city and business center",
    "Ivory Coast": "The official capital of Ivory Coast is Yamoussoukro, but Abidjan is its biggest city and business center",
    "Benin": "The official capital of Benin is Porto-Novo, but the government mostly sits in Cotonou",
    "Eswatini": "Eswatini has two capitals: Mbabane (government) and Lobamba (the king and parliament)",
    "Malaysia": "The capital of Malaysia is Kuala Lumpur, but most of the government sits in Putrajaya",
    "Indonesia": "The capital of Indonesia is Jakarta, and it is building a new capital called Nusantara",
    "Nauru": "Nauru has no official capital; the government is in the Yaren District",
    "Yemen": "The constitutional capital of Yemen is Sana'a, but because of the civil war, the government has worked from Aden",
    "Israel": "Israel names Jerusalem as its capital, but this is disputed, and many countries keep their embassies in Tel Aviv",
}
ALIASES = {"usa": "United States", "us": "United States", "u.s.": "United States", "united states of america": "United States",
           "america": "United States", "uk": "United Kingdom", "britain": "United Kingdom", "great britain": "United Kingdom",
           "england": "United Kingdom", "uae": "United Arab Emirates", "czechia": "Czech Republic", "holland": "Netherlands",
           "burma": "Myanmar", "timor-leste": "East Timor", "côte d'ivoire": "Ivory Coast", "cote d'ivoire": "Ivory Coast",
           "swaziland": "Eswatini", "drc": "Democratic Republic of the Congo", "dr congo": "Democratic Republic of the Congo",
           "congo": "Republic of the Congo", "korea": "South Korea", "the gambia": "Gambia", "the bahamas": "Bahamas",
           "cabo verde": "Cape Verde", "macedonia": "North Macedonia", "vatican": "Vatican City", "the vatican": "Vatican City",
           "sao tome and principe": "São Tomé and Príncipe", "türkiye": "Turkey", "turkiye": "Turkey"}
COUNTRIES = {c.lower(): c for c in list(CAPITALS) + list(COMPLICATED)}
COUNTRIES.update(ALIASES)
# England isn't a country of the UN list, but its capital is London too (as is the UK's)
SUBNATIONAL = {"england": "London", "scotland": "Edinburgh", "wales": "Cardiff", "northern ireland": "Belfast"}

# ------------------------------------------------------------------ the planets (in order from the Sun)
PLANETS = ["Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune"]
ORDINALS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "fifth": 5, "5th": 5,
            "sixth": 6, "6th": 6, "seventh": 7, "7th": 7, "eighth": 8, "8th": 8}
PLANET_FACTS = [
    (r"\b(?:largest|biggest)\s+planet\b", "Jupiter is the largest planet in the Solar System", "Jupiter"),
    (r"\bsmallest\s+planet\b", "Mercury is the smallest planet in the Solar System", "Mercury"),
    (r"\b(?:closest|nearest)\s+planet\s+to\s+the\s+sun\b|\bplanet\s+(?:is\s+)?(?:closest|nearest)\s+to\s+the\s+sun\b", "Mercury is the planet closest to the Sun", "Mercury"),
    (r"\b(?:farthest|furthest)\s+planet\b|\bplanet\s+(?:is\s+)?(?:farthest|furthest)\b", "Neptune is the planet farthest from the Sun", "Neptune"),
    (r"\bhottest\s+planet\b", "Venus is the hottest planet, because its thick carbon dioxide atmosphere traps heat (even though Mercury is closer to the Sun)", "Venus"),
    (r"\bred\s+planet\b", "Mars is known as the Red Planet", "Mars"),
    (r"\bgreat\s+red\s+spot\b", "Jupiter has the Great Red Spot, a giant storm", "Jupiter"),
    (r"\bhow\s+many\s+planets\b", "There are 8 planets in the Solar System (Pluto was reclassified as a dwarf planet in 2006)", None),
    (r"\bplanet\b.*\b(?:rings|ringed)\b.*\b(?:famous|best known|most)\b|\bmost\s+famous\s+rings\b", "Saturn is famous for its rings (Jupiter, Uranus and Neptune have faint rings too)", "Saturn"),
    (r"\bplanet\b.*\b(?:on\s+its\s+side|tilted\s+on\s+its\s+side)\b", "Uranus spins on its side, tilted about 98 degrees", "Uranus"),
]

# ------------------------------------------------------------------ science constants
CONSTANTS = [
    (r"\bspeed\s+of\s+light\b", "The speed of light in a vacuum is exactly 299,792,458 meters per second (about 300,000 km per second)", ["299,792,458"]),
    (r"\babsolute\s+zero\b", "Absolute zero is 0 kelvin, which is −273.15 °C (−459.67 °F)", ["273.15"]),
    (r"\bboiling\s+point\s+of\s+water\b|\bwater\s+boil", "Water boils at 100 °C (212 °F) at sea level", ["100"]),
    (r"\bfreezing\s+point\s+of\s+water\b|\bwater\s+freeze", "Water freezes at 0 °C (32 °F) at sea level", ["0"]),
    (r"\bacceleration\s+(?:due\s+)?(?:to\s+)?gravity\b|\bgravity\s+on\s+earth\b|\bvalue\s+of\s+g\b", "The standard acceleration due to gravity on Earth is 9.80665 m/s² (about 9.8 m/s²)", ["9.8"]),
    (r"\bavogadro", "Avogadro's number is exactly 6.02214076 × 10²³ per mole", ["6.022"]),
    (r"\bplanck'?s?\s+constant\b", "Planck's constant is exactly 6.62607015 × 10⁻³⁴ joule-seconds", ["6.626"]),
    (r"\bspeed\s+of\s+sound\b", "The speed of sound in dry air at 20 °C is about 343 meters per second", ["343"]),
    (r"\bgravitational\s+constant\b", "The gravitational constant G is about 6.674 × 10⁻¹¹ N·m²/kg²", ["6.674"]),
]

# ------------------------------------------------------------------ abbreviations (mostly tech, for robotics and coding)
# (only ones with one clear meaning: "AC" could be alternating current or air conditioning, so it isn't here)
ABBREVIATIONS = {
    "CPU": "central processing unit", "GPU": "graphics processing unit", "RAM": "random-access memory", "ROM": "read-only memory",
    "USB": "Universal Serial Bus", "LED": "light-emitting diode", "LCD": "liquid-crystal display", "GPIO": "general-purpose input/output",
    "HTML": "HyperText Markup Language", "CSS": "Cascading Style Sheets", "HTTP": "Hypertext Transfer Protocol",
    "HTTPS": "Hypertext Transfer Protocol Secure", "URL": "Uniform Resource Locator", "PDF": "Portable Document Format",
    "AI": "artificial intelligence", "DNA": "deoxyribonucleic acid", "RNA": "ribonucleic acid", "NASA": "National Aeronautics and Space Administration",
    "PWM": "pulse-width modulation", "I2C": "Inter-Integrated Circuit", "SPI": "Serial Peripheral Interface",
    "UART": "universal asynchronous receiver-transmitter", "IDE": "integrated development environment", "SSD": "solid-state drive",
    "HDD": "hard disk drive", "OS": "operating system", "GPS": "Global Positioning System", "API": "application programming interface",
    "JSON": "JavaScript Object Notation", "SQL": "Structured Query Language", "IOT": "Internet of Things", "LAN": "local area network",
    "WAN": "wide area network", "VPN": "virtual private network", "PCB": "printed circuit board", "SOC": "system on a chip",
    "RFID": "radio-frequency identification", "NFC": "near-field communication", "LIDAR": "light detection and ranging",
    "FPS": "frames per second", "DPI": "dots per inch", "DNS": "Domain Name System", "ISS": "International Space Station",
    "ESA": "European Space Agency", "ADC": "analog-to-digital converter", "DAC": "digital-to-analog converter", 
    "LLM": "large language model", "GPT": "generative pre-trained transformer",
    "CAD": "computer-aided design", "STEM": "science, technology, engineering and mathematics",
}


def _country(text):
    t = text.strip().strip("?.!").strip().lower()
    t = re.sub(r"^the\s+(?=(?:united|czech|dominican|central|democratic|republic|marshall|solomon|philippines|netherlands|bahamas|gambia|maldives))", "", t)
    if t in SUBNATIONAL:
        return t
    return COUNTRIES.get(t) or COUNTRIES.get("the " + t)


def find(q):
    """An exact answer from the tables: {"kind": "table", "text", "steps", "must"}, or None. "must" is what the AI's
    answer has to say (it's checked, like the math)."""
    s = q.strip()
    low = s.lower()
    # capitals: "What is the capital of Pakistan?", "Pakistan's capital", "capital city of Turkey"
    m = re.search(r"\bcapital(?:\s+city)?\s+of\s+([A-Za-zÀ-ÿ'.\- ]{2,40}?)\s*(?:\?|$|,|\band\b|\bis\b)", s, re.I) or \
        re.search(r"(?:\bwhat(?:'s| is)\s+|^)([A-Za-zÀ-ÿ'.\- ]{2,40}?)'s\s+capital\b", s, re.I)
    if m:
        c = _country(m.group(1))
        if c in SUBNATIONAL:
            city = SUBNATIONAL[c]
            return {"kind": "table", "text": "The capital of %s is %s" % (c.title(), city), "steps": [], "must": [city]}
        if c in COMPLICATED:
            return {"kind": "table", "text": COMPLICATED[c], "steps": [], "must": []}
        if c in CAPITALS:
            city = CAPITALS[c]
            the = "the " if re.match(r"(?:United|Czech|Dominican|Central|Democratic|Republic|Marshall|Solomon|Philippines|Bahamas|Gambia|Maldives|Vatican)", c) else ""
            return {"kind": "table", "text": "The capital of %s%s is %s" % (the, c, city), "steps": [], "must": [city.split(",")[0]]}
    # elements: atomic number of X, symbol for X, which element is number N / has symbol Au
    m = re.search(r"\batomic\s+number\s+(?:of|for)\s+([a-z]+)\b", low)
    if m and m.group(1) in BY_NAME:
        n, sym, name = BY_NAME[m.group(1)]
        return {"kind": "table", "text": "The atomic number of %s is %d" % (name.lower(), n), "steps": [], "must": [str(n)]}
    m = re.search(r"\b(?:chemical\s+)?symbol\s+(?:of|for)\s+([a-z]+)\b", low) or re.search(r"\b([a-z]+)'s\s+(?:chemical\s+)?symbol\b", low)
    if m and m.group(1) in BY_NAME:
        n, sym, name = BY_NAME[m.group(1)]
        return {"kind": "table", "text": "The chemical symbol for %s is %s" % (name.lower(), sym), "steps": [], "must": [sym]}
    m = re.search(r"\belement\b.*\batomic\s+number\s+(?:is\s+|of\s+)?(\d{1,3})\b|\belement\s+(?:number\s+)?(\d{1,3})\b", low)
    if m:
        k = int(m.group(1) or m.group(2))
        if k in BY_NUMBER:
            n, sym, name = BY_NUMBER[k]
            return {"kind": "table", "text": "Element number %d is %s (%s)" % (n, name.lower(), sym), "steps": [], "must": [name]}
    m = re.search(r"\b(?:element|symbol)\b[^?]*?\b(?:symbol\s+(?:is\s+)?)?['\"]?\b([A-Z][a-z]?)\b['\"]?\s*\??$", s) if re.search(r"\b(?:has|with|is)\s+(?:the\s+)?symbol\b|\bsymbol\s+[A-Z][a-z]?\b", s) else None
    if m and m.group(1) in BY_SYMBOL and m.group(1) not in ("I", "A"):
        n, sym, name = BY_SYMBOL[m.group(1)]
        return {"kind": "table", "text": "%s is the symbol for %s (element number %d)" % (sym, name.lower(), n), "steps": [], "must": [name]}
    # planets
    m = re.search(r"\bplanet\b.*?\b(first|second|third|fourth|fifth|sixth|seventh|eighth|1st|2nd|3rd|4th|5th|6th|7th|8th)\b.*\bsun\b|"
                  r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|1st|2nd|3rd|4th|5th|6th|7th|8th)\s+planet\b", low)
    if m:
        k = ORDINALS[m.group(1) or m.group(2)]
        return {"kind": "table", "text": "%s is the %s planet from the Sun" % (PLANETS[k - 1], ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth"][k - 1]),
                "steps": ["In order from the Sun: " + ", ".join(PLANETS)], "must": [PLANETS[k - 1]]}
    m = re.search(r"\bwhat\s+(?:number\s+)?planet\s+(?:from\s+the\s+sun\s+)?is\s+([a-z]+)\b|\bis\s+([a-z]+)\s+(?:the\s+)?(?:how\s+many|which)", low)
    name = (m.group(1) or m.group(2)).title() if m else None
    if name in PLANETS:
        k = PLANETS.index(name) + 1
        return {"kind": "table", "text": "%s is planet number %d from the Sun" % (name, k), "steps": ["In order from the Sun: " + ", ".join(PLANETS)], "must": [str(k)]}
    if re.search(r"\bplanet|\bsolar system|\bred spot", low):
        for pat, text, must in PLANET_FACTS:
            if re.search(pat, low):
                return {"kind": "table", "text": text, "steps": [], "must": [must] if must else ["8"]}
    # constants
    if re.search(r"\bwhat\b|\bhow\s+(?:fast|cold|hot)\b|\bat\s+what\b|\bvalue\b", low):
        for pat, text, must in CONSTANTS:
            # (not on another planet: "gravity on Mars" is a different number)
            if re.search(pat, low) and not re.search(r"\bon\s+(?:mars|the moon|jupiter|venus|saturn|mercury|neptune|uranus|pluto)\b", low):
                return {"kind": "table", "text": text, "steps": [], "must": must}
    # abbreviations: "What does GPIO stand for?"
    m = re.search(r"\bwhat\s+does\s+(?:the\s+)?(?:abbreviation\s+|acronym\s+)?['\"]?([A-Za-z0-9]{2,6})['\"]?\s+(?:stand\s+for|mean)\b", s, re.I)
    if m and m.group(1).upper() in ABBREVIATIONS:
        ab = m.group(1).upper()
        full = ABBREVIATIONS[ab]
        shown = {"IOT": "IoT", "SOC": "SoC", "LIDAR": "LiDAR"}.get(ab, ab)
        first = re.split(r"[ -]", full)[0]
        return {"kind": "table", "text": "%s stands for %s" % (shown, full), "steps": [], "must": [w for w in re.split(r"[\s,]+", full) if len(w) > 3][:3] or [first]}
    return None
