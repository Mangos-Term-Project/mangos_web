"""Child-safety filter for picture search, applied on the server.

Pixabay's safesearch removes explicit images, but not rude words in captions
or dark themes. Mangos is used by young learners, so every search result is
also checked here: a picture is dropped when any of its tags (or a search
itself) contains a blocked word. The team should review this list.

Checked against the top 20 results of all 297 suggested searches: "skeleton"
(anatomy diagrams for "body") and "shooting" (archery targets for "central")
were removed because they only blocked good pictures.

Matching is by whole word, so "butt" does not block "butterfly" or "button".
"""
import re

BLOCKED_WORDS = {
    "racism", "racismo", "racisme",
    # Additional requested search exclusions.
    "slave", "slaves", "slavery", "enslave", "enslaved",
    "esclavo", "esclavos", "esclava", "esclavas", "esclavitud",
    "esclave", "esclaves", "esclavage",
    "chain", "chains", "chained", "chaining",
    "cadena", "cadenas", "encadenado", "encadenada",
    "chaîne", "chaînes", "chaine", "chaines", "enchaîné", "enchaînée",
    "strangle", "strangles", "strangled", "strangling", "strangulation",
    "estrangular", "estrangulado", "estrangulada", "estrangulamiento",
    "étrangler", "etrangler", "étranglé", "étranglée", "étranglement",
    "snakebite", "snakebites", "snake bite", "snake bites",
    "mordedura de serpiente", "mordeduras de serpiente",
    "mordedura de víbora", "mordedura de vibora",
    "morsure de serpent", "morsures de serpent",
    "poison", "poisons", "poisoned", "poisoning", "poisonous",
    "venom", "venomous", "veneno", "venenos", "venenoso", "venenosa",
    "envenenar", "envenenado", "envenenada",
    "venin", "venimeux", "venimeuse", "empoisonner",
    "empoisonné", "empoisonnée", "empoisonnement",
    # Requested picture-search exclusions, including Spanish and French.
    "knight", "knights", "warrior", "warriors", "brave", "bravery", "bravely",
    "caballero", "caballeros", "caballera", "caballeras",
    "guerrero", "guerreros", "guerrera", "guerreras",
    "valiente", "valientes", "valentía", "valentia",
    "bravo", "bravos", "brava", "bravas",
    "chevalier", "chevaliers", "chevalière", "chevalières",
    "guerrier", "guerriers", "guerrière", "guerrières",
    "courageux", "courageuse", "courageuses", "braves", "bravoure",
    "boxing", "boxer", "boxers", "boxeo",
    "boxeador", "boxeadores", "boxeadora", "boxeadoras",
    "boxe", "boxeur", "boxeurs", "boxeuse", "boxeuses",
    "glass", "glasses", "vidrio", "vidrios", "vaso", "vasos", "verre", "verres",
    "punch", "punches", "punching", "punched",
    "puñetazo", "puñetazos", "punetazo", "punetazos", "puñetear",
    "coup de poing", "coups de poing",
    # rude words
    "shit", "shitty", "crap", "fuck", "fucking", "damn", "bitch", "ass", "asshole", "bastard", "hell", "piss",
    "wtf", "stupid", "idiot", "sucks",
    # other forms and vulgar words (matching is by whole word, so each form is listed)
    "fuck", "fucks", "fucked", "fucker", "fuckers", "fuckin", "motherfucker", "motherfucking", "fuk", "fck",
    "shits", "shitting", "bullshit", "bitches", "bitchy", "asses", "dumbass", "jackass", "damned", "goddamn",
    "bastards", "dick", "dicks", "cock", "cocks", "pussy", "cunt", "cunts", "twat", "prick", "wanker", "whore",
    "whores", "slut", "sluts", "boob", "boobs", "tits", "titties", "penis", "vagina", "dildo",
    "horny", "pervert", "milf", "nsfw", "xxx",
    # slurs (racist, homophobic, ableist); kept so they can never be searched or shown in tags
    "nigger", "niggers", "nigga", "niggas", "chink", "chinks", "spic", "spics", "wetback", "kike", "kikes",
    "gook", "gooks", "raghead", "towelhead", "beaner", "beaners", "coon", "coons", "jap", "japs", "paki",
    "pakis", "tranny", "trannies", "fag", "fags", "faggot", "faggots", "dyke", "dykes",
    "retarded", "spaz", "nazi", "nazis", "kkk", "sht", "btch", "fcking", "fckin", "phuck", "biatch", "fk", "ahole", "fking",
    # deliberate misspellings (close-enough matching would also block duck, luck, shot, witch)
    "fuq", "fuc", "fukk", "fukc", "fuks", "fukin", "fucc", "phuk", "shyt", "shiet", "sheit", "bich", "biach",
    "beyotch", "azz", "azzhole", "arse", "arsehole", "cnt", "dik", "dikk", "kunt", "hore", "sloot", "fack", "facking", "shet", "fook", "fooking", "nigah",
    # Spanish and French rude words, checked as typed (the translator often gets them wrong)
    "mierda", "puta", "puto", "joder", "coño", "cabrón", "cabron", "pendejo", "pendeja", "carajo", "chingar",
    "chingada", "verga", "gilipollas", "idiota", "estúpido", "estupido", "imbécil", "imbecil",
    "merde", "putain", "connard", "connasse", "salope", "enculé", "encule", "bordel", "conne",
    "foutre", "nique", "niquer", "couille", "couilles", "débile", "crétin",
    # adult themes
    "sex", "sexy", "sexual", "sexo", "sexe", "porn", "porno", "nu", "nue", "desnudo", "desnuda",
    "nude", "naked", "nudity", "erotic", "lingerie", "bikini", "underwear", "topless", "kiss",
    "kissing", "romance", "romantic", "lovers", "seduction", "flirt",
    # violence and fear
    "gun", "guns", "pistol", "rifle", "weapon", "weapons", "shooter", "sniper", "crosshair",
    "knife", "blood", "bloody", "gore", "kill", "killer", "murder", "dead body", "corpse", "skull", "skulls",
    "horror", "scary", "creepy", "zombie", "zombies", "monster", "demon", "devil", "satan",
    "evil", "ghost", "halloween", "death", "grave", "coffin", "suicide", "war crime", "terror", "terrorist",
    # sad family themes that upset young learners ("dad and kids" showed a divorce picture)
    "divorce", "divorced", "divorcing", "riot", "riots", "rioting", "mourning", "mourn", "mourner", "mourners", "mourns", "mourned",
    "violence", "violent", "abuse", "abused", "abuser", "abusive", "bruise", "bruised", "bruises", "victim", "victims", "grief", "grieving", "funeral", "funerals", "despair", "rage", "raging", "enraged", "burn", "burns", "burned", "burnt", "burning", "burnings", "sunburn", "sunburned", "sunburnt",
    "cigar", "cigars", "tobacco", "assault", "assaults", "assaulted", "assaulting", "violation", "violations", "violate", "violated", "violating", "flattery", "adulación", "adulacion", "flatterie",
    "weirdo", "weirdos", "creep", "creeps", "stranger", "strangers",
    "rarito", "rarita", "bicho raro", "desconocido", "desconocida", "desconocidos", "desconocidas", "acosador", "pervertido", "zarbi", "inconnu", "inconnue", "inconnus", "inconnues", "glauque",
    "hate", "hates", "hated", "hating", "hateful", "hatred", "odio", "odiar", "odioso", "odiosa", "haine", "haïr", "haineux", "haineuse", "déteste", "détester",
    "bleed", "bleeds", "bleeding", "bled", "sangre", "sangrar", "sangrando", "sangrado", "sangriento", "sangrienta", "saigner", "saigne", "saignement", "saignements", "sanglant", "sanglante",
    "danger", "dangers", "dangerous", "peligro", "peligros", "peligroso", "peligrosa", "dangereux", "dangereuse", "armed", "armado", "armada", "armados", "armadas", "armé", "armée", "armés", "armées",
    "tattoo", "tattoos", "tattooed", "tattooing", "tatuaje", "tatuajes", "tatuado", "tatuada", "tatuar", "tatouage", "tatouages", "tatoué", "tatouée", "tatoue", "skin", "skins", "piel", "pieles", "peau", "peaux",
    "inappropriate", "inapropiado", "inapropiada", "inapproprié", "inappropriée", "inapproprie",
    "crime", "crimes", "criminal", "criminals", "crimen", "crímenes", "crimenes", "delito", "delitos", "delincuente", "criminel", "criminelle", "criminels",
    "handcuff", "handcuffs", "handcuffed", "esposado", "esposada", "menottes", "menotté",
    "stalking", "stalker", "stalkers", "acecho", "acechar", "traque",
    "harass", "harassed", "harassing", "harassment", "acoso", "acosar", "hostigamiento", "harcèlement", "harcelement", "harceler", "harceleur",
    "bully", "bullies", "bullied", "bullying", "cyberbullying", "cyberbully", "matón", "maton", "intimidación", "intimidation",
    "protest", "protests", "protester", "protesters", "protestor", "protestors", "protesting", "protesta", "protestas", "protestar", "manifestante", "manifestantes", "protestation", "protestations", "manifestant", "manifestants", "manif",
    "arrest", "arrests", "arrested", "arresting", "warrant", "warrants", "arresto", "arrestos", "arrestar", "arrestado", "arrestation", "arrestations", "mandat d'arrêt",
    "attack", "attacks", "attacked", "attacking", "attacker", "heart attack", "cardiac arrest", "ataque", "ataques", "atacar", "atacado", "infarto", "attaque", "attaques", "attaquer", "attaqué", "infarctus", "crise cardiaque",
    "shirtless", "revealing", "revealing clothing", "crop top", "shirt off", "taking shirt off", "pants off", "taking pants off", "six pack", "sixpack", "abs", "bodybuilder", "bodybuilders", "bodybuilding",
    "sin camisa", "ropa reveladora", "abdominales", "culturista", "culturismo", "torse nu", "abdos", "abdominaux", "culturiste", "culturisme",
    "breast", "breasts", "womens breast", "women's breast", "nipple", "nipples", "free the nipple", "breastfeeding", "breast-feeding", "seno", "senos", "pezón", "pezon", "pezones", "teta", "tetas", "amamantar", "sein", "seins", "téton", "tétons", "teton", "mamelon", "mamelons", "allaitement",
    "black guy", "black guys", "chico negro", "hombre negro", "mec noir",
    "towel", "towels", "spa", "spas", "sauna", "saunas", "toalla", "toallas", "drap de bain", "bath", "baths", "bathe", "bathes", "bathing", "bathtub", "bathtubs", "bañarse", "bañándose", "bañandose", "bañera", "bañeras", "prendre un bain", "bain moussant", "baignade", "baigner", "baignoire",
    "homeless", "homelessness", "homless", "homelss", "homeles", "homelees", "hoemless", "homelessly", "homeless people", "poverty", "hobo", "hobos", "destitute", "beggar", "beggars", "begging", "vagrant",
    "sin hogar", "sin techo", "indigente", "indigentes", "vagabundo", "vagabundos", "mendigo", "mendigos", "pobreza", "miseria", "sans-abri", "sans abri", "sdf", "clochard", "clochards", "mendiant", "mendiants", "pauvreté", "pauvrete", "misère",
    "trump", "donald trump", "hitler", "adolf hitler", "republican", "republicans", "conservative", "conservatives", "democrat", "democrats", "politics", "political", "politician", "politicians",
    "republicano", "republicanos", "conservador", "conservadores", "demócrata", "democrata", "demócratas", "político", "politico", "políticos", "républicain", "républicains", "conservateur", "conservateurs", "démocrate", "démocrates", "politique", "politicien", "politiciens",
    "offender", "offenders", "offensive", "offense", "offence", "sex offender", "ofensivo", "ofensiva", "ofensa", "infractor", "agresor", "offensant", "offensante", "délinquant", "delinquant",
    "insult", "insults", "insulted", "insulting", "swear", "swears", "swearing", "swore", "sworn", "swear word", "swear words", "cuss", "cussing", "insulto", "insultos", "insultar", "palabrota", "palabrotas", "groserías", "groserias", "insulte", "insultes", "insulter", "juron", "jurons", "gros mot", "gros mots",
    "middle finger", "middle fingers", "flipping off", "flip off", "flipping the bird", "flip the bird", "pool", "pools", "pool party", "pool parties", "swimming pool", "swimming pools", "poolside", "piscina", "piscinas", "piscine", "piscines",
    "testicle", "testicles", "testes", "scrotum", "testículo", "testiculo", "testículos", "testiculos", "testicule", "testicules",
    "bare chest", "bare chested", "barechested", "bare back", "torso", "torsos", "no shirt", "without shirt", "without a shirt", "swimsuit", "swimsuits", "swimwear", "swim trunks", "swimming trunks", "bathing suit", "beachwear", "sunbathing", "sunbathe", "sunbather",
    "torso desnudo", "pecho desnudo", "traje de baño", "bañador", "tomar el sol", "maillot de bain", "maillot", "bronzer", "bronzage",
    "muscle", "muscles", "muscular", "biceps", "músculo", "musculo", "músculos", "musculos", "musculoso", "musculosa", "musclé", "musclée", "musculature",
    "changing", "changing room", "changing rooms", "getting changed", "undressing", "undress", "vestuario", "vestuarios", "desvestirse", "vestiaire", "vestiaires", "se déshabiller",
    "viagra", "cialis", "erectile", "erection", "erections", "impotence", "erección", "ereccion", "érection", "dress", "dresses", "vestido", "vestidos", "robe", "robes",
    "attractive", "attractiveness", "tights", "pantyhose", "stockings", "leggings", "atractivo", "atractiva", "atractivos", "atractivas", "medias", "attirant", "attirante", "séduisant", "séduisante", "collants",
    "fall down", "falls down", "falling down", "fell down", "fallen down", "falling over", "fell over", "caerse", "cayéndose", "cayendose", "se cayó", "se cayo", "tomber par terre",
    "religion", "religions", "religious", "god", "gods", "jesus", "christ", "christian", "christians", "christianity", "bible", "biblical", "pray", "prays", "praying", "prayer", "prayers", "worship", "church", "churches", "mosque", "mosques", "islam", "islamic", "muslim", "muslims", "buddha", "buddhism", "buddhist", "hindu", "hinduism", "judaism", "jewish", "synagogue", "spirituality", "crucifix", "crucifixion", "faith", "deity", "holy",
    "religión", "religioso", "religiosa", "dios", "dioses", "jesús", "cristo", "cristiano", "biblia", "rezar", "rezando", "iglesia", "iglesias", "mezquita", "dieu", "dieux", "jésus", "chrétien", "chrétienne", "prier", "prière", "prières", "église", "églises", "mosquée", "religieux", "religieuse",
    "cancer", "cancers", "tumor", "tumors", "tumour", "tumours", "disease", "diseases", "illness", "illnesses", "sickness", "chemotherapy", "chemo", "leukemia", "diabetes", "hiv", "aids", "covid", "covid-19", "coronavirus", "pandemic", "epidemic", "infection", "infections", "infected", "infectious", "flu", "influenza", "measles", "malaria", "tuberculosis", "ebola", "plague", "pneumonia", "smallpox", "chickenpox", "dementia", "alzheimer", "alzheimers",
    "cáncer", "tumores", "enfermedad", "enfermedades", "quimioterapia", "leucemia", "gripe", "pandemia", "epidemia", "infección", "infeccion", "sida", "virus del", "tumeur", "tumeurs", "maladie", "maladies", "chimiothérapie", "chimio", "leucémie", "grippe", "pandémie", "épidémie", "paludisme",
    "anus", "asylum", "asylums", "prison", "prisons", "prisoner", "prisoners", "imprisoned", "jail", "jails", "jailed", "behind bars", "bars", "behind", "asilo", "manicomio", "prisión", "prision", "prisionero", "prisioneros", "cárcel", "carcel", "cárceles", "preso", "presos", "detrás", "detras", "tras las rejas", "asile", "prisonnier", "prisonniers", "emprisonné", "détenu", "détenus", "derrière", "derriere", "barreaux",
    "brave", "braves", "bravery", "warrior", "warriors", "valiente", "valientes", "guerrero", "guerreros", "guerrera", "courageux", "courageuse", "guerrier", "guerriers", "guerrière", "dedo medio", "peineta", "doigt d'honneur", "doigts d'honneur",
    "agresión", "agresion", "agresiones", "asalto", "asaltos", "agredir", "agredido", "agredida", "agression", "agressions", "agresser", "agressé", "agressée", "rape", "raped", "rapes", "raping", "rapist", "rapists",
    "violación", "violacion", "violaciones", "violar", "violador", "violada", "viol", "viols", "violer", "violé", "violée", "violeur", "trauma", "traumas", "traumatic", "traumatized", "traumatised", "traumatizing",
    "traumático", "traumatico", "traumática", "traumatica", "traumatizado", "traumatizada", "traumatisme", "traumatismes", "traumatisé", "traumatisée", "traumatise", "traumatique",
    # Spanish and French for burn and cigar.
    "quemar", "quemadura", "quemaduras", "quemado", "quemada", "quemándose", "cigarro", "cigarros", "cigarrillo", "cigarrillos", "tabaco",
    "brûler", "bruler", "brûlure", "brulure", "brûlures", "brulures", "brûlé", "brule", "cigare", "cigares", "tabac",
    # Spanish and French for the same: violence, abuse, victims, mourning, funerals, despair.
    "violencia", "violento", "violenta", "maltrato", "maltratar", "maltratado", "víctima", "victima", "víctimas", "victimas", "luto", "duelo", "funerales", "desesperación", "desesperacion",
    "violent", "violente", "maltraitance", "maltraité", "maltraite", "victime", "victimes", "deuil", "funérailles", "funerailles", "obsèques", "obseques", "désespoir", "desespoir",
    # weapons and destruction that slipped through for "war", "soldier" and "fighting for war"
    # ("riffles" is a common misspelling in Pixabay tags; "tank" is left out because of "fish tank")
    "rifles", "riffle", "riffles", "firearm", "firearms", "ammunition", "bullet", "bullets", "grenade",
    "missile", "bomb", "bombs", "bombing", "explosion", "explosions", "apocalypse", "apocalyptic",
    "armageddon", "destruction", "warfare", "combat", "sword", "swords", "spear", "mercenary",
    # toilet words: harmless, but not what a classroom wants on screen ("toilet" itself stays allowed)
    "poop", "poops", "pooping", "poo", "pee", "pees", "peeing", "fart", "farts", "farting", "butt", "butts",
    "potty", "diaper", "diapers", "booger", "boogers", "toilet humor", "weewee", "poopoo",
    # the same in Spanish and French: searches typed in those languages are checked as typed too
    "caca", "popo", "popó", "pipi", "pipí", "pis", "pedo", "pedos", "culo", "prout", "zizi", "crotte",
    # alcohol, drugs, gambling
    "beer", "wine", "alcohol", "alcoholic", "liquor", "booze", "tequila", "rum", "mezcal", "drunk", "cocktail", "whiskey", "vodka", "cigarette", "smoking", "drugs",
    "cannabis", "marijuana", "casino", "gambling",
    # symbols that confused earlier reviews
    "occult", "illuminati", "pentagram",
}

# Misspellings one typo away from these words are blocked too ("fcuk", "biitch", "cnut"):
# one letter changed, added or missing, or two neighbouring letters swapped.
TYPO_CHECKED_WORDS = {"fuck", "fucker", "fucking", "shit", "shitty", "bitch", "bitches", "cunt", "slut", "whore", "dick", "pussy", "asshole", "nigger", "nigga", "faggot", "porn", "boobs", "penis", "dildo", "violence", "abuse", "mourning"}
# Real English words one typo away from those, which must stay searchable (duck, pitch, aunt...).
# Generated from a public English word list (github.com/dwyl/english-words), minus rude entries.
# Re-check this list when adding to TYPO_CHECKED_WORDS.
REAL_WORDS_NEAR_BLOCKED = {
    "morning", "mornings",  # one letter from "mourning"
    "violet", "violets", "amuse", "amused", "brief", "cruise", "cruises", "abase", "amuses",  # one letter from blocked words
    "niger",  # the country (place names are not in the word list)
    "aitch", "aitches", "aunt", "batch", "batches", "bick", "bigger", "bilch", "birch", "birches", "bitched",
    "blobs", "bobs", "booby", "books", "booms", "boons", "boors", "boos", "boots", "born", "botch", "botches",
    "britches", "buck", "bucker", "bucking", "bunt", "bussy", "butch", "butches", "cant", "cent", "chit",
    "chitty", "chore", "cont", "corn", "count", "crunt", "cuit", "cult", "cuna", "cund", "cunit", "curt",
    "cust", "deck", "denis", "dice", "dich", "dict", "dido", "digger", "dilo", "dink", "dirk", "disk", "ditch",
    "ditches", "dock", "dorn", "duck", "ducker", "ducking", "dunt", "fangot", "fitch", "fitches", "fuci",
    "fulk", "funk", "funker", "funking", "funt", "fusk", "fussy", "gigger", "glut", "guck", "gussy", "hick",
    "hitch", "hitches", "horn", "huck", "hunt", "hussy", "itch", "itches", "jigger", "juck", "junt", "kick",
    "lenis", "lick", "ligger", "litch", "lorn", "luck", "lucking", "lunt", "maggot", "mick", "mitch", "morn",
    "muck", "mucker", "mucking", "munt", "mussy", "nagger", "nick", "nigher", "nigua", "nitch", "norn", "peins",
    "pends", "penes", "pens", "peris", "pern", "pernis", "phit", "pick", "pirn", "pitch", "pitches", "poon",
    "porc", "pore", "pork", "porr", "port", "pory", "possy", "puck", "pucker", "pudsy", "punt", "pursy",
    "pushy", "puss", "rick", "rigger", "ruck", "rucker", "rucking", "runt", "saut", "scut", "seit", "shat",
    "shia", "shift", "shifty", "shih", "shik", "shim", "shin", "shinty", "ship", "shipt", "shirt", "shirty",
    "shist", "shita", "shiv", "shore", "shot", "shotty", "shpt", "shut", "sick", "sigger", "sitch", "skit",
    "skitty", "slat", "slit", "slitty", "slot", "slub", "slud", "slue", "slug", "sluit", "slum", "slup", "slur",
    "smit", "smut", "snigger", "snit", "sorn", "spit", "sput", "stut", "suck", "sucker", "sucking", "suit",
    "sunt", "sussy", "thore", "tick", "tigger", "torn", "tuck", "tucker", "tucking", "vick", "whare", "where",
    "whit", "whole", "whone", "whorl", "whorle", "whort", "whose", "wick", "wigger", "witch", "witches", "wore",
    "worn", "yuck", "yucker", "yucking", "zigger"
}

_LETTERS = re.compile(r"[^\W\d_]+")  # runs of letters, including accented ones ("pipí")
# Symbols used to disguise a word inside it: "f*ck", "sh!t", "b!tch" are read as "fck", "sht", "btch".
_DISGUISE = re.compile(r"(?<=\w)[*!@$#%.]+(?=\w)")


# Three or more of the same letter ("fuuuuck", "shiiiit"); English words almost never have this.
_STRETCHED = re.compile(r"(.)\1{2,}")


def _spelled_out(tokens):
    """Single letters typed apart ("f u c k") joined back into words."""
    joined, run = [], []
    for token in tokens + [""]:
        if len(token) == 1:
            run.append(token)
            continue
        if len(run) >= 3:
            joined.append("".join(run))
        run = []
    return joined


# Numbers and symbols used as letters ("sh1t", "@ss", "b!tch"). "1" can be i or l ("he11").
_LOOKALIKE_I = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "9": "g",
                              "@": "a", "$": "s", "!": "i", "|": "l", "+": "t"})
_LOOKALIKE_L = str.maketrans({"1": "l", "!": "l"})
_RAW = re.compile(r"[\w@$!|+*.#%]+")
# Letters that sound or look alike: "fvck", "phuck".
_SOUNDALIKE = ((re.compile(r"v"), "u"), (re.compile(r"ph"), "f"))


def _lookalike_words(text):
    """Words written with numbers or symbols for letters, read as letters."""
    words = []
    for raw in _RAW.findall(text):
        if raw.isalpha():
            continue
        for variant in (raw.translate(_LOOKALIKE_I), raw.translate(_LOOKALIKE_L).translate(_LOOKALIKE_I)):
            words += _LETTERS.findall(_DISGUISE.sub("", variant))
    return words


def _words(text):
    text = text.lower()
    plain = _LETTERS.findall(text)
    tokens = plain + _LETTERS.findall(_DISGUISE.sub("", text)) + _spelled_out(plain) + _lookalike_words(text)
    # "fvck" is also checked as "fuck" (only as an extra spelling, so "very" is still allowed).
    tokens += [pattern.sub(letter, t) for t in tokens for pattern, letter in _SOUNDALIKE if pattern.search(t)]
    # "fuuuuck" is checked as "fuck" and "fuuck", so stretched words match whatever their spelling.
    tokens += [_STRETCHED.sub(repeat, t) for t in tokens if _STRETCHED.search(t) for repeat in (r"\1", r"\1\1")]
    words = set(tokens)
    words.update(f"{a} {b}" for a, b in zip(plain, plain[1:]))  # two-word entries such as "dead body"
    return words


# Rude only in French, normal words elsewhere: "con" is "with" in Spanish and
# "bite" is English. Blocked only in searches typed in French mode.
FRENCH_ONLY_WORDS = {"con", "cons", "bite", "bites", "sang", "d honneur"}  # "d honneur": doigt d'honneur  # "sang": blood in French, sang in English
# The opposite: a slur in English, but "en retard" means "late" in French.
# Blocked everywhere (picture tags too, which are English) except searches typed in French mode.
NOT_IN_FRENCH_WORDS = {"retard", "retards"}


def _one_typo_apart(a, b):
    """True when a and b differ by one letter changed, added or missing, or two neighbours swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1
                                   and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    shorter, longer = sorted((a, b), key=len)
    return any(longer[:i] + longer[i + 1:] == shorter for i in range(len(longer)))


def _misspelled_blocked_word(words):
    return any(len(word) >= 4 and " " not in word and word not in REAL_WORDS_NEAR_BLOCKED
               and any(_one_typo_apart(word, blocked) for blocked in TYPO_CHECKED_WORDS)
               for word in words)


def is_blocked(text, language="en"):
    """True when text (a search or a picture's tags) contains a blocked word.

    language is the language the learner typed in ("en", "es" or "fr").
    """
    words = _words(text or "")
    return (bool(words & BLOCKED_WORDS) or (language == "fr" and bool(words & FRENCH_ONLY_WORDS))
            or (language != "fr" and bool(words & NOT_IN_FRENCH_WORDS))
            or _misspelled_blocked_word(words))
