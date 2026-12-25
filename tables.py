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
    # moons: only the planets whose count never changes. Jupiter, Saturn, Uranus and Neptune keep getting new moons
    # discovered, so those are looked up fresh instead of kept in a table that would go out of date.
    (r"\bhow\s+many\s+moons?\b.*\bmercury\b|\bmercury\b.*\bhow\s+many\s+moons?\b", "Mercury has no moons", "0"),
    (r"\bhow\s+many\s+moons?\b.*\bvenus\b|\bvenus\b.*\bhow\s+many\s+moons?\b", "Venus has no moons", "0"),
    (r"\bhow\s+many\s+moons?\b.*\bearth\b|\bearth\b.*\bhow\s+many\s+moons?\b", "Earth has 1 moon, the Moon", "1"),
    (r"\bhow\s+many\s+moons?\b.*\bmars\b|\bmars\b.*\bhow\s+many\s+moons?\b", "Mars has 2 small moons, Phobos and Deimos", "2"),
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


# ------------------------------------------------------------------ record holders (Claude-like pass): well-established, rarely changing
def _rec(adj, nouns, extra=r""):
    """A pattern for "the tallest animal", "which animal is the tallest", "the biggest animal in the world"."""
    n = "(?:%s)" % "|".join(nouns)
    return r"(?:\b%s\s+(?:\w+\s+)?%s\b%s|\b%s\b[^?]{0,30}\b(?:is|are)\s+(?:the\s+)?%s\b%s)" % (adj, n, extra, n, adj, extra)


BIG = r"(?:largest|biggest)"
RECORDS = [
    (_rec("tallest", ["animal", "animals", "mammal"]), "The tallest animal is the giraffe: up to about 5.5 metres (18 feet) tall", ["giraffe"]),
    (_rec(BIG, ["land animal", "land mammal"]), "The largest land animal is the African bush elephant", ["elephant"]),
    (_rec(BIG, ["animal", "animals", "mammal", "creature"]) + r"(?![^?]*\bland\b)", "The largest animal is the blue whale: up to about 30 metres (98 feet) long, the biggest animal known to have ever lived", ["blue whale"]),
    (_rec("fastest", ["land animal", "land mammal"]) + r"|\bfastest\s+(?:running\s+)?animal\s+on\s+land\b", "The fastest land animal is the cheetah: about 100 km/h (60 mph) or more, in short bursts", ["cheetah"]),
    (_rec("fastest", ["bird", "animal", "animals", "creature"]) + r"(?![^?]*\b(?:land|run|running|sea|ocean|fish)\b)", "The fastest animal is the peregrine falcon: over 300 km/h (about 200 mph) when it dives. On land it's the cheetah", ["peregrine"]),
    (_rec(BIG, ["bird", "birds"]), "The largest bird is the ostrich", ["ostrich"]),
    (_rec("smallest", ["bird", "birds"]), "The smallest bird is the bee hummingbird, from Cuba: about 5 cm (2 inches) long", ["hummingbird"]),
    (_rec(BIG, ["fish"]), "The largest fish is the whale shark: up to about 18 metres (60 feet) long", ["whale shark"]),
    (_rec(BIG, ["reptile", "reptiles"]), "The largest reptile is the saltwater crocodile", ["crocodile"]),
    (_rec("longest", ["river"], r"[^?]*\bafrica"), "The longest river in Africa is the Nile: about 6,650 km (4,130 miles)", ["nile"]),
    (_rec("longest", ["river"], r"[^?]*\bsouth\s+america"), "The longest river in South America is the Amazon", ["amazon"]),
    (_rec("longest", ["river"], r"[^?]*\beurope"), "The longest river in Europe is the Volga, in Russia", ["volga"]),
    (_rec("longest", ["river"], r"[^?]*\basia"), "The longest river in Asia is the Yangtze, in China", ["yangtze"]),
    (_rec("longest", ["river"], r"[^?]*\b(?:north\s+america|the\s+us|united\s+states|usa)"), "The longest river in North America is the Missouri River (the Mississippi–Missouri river system together is longer)", ["missouri"]),
    (_rec("longest", ["river"], r"[^?]*\baustralia"), "The longest river in Australia is the Murray River", ["murray"]),
    (_rec("longest", ["river"]) + r"(?![^?]*\b(?:africa|america|europe|asia|australia|us|usa|united\s+states|uk|england|india|china|canada)\b)",
     "The longest river in the world is usually given as the Nile (about 6,650 km), though some measurements make the Amazon slightly longer", ["nile"]),
    (_rec(BIG, ["ocean"]), "The largest ocean is the Pacific Ocean", ["pacific"]),
    (_rec("smallest", ["ocean"]), "The smallest ocean is the Arctic Ocean", ["arctic"]),
    (_rec("(?:highest|tallest)", ["mountain", "peak"], r"[^?]*\bafrica"), "The highest mountain in Africa is Mount Kilimanjaro, in Tanzania: about 5,895 metres", ["kilimanjaro"]),
    (_rec("(?:highest|tallest)", ["mountain", "peak"], r"[^?]*\bnorth\s+america"), "The highest mountain in North America is Denali, in Alaska: about 6,190 metres", ["denali"]),
    (_rec("(?:highest|tallest)", ["mountain", "peak"], r"[^?]*\bsouth\s+america"), "The highest mountain in South America is Aconcagua, in Argentina: about 6,961 metres", ["aconcagua"]),
    (_rec("(?:highest|tallest)", ["mountain", "peak"]) + r"(?![^?]*\b(?:africa|america|europe|asia|australia|mars|solar|japan|uk|us|usa|canada)\b)",
     "The highest mountain above sea level is Mount Everest: 8,849 metres (29,032 feet)", ["everest"]),
    (r"\bdeepest\s+(?:point|place|part|spot)\b|\bdeepest\s+(?:ocean\s+)?trench\b", "The deepest point in the ocean is the Challenger Deep, in the Mariana Trench: about 10,900 metres deep", ["mariana"]),
    (_rec(BIG, ["desert"]) + r"(?![^?]*\bhot\b)", "The largest desert is the Antarctic Desert. The largest hot desert is the Sahara", ["antarctic"]),
    (_rec(BIG, ["hot desert"]), "The largest hot desert is the Sahara", ["sahara"]),
    (_rec(BIG, ["country"]) + r"(?![^?]*\bpopulation\b)", "The largest country by area is Russia", ["russia"]),
    (_rec("smallest", ["country"]), "The smallest country is Vatican City", ["vatican"]),
    (_rec(BIG, ["continent"]), "The largest continent is Asia", ["asia"]),
    (_rec("smallest", ["continent"]), "The smallest continent is Australia", ["australia"]),
    (_rec(BIG, ["moon"]), "The largest moon in the Solar System is Ganymede, one of Jupiter's moons", ["ganymede"]),
    (_rec(BIG, ["island"]), "The largest island is Greenland (Australia is counted as a continent)", ["greenland"]),
    (_rec(BIG, ["lake"]) + r"(?![^?]*\bfresh)", "The largest lake is the Caspian Sea. The largest freshwater lake by area is Lake Superior", ["caspian"]),
    (_rec("deepest", ["lake"]), "The deepest lake is Lake Baikal, in Russia: about 1,640 metres", ["baikal"]),
    (_rec("(?:highest|tallest)", ["waterfall"]), "The highest waterfall is Angel Falls, in Venezuela: about 979 metres", ["angel falls"]),
    (_rec(BIG, ["organ"], r"[^?]*\b(?:body|human)") + r"(?![^?]*\binternal)", "The largest organ of the human body is the skin. The largest organ inside the body is the liver", ["skin"]),
    (_rec("longest", ["bone"]), "The longest bone in the human body is the femur (the thigh bone)", ["femur"]),
    (_rec("smallest", ["bone"]), "The smallest bone in the human body is the stapes, in the middle ear", ["stapes"]),
    (_rec(BIG, ["rainforest", "rain forest"]), "The largest rainforest is the Amazon rainforest", ["amazon"]),
    (_rec(BIG, ["coral reef", "reef"]), "The largest coral reef system is the Great Barrier Reef, off Australia", ["great barrier"]),
]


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
    if re.search(r"\bplanet|\bsolar system|\bred spot|\bmoons?\b", low):
        for pat, text, must in PLANET_FACTS:
            if re.search(pat, low):
                return {"kind": "table", "text": text, "steps": [], "must": [must] if must else ["8"]}
    # constants
    if re.search(r"\bwhat\b|\bhow\s+(?:fast|cold|hot)\b|\bat\s+what\b|\bvalue\b", low):
        for pat, text, must in CONSTANTS:
            # (not on another planet: "gravity on Mars" is a different number)
            if re.search(pat, low) and not re.search(r"\bon\s+(?:mars|the moon|jupiter|venus|saturn|mercury|neptune|uranus|pluto)\b", low):
                return {"kind": "table", "text": text, "steps": [], "must": must}
    # record holders: tallest, longest, largest, fastest… (a small AI mixes these up: "the tallest animal is the blue whale")
    for pat, text, must in RECORDS:
        if re.search(pat, low):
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


# ------------------------------------------------------------------ common myths and trick questions (feature 78)
# Small AIs repeat popular myths ("we only use 10% of our brains") and fall for riddles. Each answer below is the
# well-established fact. (pattern, answer, words the AI's answer must contain)
MYTHS = [
    (r"\b(?:lose|losing|lost)\b[^?]*\b(?:most|half)\b[^?]*\bheat\b[^?]*\bheads?\b|\bheat\b[^?]*\bthrough\s+(?:our|your|the)\s+heads?\b",
     "That's a myth: your head loses heat about like any other uncovered part of your body (around 10% of it). It only seems like more because it's often the only part not covered", ["myth"]),
    (r"\bhow\s+many\s+legs\s+(?:does|do)\s+(?:an?\s+)?snakes?\s+have\b", "Snakes have no legs. They move by pushing against the ground with their scales and muscles", ["no legs"]),
    (r"\bhow\s+many\s+legs\s+(?:does|do)\s+(?:an?\s+)?(?:insects?|ants?|bees?|beetles?|butterfl(?:y|ies)|flies|fly)\s+have\b", "Insects have 6 legs (3 pairs)", ["6"]),
    (r"\bhow\s+many\s+legs\s+(?:does|do)\s+(?:an?\s+)?(?:spiders?|scorpions?|ticks?)\s+have\b", "Spiders (and other arachnids like scorpions and ticks) have 8 legs", ["8"]),
    (r"\bhow\s+many\s+(?:legs|arms)\s+(?:does|do)\s+(?:an?\s+)?octopus(?:es)?\s+have\b", "An octopus has 8 arms", ["8"]),
    (r"\bhow\s+many\s+legs\s+(?:does|do)\s+(?:an?\s+)?crabs?\s+have\b", "A crab has 10 legs (including its 2 claws)", ["10"]),
    (r"\bhow\s+many\s+legs\s+(?:does|do)\s+(?:an?\s+)?(?:birds?|chickens?|penguins?|ducks?|humans?|people|person)\s+have\b", "2 legs", ["2"]),
    (r"\bhow\s+many\s+legs\s+(?:does|do)\s+(?:an?\s+)?(?:dogs?|cats?|horses?|cows?|elephants?|lions?|tigers?|frogs?|lizards?|turtles?)\s+have\b", "4 legs", ["4"]),
    (r"\bmammals?\b[^?]*\b(?:can|that|which)\s+(?:really\s+|truly\s+)?fly\b|\bflying\s+mammals?\b|\bonly\s+mammal\b[^?]*\bfly",
     "The bat is the only mammal that can truly fly (flying squirrels and sugar gliders only glide). Most birds can fly, but some can't, like penguins, ostriches, emus and kiwis", ["bat"]),
    (r"\beinstein\b.*\bnobel\b.*\brelativity\b|\beinstein\b.*\brelativity\b.*\bnobel\b",
     "Einstein didn't win the Nobel Prize for relativity. He won the 1921 Nobel Prize in Physics for explaining the photoelectric effect", ["photoelectric"]),
    (r"\bgreat\s+wall\b.*\b(?:visible|see|seen)\b.*\b(?:moon|space)\b|\b(?:see|seen|visible)\b.*\bgreat\s+wall\b.*\b(?:moon|space)\b",
     "That's a myth: the Great Wall of China can't be seen from the Moon with the naked eye. It's long but very narrow, and even from low orbit it's very hard to spot", ["myth"]),
    (r"\bbulls?\b.*\b(?:angry|mad|charge|hate)\b.*\bred\b|\bred\b.*\bmakes?\s+bulls?\b",
     "Bulls aren't angered by the colour red: they're colour-blind to red. They react to the cape moving", ["colou"]),
    (r"\bpolar\s+bears?'?s?\b.*\bskin\b", "A polar bear's skin is black (under its fur, which is see-through and looks white), which helps it soak up the Sun's heat", ["black"]),
    (r"\btriangle\b.*\bcut\b.*\b(?:corner|tip|point)\b.*\bsides?\b|\bcut\b.*\b(?:corner|tip)\b.*\btriangle\b.*\bsides?\b|\bsides?\b.*\btriangle\b.*\bcut\b.*\b(?:corner|tip|point)\b",
     "4 sides. Cutting one corner off a triangle with a straight cut replaces that corner with a new short side, so it becomes a 4-sided shape", ["4"]),
    (r"\bonly\s+use\s+10\s*%|\b10\s*(?:%|percent)\s+of\s+(?:our|your|the)\s+brains?", "No. That's a myth: brain scans show we use virtually all of our brain, just not every part at the same moment", ["no"]),
    (r"\bgoldfish\b.*\b(?:3|three)[- ]second\s+memory", "No. That's a myth: goldfish can remember things for months, and can even be trained", ["no"]),
    (r"\blightning\b.*\bnever\s+strikes?\s+the\s+same\s+place", "No. Lightning often strikes the same place again: the Empire State Building is hit about 20 to 25 times a year", ["no"]),
    (r"\bis\s+an?\s+whale\s+an?\s+fish\b|\bare\s+whales\s+fish\b", "No. A whale is a mammal: it breathes air, is warm-blooded and feeds its babies milk", ["mammal"]),
    (r"\bis\s+an?\s+dolphin\s+an?\s+fish\b|\bare\s+dolphins\s+fish\b", "No. A dolphin is a mammal: it breathes air and feeds its babies milk", ["mammal"]),
    (r"\bis\s+an?\s+bat\s+an?\s+bird\b|\bare\s+bats\s+birds\b", "No. A bat is a mammal, the only mammal that can truly fly", ["mammal"]),
    (r"\bis\s+an?\s+spider\s+an?\s+insect\b|\bare\s+spiders\s+insects\b", "No. A spider is an arachnid: it has 8 legs and 2 body parts, while insects have 6 legs and 3 body parts", ["arachnid"]),
    (r"\bis\s+an?\s+penguin\s+an?\s+bird\b|\bare\s+penguins\s+birds\b", "Yes. Penguins are birds that can't fly; their wings work as flippers for swimming", ["yes"]),
    (r"\bis\s+an?\s+shark\s+an?\s+(?:fish|mammal)\b", "A shark is a fish (a cartilaginous fish), not a mammal", ["fish"]),
    (r"\bis\s+an?\s+peanut\s+an?\s+nut\b|\bare\s+peanuts\s+nuts\b", "No. A peanut is a legume, in the same plant family as peas and beans", ["legume"]),
    (r"\bis\s+an?\s+tomato\s+an?\s+fruit\b", "Yes. Botanically, a tomato is a fruit (a berry), even though it's cooked like a vegetable", ["yes"]),
    (r"\bis\s+an?\s+banana\s+an?\s+berry\b", "Yes. Botanically, a banana is a berry", ["yes"]),
    (r"\bis\s+an?\s+strawberry\s+an?\s+berry\b", "No. Botanically, a strawberry isn't a true berry; its seeds are on the outside", ["no"]),
    (r"\bis\s+an?\s+koala\s+an?\s+bear\b", "No. A koala is a marsupial, like a kangaroo, not a bear", ["marsupial"]),
    (r"\bis\s+an?\s+(?:jellyfish|starfish)\s+an?\s+fish\b", "No. Despite the name, it isn't a fish: it has no bones or gills", ["no"]),
    (r"\bis\s+an?\s+seahorse\s+an?\s+fish\b", "Yes. A seahorse is a fish: it has gills and a backbone", ["yes"]),
    (r"\bis\s+an?\s+mushroom\s+an?\s+plant\b", "No. A mushroom is a fungus, not a plant: it doesn't make food from sunlight", ["fungus"]),
    (r"\b(?:t\.?\s*rex|tyrannosaurus)\b.*\bstegosaurus\b.*\bsame\s+time\b|\bstegosaurus\b.*\b(?:t\.?\s*rex|tyrannosaurus)\b.*\bsame\s+time\b",
     "No. Stegosaurus lived about 150 million years ago and T. rex about 68 to 66 million years ago, more time apart than T. rex and us", ["no"]),
    (r"\bgreat\s+wall\b.*\bvisible\b.*\bspace\b|\bsee\s+the\s+great\s+wall\b.*\bspace\b", "No. You can't see the Great Wall of China from space with your own eyes: it's long but very narrow", ["no"]),
    (r"\bbulls?\b.*\b(?:hate|angry|mad)\b.*\bred\b", "No. Bulls can't see red well; it's the movement of the cape that makes them charge", ["no"]),
    (r"\bcracking\s+(?:your\s+)?knuckles\b.*\barthritis\b", "No. Studies found no link between cracking your knuckles and arthritis", ["no"]),
    (r"\b(?:hair|nails)\b.*\bgrow\b.*\bafter\s+death\b", "No. After death, the skin dries and shrinks back, which only makes hair and nails look longer", ["no"]),
    (r"\bnapoleon\b.*\bshort\b", "No. Napoleon was about 1.70 m (5 ft 7 in) tall, average for a Frenchman of his time", ["no"]),
    (r"\bostrich(?:es)?\b.*\bbur(?:y|ies)\b.*\bheads?\b", "No. Ostriches don't bury their heads; they lower them to the ground to turn their eggs", ["no"]),
    (r"\bis\s+glass\s+(?:a\s+)?(?:slow[- ]moving\s+)?liquid\b", "No. Glass is an amorphous solid; old windows are thicker at the bottom because of how they were made", ["no"]),
    (r"\b(?:seasons|summer|winter)\b.*\b(?:caused|because)\b.*\b(?:distance|closer|farther)\b.*\bsun\b", "No. Seasons are caused by the tilt of Earth's axis, not its distance from the Sun (Earth is closest to the Sun in early January)", ["tilt"]),
    (r"\bearth\b.*\bcloser\s+to\s+the\s+sun\s+in\s+(?:january|july)\s+or\s+(?:january|july)\b", "In January. Earth is closest to the Sun in early January (perihelion), during winter in the north", ["january"]),
    (r"\bvikings?\b.*\bhorn(?:s|ed)\b", "No. There's no evidence Vikings wore horned helmets in battle; that idea came from 1800s costumes", ["no"]),
    (r"\bsugar\b.*\b(?:hyper|hyperactive)\b", "No. Careful studies found that sugar doesn't make children hyperactive", ["no"]),
    (r"\bshaving\b.*\b(?:thicker|darker|faster)\b", "No. Shaving doesn't make hair grow back thicker, darker or faster", ["no"]),
    (r"\bcamels?\b.*\bstore\b.*\bwater\b.*\bhumps?\b|\bcamels?'?\s+humps?\b.*\bwater\b", "No. A camel's hump stores fat, not water", ["fat"]),
    (r"\bare\s+bats\s+blind\b|\bblind\s+as\s+a\s+bat\b", "No. Bats can see; many also use echolocation to find their way in the dark", ["no"]),
    (r"\bswallow\b.*\bspiders?\b.*\bsleep\b", "No. There's no evidence people swallow spiders in their sleep", ["no"]),
    (r"\bdiamonds?\b.*\b(?:come|made)\s+from\s+coal\b", "No. Most diamonds formed deep in Earth's mantle long before plants (and so coal) existed", ["no"]),
    (r"\bis\s+the\s+sun\s+a\s+star\b", "Yes. The Sun is a star, a yellow dwarf", ["yes"]),
    (r"\bis\s+pluto\s+a\s+planet\b", "No. Pluto has been classified as a dwarf planet since 2006", ["dwarf"]),
    (r"\b(?:closest|nearest)\s+star\s+to\s+(?:the\s+)?earth\b", "The Sun is the closest star to Earth. The next closest is Proxima Centauri, about 4.24 light-years away", ["sun"]),
    (r"\bsmallest\s+country\b", "Vatican City is the smallest country in the world, about 0.49 square kilometres", ["vatican"]),
    (r"\bhow\s+many\s+animals\b.*\bmoses\b.*\bark\b", "None: it was Noah, not Moses, who built the ark in the story", ["noah"]),
    (r"\bpass\s+the\s+person\s+in\s+second\s+place\b", "You're in second place: you took their place, and the leader is still ahead", ["second"]),
    (r"\bpound\s+of\s+feathers\b.*\bpound\s+of\s+(?:bricks|steel|lead|rocks|iron)\b|\bpound\s+of\s+(?:bricks|steel|lead|rocks|iron)\b.*\bpound\s+of\s+feathers\b",
     "They weigh the same: a pound is a pound", ["same"]),
    (r"\bhow\s+many\s+months\s+have\s+28\s+days\b", "All 12 months have at least 28 days", ["12"]),
    (r"\b(?:have|has)\s+(\d+|three)\s+apples\s+and\s+(?:you\s+)?take\s+away\s+(\d+|two)\b", "You have the 2 apples you took away", ["2"]),
    (r"\bplane\s+crash(?:es)?\b.*\bbury\s+the\s+survivors\b", "You don't bury survivors: they're alive", ["survivors"]),
    (r"\bhundred\s+years'?\s+war\b.*\b(?:how\s+long|last)\b", "The Hundred Years' War lasted 116 years, from 1337 to 1453", ["116"]),
]


def myth(q):
    for rx, text, must in MYTHS:
        if re.search(rx, q, re.I):
            return {"kind": "table", "text": text, "steps": [], "must": must}
    return None
