"""Original detective cases (fictional people and places).

Each case pairs a formal definition (what the solver checks) with a dossier
(what players read). Evidence with ``constraint_ids`` stands for exactly that
formal fact; evidence without them is background. Suspects' alibis and
statements are their *claims*, which may be false; only the formal
constraints are facts. Every case is re-solved at seed time and published
only if the solver proves the solution UNIQUE.
"""

from app.services.case_publishing import CaseContent


def _cat(cid: str, name: str, members: list[tuple[str, str]], ordered: bool = False) -> dict:
    return {"id": cid, "name": name, "ordered": ordered,
            "entities": [{"id": i, "name": n} for i, n in members]}


# --------------------------------------------------------------------------
# 1. The Wexcombe Sapphire: a private gathering (locations + arrival order)
# --------------------------------------------------------------------------

WEXCOMBE = CaseContent(
    slug="wexcombe-sapphire",
    title="The Wexcombe Sapphire",
    summary="A sapphire vanishes from a locked case during a dinner party when the lights fail for one minute.",
    setting="Country house",
    difficulty="easy",
    puzzle_type="ordering",
    definition={
        "id": "wexcombe-sapphire",
        "categories": [
            _cat("suspect", "Guest", [("delphine", "Delphine Moreau"), ("rufus", "Rufus Hale"),
                                      ("priya", "Priya Nandakumar"), ("tobias", "Tobias Wren")]),
            _cat("room", "Room at 22:00", [("library", "Library"), ("conservatory", "Conservatory"),
                                           ("kitchen", "Kitchen"), ("terrace", "Terrace")]),
            _cat("arrival", "Arrival", [("first", "1st to arrive"), ("second", "2nd to arrive"),
                                        ("third", "3rd to arrive"), ("fourth", "4th to arrive")], ordered=True),
        ],
        "constraints": [
            {"id": "c1", "type": "same", "a": "tobias", "b": "kitchen",
             "text": "Tobias was in the kitchen at 22:00."},
            {"id": "c2", "type": "same", "a": "delphine", "b": "fourth",
             "text": "Delphine was the last guest to arrive."},
            {"id": "c3", "type": "offset", "a": "tobias", "b": "terrace", "by": "arrival", "offset": 1,
             "text": "The guest on the terrace arrived immediately after Tobias."},
            {"id": "c4", "type": "before", "a": "rufus", "b": "priya", "by": "arrival",
             "text": "Rufus arrived before Priya."},
            {"id": "c5", "type": "different", "a": "priya", "b": "terrace",
             "text": "Priya was not on the terrace."},
            {"id": "c6", "type": "same", "a": "fourth", "b": "conservatory",
             "text": "The last guest to arrive was in the conservatory at 22:00."},
        ],
    },
    dossier={
        "premise": (
            "Lady Imelda Wexcombe invited four guests to dinner to show them the family sapphire before its sale. "
            "At 22:00 a fuse tripped and the house went dark for less than a minute. When the lights returned, "
            "the library display case stood open and empty."
        ),
        "objectives": [
            "Work out where each guest was at 22:00.",
            "Work out the order in which the guests arrived.",
            "Name the guest who took the sapphire.",
        ],
        "setting": "Wexcombe House, a rain-soaked country house, on a Saturday evening in October.",
        "locations": [
            {"id": "hall", "name": "Entrance hall", "description": "Where the doorman greets guests and the coat check stands."},
            {"id": "library", "name": "Library", "description": "Home of the sapphire's display case and the desk that holds its key."},
            {"id": "conservatory", "name": "Conservatory", "description": "Glasshouse full of orchids, the only flowers in bloom this month."},
            {"id": "kitchen", "name": "Kitchen", "description": "Warm, busy, and run by the cook, Mrs Pell."},
            {"id": "terrace", "name": "Terrace", "description": "Stone terrace, wet from the evening rain; the smokers' retreat."},
        ],
        "suspects": [
            {"id": "delphine", "occupation": "Art dealer",
             "description": "Sharp-eyed and impatient; she hoped to broker the sapphire's sale herself.",
             "attributes": [{"label": "Age", "value": "52"}, {"label": "Known to host", "value": "Twenty years"}],
             "alibi": "\"I was in the conservatory, away from all that chatter.\""},
            {"id": "rufus", "occupation": "Retired yacht broker",
             "description": "Genial, loud, and never far from a cigar.",
             "attributes": [{"label": "Age", "value": "67"}, {"label": "Habit", "value": "Smokes cigars outdoors"}],
             "alibi": "\"On the terrace with a cigar, rain or no rain.\""},
            {"id": "priya", "occupation": "Gem appraiser",
             "description": "Hired to value the sapphire; the only guest who had handled it.",
             "attributes": [{"label": "Age", "value": "38"}, {"label": "Footwear", "value": "Satin evening shoes"}],
             "alibi": "\"I was admiring the orchids in the conservatory.\""},
            {"id": "tobias", "occupation": "The host's nephew",
             "description": "Charming, perpetually hungry, and perpetually short of money.",
             "attributes": [{"label": "Age", "value": "26"}, {"label": "Came from", "value": "The railway station"}],
             "alibi": "\"Raiding the kitchen. Ask Mrs Pell.\""},
        ],
        "evidence": [
            {"id": "cook", "title": "The cook's statement", "kind": "testimony", "location_id": "kitchen",
             "suspect_ids": ["tobias"], "constraint_ids": ["c1"],
             "description": "Mrs Pell: \"Master Tobias was here picking at the trifle when the lights went. I had my hand on his collar.\""},
            {"id": "guestbook", "title": "The guest book", "kind": "document", "location_id": "hall",
             "suspect_ids": ["delphine"], "event_ids": ["arrivals"], "constraint_ids": ["c2"],
             "description": "Guests sign on arrival. Delphine Moreau's signature is the last of the evening."},
            {"id": "doorman", "title": "The doorman's notes", "kind": "testimony", "location_id": "hall",
             "suspect_ids": ["tobias"], "event_ids": ["arrivals"], "constraint_ids": ["c3"],
             "description": "\"The gentleman who later went out to smoke on the terrace came in right behind Mr Wren.\""},
            {"id": "coatcheck", "title": "Coat-check tickets", "kind": "record", "location_id": "hall",
             "suspect_ids": ["rufus", "priya"], "event_ids": ["arrivals"], "constraint_ids": ["c4"],
             "description": "Tickets are handed out in arrival order. Rufus's ticket number is lower than Priya's."},
            {"id": "shoes", "title": "Spotless evening shoes", "kind": "physical", "location_id": "terrace",
             "suspect_ids": ["priya"], "constraint_ids": ["c5"],
             "description": "Anyone who stood on the rain-soaked terrace came in with wet, gritty soles. Priya's satin shoes are spotless."},
            {"id": "pollen", "title": "Orchid pollen", "kind": "forensic", "location_id": "conservatory",
             "constraint_ids": ["c6"],
             "description": "Orange pollen from the conservatory orchids dusts the coat of the last guest to arrive; the butler hung that coat himself."},
            {"id": "display-case", "title": "The empty display case", "kind": "physical", "location_id": "library",
             "event_ids": ["viewing", "blackout"],
             "description": "Opened with the key from the library desk, not forced, during the 22:00 blackout. Only someone in the library could have done it."},
            {"id": "glass", "title": "A broken wine glass", "kind": "physical", "location_id": "hall",
             "event_ids": ["blackout"],
             "description": "Knocked over in the hall when the lights went out. It says nothing about who was where."},
        ],
        "timeline": [
            {"id": "arrivals", "time": "19:00", "sequence": 1, "title": "Guests arrive, one at a time",
             "description": "Four guests arrive between 19:00 and 20:00. The order is part of the investigation.",
             "location_id": "hall", "certainty": "confirmed"},
            {"id": "viewing", "time": "21:30", "sequence": 2, "title": "The sapphire is shown",
             "description": "Lady Wexcombe shows the sapphire to all four guests, then locks it in the library case.",
             "location_id": "library", "suspect_ids": ["delphine", "rufus", "priya", "tobias"]},
            {"id": "disperse", "time": "21:50", "sequence": 3, "title": "Guests disperse",
             "description": "The guests drift off to different rooms.", "certainty": "estimated"},
            {"id": "blackout", "time": "22:00", "sequence": 4, "title": "The lights fail",
             "description": "A fuse trips for under a minute. When the lights return, the case is open and empty.",
             "location_id": "library"},
            {"id": "alarm", "time": "22:05", "sequence": 5, "title": "The alarm is raised",
             "description": "The butler finds the empty case and locks every door of the house."},
            {"id": "exit", "title": "The thief leaves the library",
             "description": "Sometime after 22:00 the thief slipped out of the library. Nobody saw it, and its timing is unknown.",
             "location_id": "library", "certainty": "unknown"},
        ],
        "relationships": [
            {"a": "tobias", "b": "priya", "kind": "Recommended",
             "description": "Tobias recommended Priya to his aunt as an appraiser."},
            {"a": "delphine", "b": "rufus", "kind": "Former partners",
             "description": "Delphine and Rufus once ran a gallery together and parted on bad terms."},
        ],
        "questions": [
            {"category": "room", "prompt": "Where was each guest at 22:00?"},
            {"category": "arrival", "prompt": "In what order did the guests arrive?"},
        ],
        "culprit": {
            "category": "room", "entity": "library", "question": "Who took the Wexcombe Sapphire?",
            "rule": "The case was opened with the library key during the blackout, so the guest in the library at 22:00 is the thief.",
        },
        "epilogue": (
            "Priya Nandakumar took the sapphire. Delphine signed the guest book last, and the orchid pollen puts the "
            "last arrival in the conservatory. Tobias was pinned in the kitchen by the cook, and Priya's spotless shoes "
            "keep her off the terrace, so the terrace smoker was Rufus, who by the doorman's notes arrived right after "
            "Tobias. With Rufus ahead of Priya on the coat-check tickets, the order was Tobias, Rufus, Priya, Delphine, "
            "and the only room left for Priya was the library. Her conservatory alibi was borrowed from Delphine."
        ),
    },
)

# --------------------------------------------------------------------------
# 2. Silence at Halvard Station: truth and lies (one false statement)
# --------------------------------------------------------------------------

HALVARD = CaseContent(
    slug="halvard-station",
    title="Silence at Halvard Station",
    summary="At a polar research station, someone cuts the generator's fuel line during a storm. One statement is a lie.",
    setting="Polar research station",
    difficulty="hard",
    puzzle_type="truth",
    definition={
        "id": "halvard-station",
        "categories": [
            _cat("suspect", "Crew member", [("anja", "Dr Anja Lindqvist"), ("mateo", "Mateo Ruiz"),
                                            ("keziah", "Keziah Obi"), ("soren", "Soren Dahl")]),
            _cat("module", "Module at 03:00", [("generator", "Generator room"), ("comms", "Comms room"),
                                               ("lab", "Ice-core lab"), ("greenhouse", "Greenhouse")]),
            _cat("keycard", "Keycard", [("red", "Red card"), ("blue", "Blue card"),
                                        ("green", "Green card"), ("yellow", "Yellow card")]),
        ],
        "constraints": [
            {"id": "t1", "type": "truth_count", "min_true": 3, "max_true": 3,
             "text": "Sensor data later confirmed three of the four statements. Exactly one is false.",
             "statements": [
                 {"id": "s1", "speaker": "anja", "text": "I was in the ice-core lab the whole time.",
                  "claim": {"type": "same", "a": "anja", "b": "lab"}},
                 {"id": "s2", "speaker": "mateo", "text": "I was in the comms room, checking the radio.",
                  "claim": {"type": "same", "a": "mateo", "b": "comms"}},
                 {"id": "s3", "speaker": "keziah", "text": "Soren was on the radio in the comms room.",
                  "claim": {"type": "same", "a": "soren", "b": "comms"}},
                 {"id": "s4", "speaker": "soren", "text": "Keziah was tending the greenhouse.",
                  "claim": {"type": "same", "a": "keziah", "b": "greenhouse"}},
             ]},
            {"id": "k1", "type": "same", "a": "red", "b": "generator",
             "text": "The red keycard opened the generator room at 02:58."},
            {"id": "k2", "type": "same", "a": "anja", "b": "blue",
             "text": "Anja carries the blue keycard."},
            {"id": "k3", "type": "same", "a": "green", "b": "comms",
             "text": "The green keycard unlocked the comms console at 02:55."},
            {"id": "k4", "type": "different", "a": "soren", "b": "red",
             "text": "Soren does not carry the red keycard."},
        ],
    },
    dossier={
        "premise": (
            "During a storm at 03:00, Halvard Station lost power: someone had cut the generator's fuel line by hand. "
            "Each of the four crew members on duty was alone in a different module. Each carries a different "
            "keycard, and every door logs the card that opens it."
        ),
        "objectives": [
            "Work out which module each crew member was in at 03:00.",
            "Work out which keycard each crew member carries.",
            "Name the saboteur.",
        ],
        "setting": "Halvard Station, a four-module research base on an ice shelf, during the polar night.",
        "locations": [
            {"id": "generator", "name": "Generator room", "description": "Diesel generator and fuel lines. Card-locked."},
            {"id": "comms", "name": "Comms room", "description": "Radio and satellite console. The console needs a card to unlock."},
            {"id": "lab", "name": "Ice-core lab", "description": "Freezers full of ice cores; cold, quiet, and windowless."},
            {"id": "greenhouse", "name": "Greenhouse", "description": "Hydroponic racks under grow lights."},
        ],
        "suspects": [
            {"id": "anja", "occupation": "Glaciologist and station lead",
             "description": "Methodical. She filed a safety complaint about the generator maintenance last month.",
             "attributes": [{"label": "Winters at Halvard", "value": "3"}],
             "statement": "\"I was in the ice-core lab the whole time.\""},
            {"id": "mateo", "occupation": "Station engineer",
             "description": "Responsible for the generator. His contract is under review after the safety complaint.",
             "attributes": [{"label": "Winters at Halvard", "value": "1"}],
             "statement": "\"I was in the comms room, checking the radio.\""},
            {"id": "keziah", "occupation": "Station medic",
             "description": "Calm, observant, and on the night shift with Soren.",
             "attributes": [{"label": "Winters at Halvard", "value": "2"}],
             "statement": "\"Soren was on the radio in the comms room.\""},
            {"id": "soren", "occupation": "Radio operator",
             "description": "Lost his first keycard in October and was issued a replacement.",
             "attributes": [{"label": "Winters at Halvard", "value": "2"}],
             "statement": "\"Keziah was tending the greenhouse.\""},
        ],
        "evidence": [
            {"id": "statements", "title": "The four statements", "kind": "testimony",
             "suspect_ids": ["anja", "mateo", "keziah", "soren"], "event_ids": ["interviews"], "constraint_ids": ["t1"],
             "description": "Each crew member made one statement. Sensor data later confirmed three of them; exactly one is false."},
            {"id": "door-log", "title": "Generator door log", "kind": "record", "location_id": "generator",
             "event_ids": ["door"], "constraint_ids": ["k1"],
             "description": "02:58: generator room opened with the RED card."},
            {"id": "register", "title": "Keycard register", "kind": "document", "suspect_ids": ["anja"],
             "constraint_ids": ["k2"],
             "description": "The station lead's own entry: Dr Lindqvist, BLUE card."},
            {"id": "console", "title": "Comms console log", "kind": "record", "location_id": "comms",
             "event_ids": ["console"], "constraint_ids": ["k3"],
             "description": "02:55: comms console unlocked with the GREEN card; it stayed in use until the power failed."},
            {"id": "maintenance", "title": "Maintenance note", "kind": "document", "suspect_ids": ["soren"],
             "constraint_ids": ["k4"],
             "description": "\"Soren Dahl's lost card deactivated; replacement issued.\" The lost card was red, and the red card now in use is not his."},
            {"id": "fuel-line", "title": "The cut fuel line", "kind": "physical", "location_id": "generator",
             "event_ids": ["blackout"],
             "description": "Cut with snips at 03:00, from inside the generator room. Whoever was there did it."},
            {"id": "aurora", "title": "Aurora photographs", "kind": "physical",
             "description": "A camera on the roof took photos of the aurora all night. They are beautiful and irrelevant."},
        ],
        "timeline": [
            {"id": "storm", "time": "02:30", "sequence": 1, "title": "Storm peaks",
             "description": "Winds above 90 km/h; everyone stays inside."},
            {"id": "console", "time": "02:55", "sequence": 2, "title": "Comms console unlocked",
             "description": "The console is unlocked with a card.", "location_id": "comms"},
            {"id": "door", "time": "02:58", "sequence": 3, "title": "Generator room opened",
             "description": "The generator room door is opened with a card.", "location_id": "generator"},
            {"id": "blackout", "time": "03:00", "sequence": 4, "title": "Power fails",
             "description": "The generator stops; the fuel line has been cut.", "location_id": "generator"},
            {"id": "backup", "time": "03:20", "sequence": 5, "title": "Backup batteries engage",
             "description": "Emergency lighting returns. Nobody has left their module."},
            {"id": "interviews", "time": "04:00", "sequence": 6, "title": "Statements taken",
             "description": "The station lead collects one statement from each crew member, herself included."},
        ],
        "relationships": [
            {"a": "anja", "b": "mateo", "kind": "Complaint",
             "description": "Anja's safety complaint put Mateo's contract under review."},
            {"a": "keziah", "b": "soren", "kind": "Night shift",
             "description": "Keziah and Soren share the night shift."},
        ],
        "questions": [
            {"category": "module", "prompt": "Which module was each crew member in at 03:00?"},
            {"category": "keycard", "prompt": "Which keycard does each crew member carry?"},
        ],
        "culprit": {
            "category": "module", "entity": "generator", "question": "Who sabotaged the generator?",
            "rule": "The fuel line was cut by hand inside the generator room at 03:00, so whoever was there is the saboteur.",
        },
        "epilogue": (
            "Mateo Ruiz cut the fuel line. Statements two and three both put someone in the comms room, so if both were "
            "true two people would share it; one of them is the lie. Soren cannot hold the red card that opened the "
            "generator room, and the green card was on the comms console, so Soren was in comms and Mateo's statement "
            "was the lie. Mateo opened the generator room with the red card at 02:58."
        ),
    },
)

# --------------------------------------------------------------------------
# 3. The Marlow Ledger: a tightly ordered timeline
# --------------------------------------------------------------------------

MARLOW = CaseContent(
    slug="marlow-ledger",
    title="The Marlow Ledger",
    summary="Four visitors, four quarter-hour slots in the auction vault, and a ledger that vanished in the last one.",
    setting="Auction house",
    difficulty="medium",
    puzzle_type="ordering",
    definition={
        "id": "marlow-ledger",
        "categories": [
            _cat("suspect", "Visitor", [("mira", "Mira Halloran"), ("basil", "Basil Okafor"),
                                        ("celeste", "Celeste Varga"), ("dmitri", "Dmitri Ross")]),
            _cat("entry", "Vault slot", [("e2000", "20:00 slot"), ("e2015", "20:15 slot"),
                                         ("e2030", "20:30 slot"), ("e2045", "20:45 slot")], ordered=True),
            _cat("item", "Carried in", [("umbrella", "Umbrella"), ("briefcase", "Briefcase"),
                                        ("camera", "Camera"), ("bouquet", "Bouquet")]),
        ],
        "constraints": [
            {"id": "m1", "type": "offset", "a": "mira", "b": "dmitri", "by": "entry", "offset": 1,
             "text": "Dmitri's vault slot came immediately after Mira's."},
            {"id": "m2", "type": "before", "a": "basil", "b": "mira", "by": "entry",
             "text": "Basil entered the vault before Mira."},
            {"id": "m3", "type": "adjacent", "a": "umbrella", "b": "briefcase", "by": "entry",
             "text": "The umbrella and the briefcase came into the vault in consecutive slots."},
            {"id": "m4", "type": "same", "a": "camera", "b": "e2015",
             "text": "The camera was carried in during the 20:15 slot."},
            {"id": "m5", "type": "different", "a": "celeste", "b": "umbrella",
             "text": "Celeste did not carry the umbrella."},
            {"id": "m6", "type": "before", "a": "mira", "b": "celeste", "by": "entry",
             "text": "Mira's slot came before Celeste's."},
        ],
    },
    dossier={
        "premise": (
            "Before the Marlow & Finch evening sale, four visitors each had one private quarter-hour in the vault to "
            "inspect the lots. The guard saw the 1790s Marlow shipping ledger on its shelf at 20:44. When the vault "
            "closed at 21:00, the shelf was empty."
        ),
        "objectives": [
            "Work out which vault slot each visitor had.",
            "Work out what each visitor carried in.",
            "Name the visitor who took the ledger.",
        ],
        "setting": "Marlow & Finch auction house, on a wet Thursday evening.",
        "locations": [
            {"id": "vault", "name": "The vault", "description": "One visitor at a time, in 15-minute slots from 20:00."},
            {"id": "corridor", "name": "Vault corridor", "description": "Covered by a still camera that photographs anyone entering."},
            {"id": "cloakroom", "name": "Cloakroom", "description": "Where wet coats and umbrellas are meant to be left."},
        ],
        "suspects": [
            {"id": "mira", "occupation": "Auctioneer",
             "description": "Running tonight's sale; she photographs every lot for the catalogue.",
             "attributes": [{"label": "Access", "value": "Staff"}],
             "alibi": "\"I was in and out quickly, photographing the lots.\""},
            {"id": "basil", "occupation": "Porter",
             "description": "Brought the evening's flowers to the vault before anyone else needed it.",
             "attributes": [{"label": "Access", "value": "Staff"}],
             "alibi": "\"I dropped off the flowers and left.\""},
            {"id": "celeste", "occupation": "Collector",
             "description": "Has bid on maritime documents for years and lost the last two to rival buyers.",
             "attributes": [{"label": "Access", "value": "VIP bidder"}],
             "alibi": "\"I glanced at the ledger and left it exactly where it was.\""},
            {"id": "dmitri", "occupation": "Courier",
             "description": "Delivering a consignment for tomorrow's sale; came in from the rain.",
             "attributes": [{"label": "Access", "value": "Contractor"}],
             "alibi": "\"I signed in, dropped the parcel, and went straight out.\""},
        ],
        "evidence": [
            {"id": "vault-book", "title": "The vault book", "kind": "document", "location_id": "vault",
             "suspect_ids": ["mira", "dmitri"], "constraint_ids": ["m1"],
             "description": "Signatures in slot order. Dmitri's signature comes immediately after Mira's."},
            {"id": "corridor-photo", "title": "Corridor photographs", "kind": "record", "location_id": "corridor",
             "suspect_ids": ["basil", "mira"], "constraint_ids": ["m2"],
             "description": "The corridor camera caught Basil going in before Mira; the frames between are blurred by steam."},
            {"id": "drips", "title": "The drip trail", "kind": "physical", "location_id": "vault",
             "constraint_ids": ["m3"],
             "description": "Rainwater from an umbrella pooled where a briefcase was set down while still wet: they arrived in consecutive slots."},
            {"id": "camera-clock", "title": "Camera timestamps", "kind": "forensic",
             "event_ids": ["slot2"], "constraint_ids": ["m4"],
             "description": "Photos of the lots, taken inside the vault, are stamped between 20:16 and 20:27."},
            {"id": "cloakroom-ticket", "title": "Cloakroom ticket", "kind": "record", "location_id": "cloakroom",
             "suspect_ids": ["celeste"], "constraint_ids": ["m5"],
             "description": "Celeste checked her umbrella at the cloakroom on arrival and collected it only at 21:30."},
            {"id": "guard", "title": "The guard's statement", "kind": "testimony", "location_id": "vault",
             "suspect_ids": ["mira", "celeste"], "constraint_ids": ["m6"],
             "description": "\"Ms Halloran had long gone by the time Ms Varga went in.\""},
            {"id": "empty-shelf", "title": "The empty shelf", "kind": "physical", "location_id": "vault",
             "event_ids": ["check", "closing"],
             "description": "The ledger was on the shelf at 20:44 and gone by 21:00, so only the 20:45 visitor could have taken it."},
            {"id": "rain", "title": "Rain all evening", "kind": "record",
             "description": "Steady rain from 19:30. Explains the wet coats, and nothing else."},
        ],
        "timeline": [
            {"id": "slot1", "time": "20:00", "sequence": 1, "title": "First vault slot",
             "description": "The first visitor enters. Who it was is part of the investigation.", "location_id": "vault"},
            {"id": "slot2", "time": "20:15", "sequence": 2, "title": "Second vault slot",
             "description": "The second visitor enters.", "location_id": "vault"},
            {"id": "slot3", "time": "20:30", "sequence": 3, "title": "Third vault slot",
             "description": "The third visitor enters.", "location_id": "vault"},
            {"id": "check", "time": "20:44", "sequence": 4, "title": "Guard's check",
             "description": "The guard sees the ledger on its shelf.", "location_id": "vault"},
            {"id": "slot4", "time": "20:45", "sequence": 5, "title": "Fourth vault slot",
             "description": "The last visitor enters.", "location_id": "vault"},
            {"id": "closing", "time": "21:00", "sequence": 6, "title": "Vault closes",
             "description": "The ledger's shelf is empty.", "location_id": "vault"},
        ],
        "relationships": [
            {"a": "celeste", "b": "mira", "kind": "Rival bidder",
             "description": "Celeste blames Mira's auction house for the two documents she lost."},
            {"a": "basil", "b": "dmitri", "kind": "Acquaintances",
             "description": "Basil signs for Dmitri's deliveries most weeks."},
        ],
        "questions": [
            {"category": "entry", "prompt": "Which vault slot did each visitor have?"},
            {"category": "item", "prompt": "What did each visitor carry into the vault?"},
        ],
        "culprit": {
            "category": "entry", "entity": "e2045", "question": "Who took the Marlow ledger?",
            "rule": "The ledger was on its shelf at 20:44 and gone by 21:00, so the visitor in the 20:45 slot took it.",
        },
        "epilogue": (
            "Celeste Varga took the ledger, hidden in her briefcase. The camera fixes the 20:15 slot; Mira must come "
            "after Basil and before both Dmitri (immediately after her) and Celeste, so Basil had 20:00, Mira 20:15 "
            "with her catalogue camera, Dmitri 20:30 and Celeste 20:45. Celeste had checked her umbrella, so the "
            "umbrella came with Dmitri, and the wet briefcase beside it was hers."
        ),
    },
)

# --------------------------------------------------------------------------
# 4. The Clockmaker's Commission: who sat where, holding what
# --------------------------------------------------------------------------

CLOCKMAKER = CaseContent(
    slug="clockmakers-commission",
    title="The Clockmaker's Commission",
    summary="A finished watch movement disappears from a workshop safe while four apprentices sit at their benches.",
    setting="Watchmaker's workshop",
    difficulty="easy",
    puzzle_type="grid",
    definition={
        "id": "clockmakers-commission",
        "categories": [
            _cat("suspect", "Apprentice", [("ansel", "Ansel Brook"), ("bettina", "Bettina Cole"),
                                           ("cyrus", "Cyrus Dane"), ("delia", "Delia Frost")]),
            _cat("bench", "Bench at 15:30", [("engraving", "Engraving bench"), ("polishing", "Polishing bench"),
                                             ("assembly", "Assembly bench"), ("repair", "Repair bench")]),
            _cat("tool", "Tool in hand", [("loupe", "Loupe"), ("tweezers", "Tweezers"),
                                          ("oiler", "Oiler"), ("screwdriver", "Screwdriver")]),
        ],
        "constraints": [
            {"id": "k1", "type": "same", "a": "delia", "b": "engraving",
             "text": "Delia was at the engraving bench at 15:30."},
            {"id": "k2", "type": "same", "a": "oiler", "b": "polishing",
             "text": "The oiler was in use at the polishing bench."},
            {"id": "k3", "type": "same", "a": "cyrus", "b": "tweezers",
             "text": "Cyrus was holding the fine tweezers."},
            {"id": "k4", "type": "different", "a": "ansel", "b": "assembly",
             "text": "Ansel was not at the assembly bench."},
            {"id": "k5", "type": "same", "a": "screwdriver", "b": "assembly",
             "text": "The screwdriver was in use at the assembly bench."},
        ],
    },
    dossier={
        "premise": (
            "Master clockmaker Odile Fenwick finished a gold tourbillon movement for a private commission and locked "
            "it in the small safe built under the assembly bench. At 15:30 the shop bell rang and she went to the "
            "front counter for ten minutes. When she came back, the safe was open and the movement was gone. Her four "
            "apprentices had not left their benches."
        ),
        "objectives": [
            "Work out which bench each apprentice was at when the bell rang.",
            "Work out which tool each apprentice was holding.",
            "Name the apprentice who took the movement.",
        ],
        "setting": "Fenwick & Daughter, a narrow clock and watch workshop above a shop on Tallow Lane, one wet afternoon.",
        "locations": [
            {"id": "workshop", "name": "The workshop", "description": "Four benches under one long window, each with its own lamp."},
            {"id": "counter", "name": "Front counter", "description": "Downstairs, out of sight of the benches."},
            {"id": "assembly-safe", "name": "Assembly-bench safe", "description": "A small safe fixed under the assembly bench; its dial faces the bench seat."},
        ],
        "suspects": [
            {"id": "ansel", "occupation": "Second-year apprentice",
             "description": "Tall and careful; asked for a pay rise last month and was refused.",
             "attributes": [{"label": "Height", "value": "1.93 m"}, {"label": "Years at Fenwick's", "value": "2"}],
             "alibi": "\"I was buffing cases the whole time. Look at my hands.\""},
            {"id": "bettina", "occupation": "Senior apprentice",
             "description": "The most skilled of the four, and the only one Odile lets fit movements into cases.",
             "attributes": [{"label": "Height", "value": "1.58 m"}, {"label": "Years at Fenwick's", "value": "5"}],
             "alibi": "\"I was at the repair bench, fixing a carriage clock for a customer.\""},
            {"id": "cyrus", "occupation": "First-year apprentice",
             "description": "Nervous, short-sighted, and in debt to a pawnbroker on the next street.",
             "attributes": [{"label": "Eyesight", "value": "Strong spectacles"}, {"label": "Years at Fenwick's", "value": "1"}],
             "alibi": "\"I was resetting hairsprings. You need tweezers and a steady hand for that.\""},
            {"id": "delia", "occupation": "Engraver",
             "description": "Odile's niece; engraves dials and case-backs and keeps the workshop log.",
             "attributes": [{"label": "Speciality", "value": "Dial engraving"}, {"label": "Years at Fenwick's", "value": "3"}],
             "alibi": "\"I was finishing the monogram on the case-back.\""},
        ],
        "evidence": [
            {"id": "log", "title": "The workshop log", "kind": "record", "location_id": "workshop",
             "suspect_ids": ["delia"], "event_ids": ["bell"], "constraint_ids": ["k1"],
             "description": "Each bench is signed for after lunch. At 13:00 Delia signed for the engraving bench, and its lamp timer shows it burning without a break until 16:00."},
            {"id": "oil", "title": "Oil on the polishing cloth", "kind": "forensic", "location_id": "workshop",
             "constraint_ids": ["k2"],
             "description": "Fresh drops of watch oil soak the polishing bench's cloth. The oiler was in use there at 15:30, not anywhere else."},
            {"id": "tweezers", "title": "Odile's own tweezers", "kind": "testimony", "location_id": "workshop",
             "suspect_ids": ["cyrus"], "constraint_ids": ["k3"],
             "description": "Odile: \"Cyrus borrowed my fine tweezers just before the bell. He still had them in his hand when I came back up.\""},
            {"id": "stool", "title": "The assembly stool", "kind": "physical", "location_id": "assembly-safe",
             "suspect_ids": ["ansel"], "constraint_ids": ["k4"],
             "description": "The assembly bench stool is screwed down at its lowest setting, and the safe sits so close under the bench that Ansel, at 1.93 m, cannot sit there with his knees under it."},
            {"id": "screw-marks", "title": "Fresh screwdriver marks", "kind": "forensic", "location_id": "assembly-safe",
             "event_ids": ["bell"], "constraint_ids": ["k5"],
             "description": "The safe's hinge screws were loosened with the workshop's only large screwdriver, which was still warm from use and lying on the assembly bench."},
            {"id": "safe", "title": "The open safe", "kind": "physical", "location_id": "assembly-safe",
             "event_ids": ["bell", "return"],
             "description": "The safe can only be worked from the assembly bench seat. Nobody left a bench, so whoever sat at the assembly bench took the movement."},
            {"id": "pawn-ticket", "title": "A pawn ticket", "kind": "document", "suspect_ids": ["cyrus"],
             "description": "Cyrus's pawn ticket for his own pocket watch, dated last week. It explains his debts, not the theft."},
            {"id": "rain", "title": "Wet footprints downstairs", "kind": "physical", "location_id": "counter",
             "event_ids": ["bell"],
             "description": "The customer who rang the bell left wet prints at the counter and never came upstairs."},
        ],
        "timeline": [
            {"id": "lunch", "time": "13:00", "sequence": 1, "title": "Benches signed for",
             "description": "After lunch each apprentice signs for a bench in the workshop log.", "location_id": "workshop"},
            {"id": "locked", "time": "15:00", "sequence": 2, "title": "The movement is locked away",
             "description": "Odile shows the finished movement to all four apprentices, then locks it in the assembly-bench safe.",
             "location_id": "assembly-safe", "suspect_ids": ["ansel", "bettina", "cyrus", "delia"]},
            {"id": "bell", "time": "15:30", "sequence": 3, "title": "The shop bell rings",
             "description": "Odile goes down to the front counter to serve a customer.", "location_id": "counter"},
            {"id": "return", "time": "15:40", "sequence": 4, "title": "Odile returns",
             "description": "The safe is open and empty. All four apprentices are still at their benches.",
             "location_id": "workshop"},
        ],
        "relationships": [
            {"a": "delia", "b": "bettina", "kind": "Rivals",
             "description": "Both hoped to take over the workshop one day; Odile has not said who will."},
            {"a": "ansel", "b": "cyrus", "kind": "Lodgers",
             "description": "Ansel and Cyrus share rooms above the pawnbroker's."},
        ],
        "questions": [
            {"category": "bench", "prompt": "Which bench was each apprentice at when the bell rang?"},
            {"category": "tool", "prompt": "Which tool was each apprentice holding?"},
        ],
        "culprit": {
            "category": "bench", "entity": "assembly", "question": "Who took the tourbillon movement?",
            "rule": "The safe can only be opened from the assembly bench seat, and nobody left a bench, so the apprentice at the assembly bench took it.",
        },
        "epilogue": (
            "Bettina Cole took the movement. Delia was signed in at the engraving bench. Cyrus held the tweezers, but "
            "the oiler was at the polishing bench and the screwdriver at the assembly bench, so Cyrus could only have "
            "been at the repair bench. Ansel is too tall for the assembly seat, so he was polishing with the oiler, "
            "which leaves Bettina at the assembly bench with the screwdriver she used on the safe's hinges. Her "
            "repair-bench alibi was Cyrus's place."
        ),
    },
)

# --------------------------------------------------------------------------
# 5. Lanterns over Lake Ondine: a strict launch order
# --------------------------------------------------------------------------

ONDINE = CaseContent(
    slug="lake-ondine-lanterns",
    title="Lanterns over Lake Ondine",
    summary="At a lantern festival, the charity box vanishes from the jetty between one launch and the next.",
    setting="Lakeside festival",
    difficulty="medium",
    puzzle_type="ordering",
    definition={
        "id": "lake-ondine-lanterns",
        "categories": [
            _cat("suspect", "Launcher", [("emeric", "Emeric Lund"), ("fenna", "Fenna Rowe"),
                                         ("gideon", "Gideon Pike"), ("hester", "Hester Vale")]),
            _cat("launch", "Launch", [("first", "1st launch"), ("second", "2nd launch"),
                                      ("third", "3rd launch"), ("fourth", "4th launch")], ordered=True),
            _cat("lantern", "Lantern", [("crane", "Crane lantern"), ("lotus", "Lotus lantern"),
                                        ("star", "Star lantern"), ("moon", "Moon lantern")]),
        ],
        "constraints": [
            {"id": "o1", "type": "offset", "a": "fenna", "b": "hester", "by": "launch", "offset": 1,
             "text": "Hester launched immediately after Fenna."},
            {"id": "o2", "type": "same", "a": "crane", "b": "fourth",
             "text": "The crane lantern went up last."},
            {"id": "o3", "type": "before", "a": "hester", "b": "gideon", "by": "launch",
             "text": "Hester launched before Gideon."},
            {"id": "o4", "type": "different", "a": "gideon", "b": "star",
             "text": "Gideon did not launch the star lantern."},
            {"id": "o8", "type": "same", "a": "lotus", "b": "first",
             "text": "The lotus lantern opened the ceremony."},
            {"id": "o9", "type": "before", "a": "gideon", "b": "emeric", "by": "launch",
             "text": "Gideon launched before Emeric."},
        ],
    },
    dossier={
        "premise": (
            "Every autumn the village of Ondine releases four great lanterns from the end of its jetty. Each launcher "
            "walks out alone, launches, and walks back. This year the box of donations sat at the end of the jetty "
            "for the blessing. It was there when the second launcher walked back, and gone before the fourth "
            "launcher walked out."
        ),
        "objectives": [
            "Work out the order in which the four launched.",
            "Work out which lantern each of them launched.",
            "Name the launcher who took the donations.",
        ],
        "setting": "The jetty at Lake Ondine, on the night of the autumn lantern festival.",
        "locations": [
            {"id": "jetty", "name": "The jetty", "description": "A long wooden jetty; only one person is allowed at the end at a time."},
            {"id": "shore", "name": "The shore", "description": "Where the crowd, the band, and the photographer stand."},
            {"id": "boathouse", "name": "The boathouse", "description": "Where the lanterns are prepared before the ceremony."},
        ],
        "suspects": [
            {"id": "emeric", "occupation": "Retired harbourmaster",
             "description": "Has launched a lantern every year for thirty years and complains about every change.",
             "attributes": [{"label": "Age", "value": "71"}],
             "alibi": "\"I always launch last. Thirty years, never once early.\""},
            {"id": "fenna", "occupation": "Schoolteacher",
             "description": "Organised this year's festival and counted the donations before the blessing.",
             "attributes": [{"label": "Age", "value": "34"}],
             "alibi": "\"I launched the lotus and came straight back to the band.\""},
            {"id": "gideon", "occupation": "Boatbuilder",
             "description": "Built the new jetty railings; his workshop is struggling for orders.",
             "attributes": [{"label": "Age", "value": "45"}],
             "alibi": "\"I launched the star lantern. The box was already gone when I got there.\""},
            {"id": "hester", "occupation": "Innkeeper",
             "description": "Runs the Ondine Arms and donated the lantern paper this year.",
             "attributes": [{"label": "Age", "value": "58"}],
             "alibi": "\"I went out after Fenna. The box was right there by the post.\""},
        ],
        "evidence": [
            {"id": "band", "title": "The bandleader's cue sheet", "kind": "document", "location_id": "shore",
             "suspect_ids": ["fenna", "hester"], "event_ids": ["launches"], "constraint_ids": ["o1"],
             "description": "The band plays one hymn per launcher. The sheet notes \"Fenna, then Hester straight after\" with no hymn between them."},
            {"id": "photo", "title": "The festival photograph", "kind": "record", "location_id": "shore",
             "event_ids": ["launches"], "constraint_ids": ["o2"],
             "description": "The photographer's last frame shows the crane lantern rising alone; no lantern followed it."},
            {"id": "ferry-log", "title": "The ferryman's note", "kind": "testimony", "location_id": "jetty",
             "suspect_ids": ["hester", "gideon"], "constraint_ids": ["o3"],
             "description": "\"Mrs Vale walked back past my boat before Mr Pike walked out. I'm sure of it; I tipped my cap to them both.\""},
            {"id": "paper", "title": "Lantern paper scraps", "kind": "physical", "location_id": "boathouse",
             "suspect_ids": ["gideon"], "constraint_ids": ["o4"],
             "description": "The boathouse sign-out list shows each lantern collected by its launcher. Gideon did not collect the star lantern."},
            {"id": "blessing", "title": "The blessing order", "kind": "document",
             "event_ids": ["blessing"], "constraint_ids": ["o8"],
             "description": "By custom the lotus lantern opens the ceremony; the order of service confirms it went first."},
            {"id": "railing", "title": "The jetty railing", "kind": "physical", "location_id": "jetty",
             "suspect_ids": ["gideon", "emeric"], "constraint_ids": ["o9"],
             "description": "Fresh varnish on the railing came off on Gideon's sleeve but not on Emeric's coat; the railing had dried by the time Emeric walked out, so Gideon went before him."},
            {"id": "empty-post", "title": "The empty post", "kind": "physical", "location_id": "jetty",
             "event_ids": ["second-return", "fourth-out"],
             "description": "The box was at the post when the second launcher walked back and gone before the fourth walked out. Only the third launcher was at the end of the jetty in between."},
            {"id": "ducks", "title": "Startled ducks", "kind": "testimony", "location_id": "shore",
             "description": "Several witnesses mention ducks taking off during the ceremony. Ducks do that."},
        ],
        "timeline": [
            {"id": "prep", "time": "19:30", "sequence": 1, "title": "Lanterns prepared",
             "description": "The four launchers collect their lanterns from the boathouse.", "location_id": "boathouse",
             "suspect_ids": ["emeric", "fenna", "gideon", "hester"]},
            {"id": "blessing", "time": "20:00", "sequence": 2, "title": "The blessing",
             "description": "The donations box is blessed and left at the post at the end of the jetty.", "location_id": "jetty"},
            {"id": "launches", "time": "20:10", "sequence": 3, "title": "Launches begin",
             "description": "Each launcher walks out alone, launches, and walks back. The order is part of the investigation.",
             "location_id": "jetty"},
            {"id": "second-return", "sequence": 4, "title": "The second launcher walks back",
             "description": "The box is still at the post.", "location_id": "jetty"},
            {"id": "fourth-out", "sequence": 5, "title": "The fourth launcher walks out",
             "description": "The box is gone.", "location_id": "jetty"},
            {"id": "alarm", "time": "20:45", "sequence": 6, "title": "The loss is noticed",
             "description": "Fenna goes to collect the box and finds the post bare."},
        ],
        "relationships": [
            {"a": "fenna", "b": "hester", "kind": "Committee",
             "description": "Fenna and Hester ran the festival committee together."},
            {"a": "gideon", "b": "emeric", "kind": "Dispute",
             "description": "Emeric publicly criticised Gideon's new jetty railings."},
        ],
        "questions": [
            {"category": "launch", "prompt": "In what order did the four launch?"},
            {"category": "lantern", "prompt": "Which lantern did each of them launch?"},
        ],
        "culprit": {
            "category": "launch", "entity": "third", "question": "Who took the donations?",
            "rule": "The box was there when the second launcher walked back and gone before the fourth walked out, so the third launcher took it.",
        },
        "epilogue": (
            "Gideon Pike took the donations. Hester followed Fenna immediately, Gideon came after Hester, and Emeric "
            "after Gideon, so the order was Fenna, Hester, Gideon, Emeric. The lotus opened the ceremony with Fenna, the "
            "crane rose last with Emeric, and since Gideon did not take the star lantern, he launched the moon and "
            "Hester the star. Gideon was alone at the end of the jetty between the second and fourth launches."
        ),
    },
)

# --------------------------------------------------------------------------
# 6. The Forged Folio: one false statement in a reading room
# --------------------------------------------------------------------------

FOLIO = CaseContent(
    slug="forged-folio",
    title="The Forged Folio",
    summary="A medieval page is swapped for a forgery in a silent reading room. One scholar's statement is false.",
    setting="University library",
    difficulty="hard",
    puzzle_type="truth",
    definition={
        "id": "forged-folio",
        "categories": [
            _cat("suspect", "Scholar", [("iris", "Dr Iris Achterberg"), ("jonas", "Jonas Mbeki"),
                                        ("kasimir", "Kasimir Lowe"), ("leonie", "Leonie Sato")]),
            _cat("desk", "Reading desk", [("north", "North desk"), ("south", "South desk"),
                                          ("east", "East desk"), ("west", "West desk")]),
            _cat("manuscript", "Manuscript", [("herbal", "The Herbal"), ("psalter", "The Psalter"),
                                              ("bestiary", "The Bestiary"), ("chronicle", "The Chronicle")]),
        ],
        "constraints": [
            {"id": "t1", "type": "truth_count", "min_true": 3, "max_true": 3,
             "text": "The camera review confirmed three of the four statements. Exactly one is false.",
             "statements": [
                 {"id": "s1", "speaker": "iris", "text": "I sat at the north desk.",
                  "claim": {"type": "same", "a": "iris", "b": "north"}},
                 {"id": "s2", "speaker": "jonas", "text": "I was at the west desk all afternoon.",
                  "claim": {"type": "same", "a": "jonas", "b": "west"}},
                 {"id": "s3", "speaker": "kasimir", "text": "Leonie had the west desk.",
                  "claim": {"type": "same", "a": "leonie", "b": "west"}},
                 {"id": "s4", "speaker": "leonie", "text": "Kasimir sat at the south desk.",
                  "claim": {"type": "same", "a": "kasimir", "b": "south"}},
             ]},
            {"id": "r1", "type": "same", "a": "bestiary", "b": "east",
             "text": "The Bestiary was delivered to the east desk."},
            {"id": "r2", "type": "same", "a": "kasimir", "b": "chronicle",
             "text": "Kasimir requested the Chronicle."},
            {"id": "r3", "type": "different", "a": "iris", "b": "psalter",
             "text": "Iris did not request the Psalter."},
            {"id": "r4", "type": "different", "a": "leonie", "b": "bestiary",
             "text": "Leonie never requested the Bestiary."},
        ],
    },
    dossier={
        "premise": (
            "In the Weller Reading Room each scholar sits at one of four desks and is brought one manuscript at a "
            "time. On Tuesday afternoon a conservator found that a leaf of the thirteenth-century Bestiary had been "
            "replaced with a skilful forgery. The leaf was intact at 14:00 and forged by 17:00, and the Bestiary "
            "never left the desk it was delivered to."
        ),
        "objectives": [
            "Work out which desk each scholar sat at.",
            "Work out which manuscript each scholar was reading.",
            "Name the scholar who swapped the leaf.",
        ],
        "setting": "The Weller Reading Room of a university library, on a quiet Tuesday afternoon.",
        "locations": [
            {"id": "reading-room", "name": "Weller Reading Room", "description": "Four desks, north, south, east and west, around a central catalogue table."},
            {"id": "issue-desk", "name": "Issue desk", "description": "Where manuscripts are requested by reader's card and delivered by a porter."},
            {"id": "conservation", "name": "Conservation studio", "description": "Where the forged leaf was discovered."},
        ],
        "suspects": [
            {"id": "iris", "occupation": "Professor of medieval botany",
             "description": "Exacting and well known; her grant depends on a forthcoming edition of the Herbal.",
             "attributes": [{"label": "Reader since", "value": "2004"}],
             "statement": "\"I sat at the north desk.\""},
            {"id": "jonas", "occupation": "Doctoral student",
             "description": "Writing a thesis on medieval animal imagery; skilled with inks and calligraphy.",
             "attributes": [{"label": "Reader since", "value": "2023"}],
             "statement": "\"I was at the west desk all afternoon.\""},
            {"id": "kasimir", "occupation": "Antiquarian bookseller",
             "description": "A visiting reader with a valuable private collection and a reputation for sharp deals.",
             "attributes": [{"label": "Reader since", "value": "2019"}],
             "statement": "\"Leonie had the west desk.\""},
            {"id": "leonie", "occupation": "Conservation intern",
             "description": "Spends her mornings in the conservation studio and her afternoons reading.",
             "attributes": [{"label": "Reader since", "value": "2025"}],
             "statement": "\"Kasimir sat at the south desk.\""},
        ],
        "evidence": [
            {"id": "statements", "title": "The four statements", "kind": "testimony", "location_id": "reading-room",
             "suspect_ids": ["iris", "jonas", "kasimir", "leonie"], "event_ids": ["interviews"], "constraint_ids": ["t1"],
             "description": "Each scholar made one statement. The security camera, which shows the desks but not faces, confirms three of them; exactly one is false."},
            {"id": "porter", "title": "The porter's delivery sheet", "kind": "record", "location_id": "issue-desk",
             "event_ids": ["deliveries"], "constraint_ids": ["r1"],
             "description": "\"14:05: Bestiary to the EAST desk.\" The porter delivers to desks, not to names."},
            {"id": "slip-k", "title": "Kasimir's request slip", "kind": "document", "location_id": "issue-desk",
             "suspect_ids": ["kasimir"], "constraint_ids": ["r2"],
             "description": "Kasimir's reader's card requested the Chronicle at 13:55."},
            {"id": "slip-i", "title": "Iris's request history", "kind": "record", "location_id": "issue-desk",
             "suspect_ids": ["iris"], "constraint_ids": ["r3"],
             "description": "Iris's card has never requested the Psalter; she calls it \"over-studied\"."},
            {"id": "slip-l", "title": "Leonie's request history", "kind": "record", "location_id": "issue-desk",
             "suspect_ids": ["leonie"], "constraint_ids": ["r4"],
             "description": "As an intern, Leonie's card is not cleared for the Bestiary and has never requested it."},
            {"id": "leaf", "title": "The forged leaf", "kind": "forensic", "location_id": "conservation",
             "event_ids": ["check", "discovery"],
             "description": "The forgery uses modern iron-gall ink, still slightly tacky. The swap was done at the desk where the Bestiary lay, by whoever was reading it."},
            {"id": "pencil", "title": "A pencil shaving", "kind": "physical", "location_id": "reading-room",
             "description": "Found under the catalogue table. Pencils are the only writing tools allowed in the room, so everyone had one."},
        ],
        "timeline": [
            {"id": "check", "time": "14:00", "sequence": 1, "title": "Morning condition check",
             "description": "The Bestiary is checked and every leaf is genuine.", "location_id": "conservation"},
            {"id": "deliveries", "time": "14:05", "sequence": 2, "title": "Manuscripts delivered",
             "description": "The porter delivers four manuscripts to four desks.", "location_id": "reading-room"},
            {"id": "closing", "time": "16:45", "sequence": 3, "title": "Manuscripts returned",
             "description": "All four manuscripts go back to the issue desk.", "location_id": "issue-desk"},
            {"id": "discovery", "time": "17:00", "sequence": 4, "title": "The forgery is found",
             "description": "A conservator notices the forged leaf.", "location_id": "conservation"},
            {"id": "interviews", "time": "17:30", "sequence": 5, "title": "Statements taken",
             "description": "The librarian takes one statement from each scholar."},
        ],
        "relationships": [
            {"a": "jonas", "b": "kasimir", "kind": "Customer",
             "description": "Jonas sold Kasimir some calligraphy last year."},
            {"a": "iris", "b": "leonie", "kind": "Supervisor",
             "description": "Iris supervises Leonie's internship."},
        ],
        "questions": [
            {"category": "desk", "prompt": "Which desk did each scholar sit at?"},
            {"category": "manuscript", "prompt": "Which manuscript was each scholar reading?"},
        ],
        "culprit": {
            "category": "manuscript", "entity": "bestiary", "question": "Who swapped the leaf?",
            "rule": "The Bestiary never left the desk it was delivered to, so the scholar reading it swapped the leaf.",
        },
        "epilogue": (
            "Jonas Mbeki swapped the leaf. Jonas and Kasimir both put someone at the west desk, so one of those two "
            "statements is the false one, and Iris's and Leonie's statements are true: Iris north, Kasimir south. The "
            "Bestiary went to the east desk, and Leonie never requested it, so Leonie was at the west desk and Jonas "
            "at the east desk with the Bestiary. His statement was the lie. Kasimir read the Chronicle, Iris the "
            "Herbal, and Leonie the Psalter."
        ),
    },
)

# --------------------------------------------------------------------------
# 7. The Night Train to Vellmar: compartments in a row
# --------------------------------------------------------------------------

VELLMAR = CaseContent(
    slug="night-train-vellmar",
    title="The Night Train to Vellmar",
    summary="Bearer bonds vanish from a locked mail van on a sleeper train. Four passengers, four compartments, one connecting door.",
    setting="Sleeper train",
    difficulty="medium",
    puzzle_type="ordering",
    definition={
        "id": "night-train-vellmar",
        "categories": [
            _cat("suspect", "Passenger", [("magnus", "Magnus Orr"), ("noor", "Noor Haddad"),
                                          ("oswin", "Oswin Tarrant"), ("petra", "Petra Vos")]),
            _cat("compartment", "Compartment", [("c1", "Compartment 1"), ("c2", "Compartment 2"),
                                                ("c3", "Compartment 3"), ("c4", "Compartment 4")], ordered=True),
            _cat("luggage", "Luggage", [("hatbox", "Hatbox"), ("trunk", "Steamer trunk"),
                                        ("valise", "Valise"), ("cello", "Cello case")]),
        ],
        "constraints": [
            {"id": "n1", "type": "before", "a": "noor", "b": "magnus", "by": "compartment",
             "text": "Noor's compartment is nearer the engine than Magnus's."},
            {"id": "n2", "type": "same", "a": "cello", "b": "c2",
             "text": "The cello case was in compartment 2."},
            {"id": "n3", "type": "adjacent", "a": "petra", "b": "magnus", "by": "compartment",
             "text": "Petra and Magnus had neighbouring compartments."},
            {"id": "n4", "type": "same", "a": "trunk", "b": "magnus",
             "text": "The steamer trunk belongs to Magnus."},
            {"id": "n6", "type": "different", "a": "petra", "b": "c4",
             "text": "Petra was not in compartment 4."},
            {"id": "n7", "type": "same", "a": "valise", "b": "c4",
             "text": "The valise was in compartment 4."},
        ],
    },
    dossier={
        "premise": (
            "The overnight sleeper to Vellmar carries one first-class coach of four compartments, numbered from the "
            "engine end, coupled to a locked mail van. A courier's envelope of bearer bonds was in the van at "
            "midnight and gone at the 03:00 inspection. The van's outer doors were sealed; the only other way in is "
            "the connecting door from the last compartment."
        ),
        "objectives": [
            "Work out which compartment each passenger had.",
            "Work out which piece of luggage belongs to each passenger.",
            "Name the passenger who took the bonds.",
        ],
        "setting": "The first-class coach of the night sleeper from Port Ambry to Vellmar.",
        "locations": [
            {"id": "coach", "name": "First-class coach", "description": "Four compartments in a row; compartment 1 is nearest the engine."},
            {"id": "mail-van", "name": "Mail van", "description": "Coupled behind compartment 4; reached only through compartment 4's connecting door."},
            {"id": "corridor", "name": "Corridor", "description": "Runs the length of the coach; the conductor walks it from the engine end."},
        ],
        "suspects": [
            {"id": "magnus", "occupation": "Shipping agent",
             "description": "Travels with a battered steamer trunk and a great deal of paperwork.",
             "attributes": [{"label": "Ticket", "value": "Port Ambry to Vellmar"}],
             "alibi": "\"I slept like a log in compartment 3.\""},
            {"id": "noor", "occupation": "Milliner",
             "description": "On her way to deliver a wedding hat; she never lets the hatbox out of her sight.",
             "attributes": [{"label": "Ticket", "value": "Port Ambry to Vellmar"}],
             "alibi": "\"I was in the first compartment, next to the engine noise.\""},
            {"id": "oswin", "occupation": "Bank clerk",
             "description": "Polite and forgettable; recently passed over for promotion at the bank that issued the bonds.",
             "attributes": [{"label": "Ticket", "value": "Port Ambry to Vellmar"}],
             "alibi": "\"I had compartment 2. I heard nothing at all.\""},
            {"id": "petra", "occupation": "Cellist",
             "description": "Touring with the Vellmar Philharmonic; she bought a ticket for her cello's own seat.",
             "attributes": [{"label": "Ticket", "value": "Port Ambry to Vellmar"}],
             "alibi": "\"I practised fingering exercises until one, then slept.\""},
        ],
        "evidence": [
            {"id": "tickets", "title": "The conductor's ticket round", "kind": "record", "location_id": "corridor",
             "suspect_ids": ["noor", "magnus"], "event_ids": ["tickets"], "constraint_ids": ["n1"],
             "description": "The conductor punches tickets walking from the engine end. Noor's ticket was punched before Magnus's."},
            {"id": "cello-seat", "title": "The cello's seat reservation", "kind": "document", "location_id": "coach",
             "constraint_ids": ["n2"],
             "description": "The cello case has its own reserved seat in compartment 2."},
            {"id": "wall", "title": "Through the wall", "kind": "testimony", "location_id": "coach",
             "suspect_ids": ["petra", "magnus"], "constraint_ids": ["n3"],
             "description": "Magnus complained that his neighbour's scales kept him awake; Petra was the only one practising, so their compartments share a wall."},
            {"id": "label", "title": "Shipping labels", "kind": "physical", "suspect_ids": ["magnus"],
             "constraint_ids": ["n4"],
             "description": "The steamer trunk is plastered with labels from Magnus's company."},
            {"id": "booking", "title": "The booking office ledger", "kind": "record", "suspect_ids": ["petra"],
             "constraint_ids": ["n6"],
             "description": "Petra asked to be as far as possible from the mail van's rattle, and was not given compartment 4."},
            {"id": "van-door", "title": "Scrape marks by the van door", "kind": "forensic", "location_id": "mail-van",
             "event_ids": ["inspection"], "constraint_ids": ["n7"],
             "description": "Brass corner-guards left fresh scrapes on compartment 4's connecting door. Only the valise has brass corners, so it was in compartment 4."},
            {"id": "envelope", "title": "The empty envelope", "kind": "physical", "location_id": "mail-van",
             "event_ids": ["midnight", "inspection"],
             "description": "The courier's envelope was cut open inside the van. With the outer doors sealed, the thief came through compartment 4."},
            {"id": "timetable", "title": "A late timetable", "kind": "document",
             "description": "The train ran twenty minutes late all night. Interesting to the passengers; irrelevant to the theft."},
        ],
        "timeline": [
            {"id": "departure", "time": "22:30", "sequence": 1, "title": "Departure from Port Ambry",
             "description": "All four passengers board.", "location_id": "coach",
             "suspect_ids": ["magnus", "noor", "oswin", "petra"]},
            {"id": "tickets", "time": "23:00", "sequence": 2, "title": "Tickets checked",
             "description": "The conductor walks the corridor from the engine end.", "location_id": "corridor"},
            {"id": "midnight", "time": "00:00", "sequence": 3, "title": "Mail van checked",
             "description": "The guard sees the courier's envelope sealed in the van.", "location_id": "mail-van"},
            {"id": "theft", "title": "The bonds are taken",
             "description": "Sometime between midnight and 03:00. Nobody saw it.", "location_id": "mail-van", "certainty": "unknown"},
            {"id": "inspection", "time": "03:00", "sequence": 5, "title": "Inspection",
             "description": "The envelope is found cut open and empty.", "location_id": "mail-van"},
        ],
        "relationships": [
            {"a": "oswin", "b": "magnus", "kind": "Business",
             "description": "Oswin's bank handles Magnus's shipping payments."},
            {"a": "noor", "b": "petra", "kind": "Strangers",
             "description": "They met for the first time on the platform and shared a cup of tea."},
        ],
        "questions": [
            {"category": "compartment", "prompt": "Which compartment did each passenger have?"},
            {"category": "luggage", "prompt": "Which luggage belongs to each passenger?"},
        ],
        "culprit": {
            "category": "compartment", "entity": "c4", "question": "Who took the bearer bonds?",
            "rule": "The van's outer doors were sealed, so the thief came through the connecting door from compartment 4: its passenger took the bonds.",
        },
        "epilogue": (
            "Oswin Tarrant took the bonds. The valise was in compartment 4, and Magnus owns the trunk, so Magnus was "
            "not there; the cello's seat was in compartment 2, and Noor's ticket was punched before his, so Magnus "
            "had compartment 3. Petra shared a wall with him and was not in compartment 4, so she had compartment 2 "
            "with her cello. Noor had compartment 1 and her hatbox, leaving Oswin in compartment 4 with the valise "
            "whose brass corners scraped the connecting door. His compartment-2 alibi was Petra's."
        ),
    },
)

# --------------------------------------------------------------------------
# 8. The Glasshouse Sabotage: two true statements, two lies
# --------------------------------------------------------------------------

GLASSHOUSE = CaseContent(
    slug="glasshouse-sabotage",
    title="The Glasshouse Sabotage",
    summary="Someone switches off the orchid house heater on the coldest night of the year. Half of what the gardeners say is false.",
    setting="Botanic garden",
    difficulty="hard",
    puzzle_type="truth",
    definition={
        "id": "glasshouse-sabotage",
        "categories": [
            _cat("suspect", "Gardener", [("rosalind", "Rosalind Achebe"), ("silas", "Silas Grey"),
                                         ("thea", "Thea Novak"), ("umar", "Umar Siddiqui")]),
            _cat("house", "Glasshouse at 23:00", [("orchid", "Orchid house"), ("palm", "Palm house"),
                                                  ("fern", "Fern house"), ("cactus", "Cactus house")]),
            _cat("torch", "Light carried", [("red", "Red-filter torch"), ("white", "White torch"),
                                            ("head", "Head torch"), ("lantern", "Storm lantern")]),
        ],
        "constraints": [
            {"id": "t1", "type": "truth_count", "min_true": 2, "max_true": 2,
             "text": "Exactly two of the four statements are true.",
             "statements": [
                 {"id": "s1", "speaker": "rosalind", "text": "Silas was in the fern house.",
                  "claim": {"type": "same", "a": "silas", "b": "fern"}},
                 {"id": "s2", "speaker": "silas", "text": "Thea was in the orchid house.",
                  "claim": {"type": "same", "a": "thea", "b": "orchid"}},
                 {"id": "s3", "speaker": "thea", "text": "Umar was in the fern house.",
                  "claim": {"type": "same", "a": "umar", "b": "fern"}},
                 {"id": "s4", "speaker": "umar", "text": "Rosalind was in the palm house.",
                  "claim": {"type": "same", "a": "rosalind", "b": "palm"}},
             ]},
            {"id": "g1", "type": "claim",
             "claim": {"type": "or", "claims": [{"type": "same", "a": "silas", "b": "orchid"},
                                                {"type": "same", "a": "thea", "b": "orchid"}]},
             "text": "Only Silas and Thea hold keys to the orchid house, so one of them was inside."},
            {"id": "g2", "type": "same", "a": "red", "b": "cactus",
             "text": "The red-filter torch was used in the cactus house."},
            {"id": "g3", "type": "same", "a": "head", "b": "orchid",
             "text": "A head torch was worn in the orchid house."},
            {"id": "g6", "type": "different", "a": "thea", "b": "head",
             "text": "Thea did not wear the head torch."},
            {"id": "g4", "type": "different", "a": "rosalind", "b": "white",
             "text": "Rosalind did not carry the white torch."},
        ],
    },
    dossier={
        "premise": (
            "On the coldest night of the winter, the four night gardeners at Kelmscott Botanic Garden each checked one "
            "glasshouse at 23:00. By dawn the orchid house had dropped to two degrees and a collection of rare "
            "slipper orchids was dying. The heater's master switch is inside the orchid house and had been turned "
            "off by hand at 23:00. Each gardener has made one statement; exactly two of them are true."
        ),
        "objectives": [
            "Work out which glasshouse each gardener was in at 23:00.",
            "Work out which light each gardener carried.",
            "Name the gardener who switched off the heater.",
        ],
        "setting": "The Victorian glasshouses of Kelmscott Botanic Garden, on a freezing January night.",
        "locations": [
            {"id": "orchid", "name": "Orchid house", "description": "Kept at 18 degrees; the heater's master switch is by the door. Locked; two keys exist."},
            {"id": "palm", "name": "Palm house", "description": "The tallest glasshouse, with a gallery walkway."},
            {"id": "fern", "name": "Fern house", "description": "Damp and dim; misting jets run all night."},
            {"id": "cactus", "name": "Cactus house", "description": "Dry and bright, with a large south window."},
        ],
        "suspects": [
            {"id": "rosalind", "occupation": "Head of night staff",
             "description": "Organises the rota; her budget request for new heaters was turned down.",
             "attributes": [{"label": "Keys held", "value": "Palm, fern, cactus"}],
             "statement": "\"Silas was in the fern house.\""},
            {"id": "silas", "occupation": "Orchid specialist",
             "description": "Bred half of the orchid collection himself and was furious when the garden sold his best plants.",
             "attributes": [{"label": "Keys held", "value": "Orchid, palm"}],
             "statement": "\"Thea was in the orchid house.\""},
            {"id": "thea", "occupation": "Senior gardener",
             "description": "Twenty years at Kelmscott; wears thick glasses for night work.",
             "attributes": [{"label": "Keys held", "value": "Orchid, cactus, fern"}],
             "statement": "\"Umar was in the fern house.\""},
            {"id": "umar", "occupation": "Trainee gardener",
             "description": "Three months into his traineeship; keeps a careful notebook of every round.",
             "attributes": [{"label": "Keys held", "value": "Fern, palm"}],
             "statement": "\"Rosalind was in the palm house.\""},
        ],
        "evidence": [
            {"id": "statements", "title": "The four statements", "kind": "testimony",
             "suspect_ids": ["rosalind", "silas", "thea", "umar"], "event_ids": ["interviews"], "constraint_ids": ["t1"],
             "description": "One statement from each gardener. The night camera on the central path confirms that exactly two of them are true."},
            {"id": "keys", "title": "The key register", "kind": "record", "location_id": "orchid",
             "suspect_ids": ["silas", "thea"], "constraint_ids": ["g1"],
             "description": "Only two orchid-house keys exist, held by Silas and Thea. The door was locked from inside, so one of them was in there at 23:00."},
            {"id": "red-light", "title": "Red light in the cactus house", "kind": "record", "location_id": "cactus",
             "event_ids": ["round"], "constraint_ids": ["g2"],
             "description": "A passing taxi driver saw a dim red light moving behind the cactus house's south window at 23:00."},
            {"id": "strap-mark", "title": "A head-torch strap mark", "kind": "forensic", "location_id": "orchid",
             "event_ids": ["round"], "constraint_ids": ["g3"],
             "description": "Condensation on the orchid house door shows the mark of a head-torch strap brushed against it at head height."},
            {"id": "glasses", "title": "Thea's glasses", "kind": "physical", "suspect_ids": ["thea"],
             "constraint_ids": ["g6"],
             "description": "Thea's thick glasses fog under a head-torch strap; she has never been able to wear one."},
            {"id": "torch-log", "title": "The equipment cupboard log", "kind": "document",
             "suspect_ids": ["rosalind"], "constraint_ids": ["g4"],
             "description": "Rosalind signed out a light at 22:45, but not the white torch, which was signed out by someone else."},
            {"id": "switch", "title": "The heater switch", "kind": "physical", "location_id": "orchid",
             "event_ids": ["round", "dawn"],
             "description": "Switched off by hand at 23:00, from inside the locked orchid house. Whoever was in the orchid house at 23:00 did it."},
            {"id": "frost", "title": "Frost on the palm house", "kind": "physical", "location_id": "palm",
             "description": "Every glasshouse roof was white with frost by dawn; only the orchid house lost its heat."},
        ],
        "timeline": [
            {"id": "lights", "time": "22:45", "sequence": 1, "title": "Lights signed out",
             "description": "Each gardener signs out a torch or lantern from the equipment cupboard.",
             "suspect_ids": ["rosalind", "silas", "thea", "umar"]},
            {"id": "round", "time": "23:00", "sequence": 2, "title": "The 23:00 round",
             "description": "Each gardener checks a different glasshouse. The heater is switched off.", "location_id": "orchid"},
            {"id": "dawn", "time": "06:30", "sequence": 3, "title": "Dawn check",
             "description": "The orchid house is at two degrees; the orchids are dying.", "location_id": "orchid"},
            {"id": "interviews", "time": "08:00", "sequence": 4, "title": "Statements taken",
             "description": "The curator takes one statement from each gardener."},
        ],
        "relationships": [
            {"a": "silas", "b": "rosalind", "kind": "Grievance",
             "description": "Silas blames Rosalind for not defending the orchid budget."},
            {"a": "thea", "b": "umar", "kind": "Mentor",
             "description": "Thea is training Umar."},
        ],
        "questions": [
            {"category": "house", "prompt": "Which glasshouse was each gardener in at 23:00?"},
            {"category": "torch", "prompt": "Which light did each gardener carry?"},
        ],
        "culprit": {
            "category": "house", "entity": "orchid", "question": "Who switched off the orchid house heater?",
            "rule": "The heater was switched off by hand from inside the locked orchid house at 23:00, so whoever was there did it.",
        },
        "epilogue": (
            "Silas Grey switched off the heater. A head torch was worn in the orchid house, and Thea cannot wear one, "
            "so the key-holder inside was Silas. That makes Rosalind's statement (Silas in the fern house) and Silas's "
            "own (Thea in the orchid house) false, so the other two are the true ones: Umar was in the fern house and "
            "Rosalind in the palm house, leaving Thea in the cactus house with the red-filter torch. Silas wore the "
            "head torch; Rosalind did not take the white torch, so she had the storm lantern and Umar the white torch."
        ),
    },
)

DETECTIVE_CASES: tuple[CaseContent, ...] = (WEXCOMBE, MARLOW, HALVARD, CLOCKMAKER, ONDINE, FOLIO, VELLMAR, GLASSHOUSE)
