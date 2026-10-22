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

DETECTIVE_CASES: tuple[CaseContent, ...] = (WEXCOMBE, MARLOW, HALVARD)
