"""The stage manager of the stickman studio: what is in the hand, where a shot happens, and the moment each movement
lands, so the picture, the drawn effect and the sound all agree (owner, 24 Nov: [request]).



Pure Python (no numpy): the studio, the renderer and the tests all import it.

- held(): the object the sentence puts in the hand, as one of the rig's drawn props, kept from the shot that picks it up
  until the one that puts it down (the 24 Nov mall video carried "curtains the" as a white speck and buckets as nothing).
- places(): a sentence that names a place happens there; a shot the writer left without a known place stays where the
  last one was (the mall video put 46 of 66 shots in the first place because unknown names fell back to it).
- travel(): "you drag the curtains back to the food court" becomes two shots, leaving one place and arriving in the other.
- beats(): the moments a movement makes contact (the grab, the latch, each footstep, each knock) with the drawn mark and
  the sound that go with them; the renderer draws the marks, the mixer plays the sounds at the same frames."""
import math
import re

import stickman_rig as rig

# ------------------------------------------------------------------ objects

# noun pattern -> (drawn prop, material). The first match in the sentence after the verb wins.
OBJECTS = (
    # 25 Nov: the new drawn props first, so that on a tie ("bags of sand", "fishing pole") the closer name wins
    (r'sand ?bags?|bags? of sand', 'sandbag', 'cloth'),
    (r'suitcases?|luggage|briefcases?|carry[- ]ons?', 'suitcase', 'plastic'),
    (r'tool ?box(es)?|tool ?kits?|(?:maintenance|repair) kits?|tool ?chests?', 'toolbox', 'metal'),
    (r'(?:wooden |wood )?wedges?', 'wedge', 'wood'),
    (r'first[- ]aid kits?|first[- ]aid box(es)?|med ?kits?|medical kits?', 'first_aid', 'plastic'),
    (r'watering cans?', 'watering_can', 'metal'),
    (r'gifts?|birthday presents?|wrapped presents?|gift box(es)?', 'gift', 'paper'),
    (r'tires?|tyres?|spare wheels?', 'tire', 'plastic'),
    (r'barrels?|oil drums?|water butts?', 'barrel', 'wood'),
    (r'fish ?bowls?|goldfish bowls?|aquariums?|fish tanks?', 'fishbowl', 'glass'),
    (r'potted plants?|pot plants?|house ?plants?|flower ?pots?|cact(us|i)|ferns?', 'plant', 'plastic'),
    (r'tvs?|televisions?|tv sets?|monitors?|computer screens?', 'tv', 'plastic'),
    (r'logs?|firewood|tree trunks?', 'log', 'wood'),
    (r'surf ?boards?|boogie boards?|snow ?boards?|skate ?boards?', 'surfboard', 'plastic'),
    (r'guitars?|ukuleles?|banjos?', 'guitar', 'wood'),
    (r'drums?|bongos?|drum kits?', 'drum', 'wood'),
    (r'coolers?|cool ?box(es)?|ice ?chests?|ice ?box(es)?', 'cooler', 'plastic'),
    (r'(birthday |wedding )?cakes?|cupcakes?|pies?', 'cake', 'paper'),
    (r'knife|knives|blades?|cleavers?|daggers?|pocket ?knives|pocket ?knife', 'knife', 'metal'),
    (r'spatulas?|fish slices?', 'spatula', 'metal'),
    (r'spoons?|ladles?|forks?|teaspoons?', 'spoon', 'metal'),
    (r'frying pans?|skillets?|griddles?', 'frying_pan', 'metal'),
    (r'pens?|pencils?|markers?|crayons?|felt[- ]tips?|chalk', 'pen', 'plastic'),
    (r'cameras?|camcorders?', 'camera', 'plastic'),
    (r'binoculars|field glasses|spyglass(es)?', 'binoculars', 'metal'),
    (r'magnifying glass(es)?|magnifiers?|loupes?', 'magnifier', 'glass'),
    (r'compass(es)?', 'compass', 'metal'),
    (r'remotes?|remote controls?|tv remotes?', 'remote', 'plastic'),
    (r'controllers?|gamepads?|joysticks?|game pads?', 'controller', 'plastic'),
    (r'microphones?|mics?', 'microphone', 'metal'),
    (r'megaphones?|bullhorns?|loudhailers?|loud hailers?', 'megaphone', 'plastic'),
    (r'whistles?', 'whistle', 'metal'),
    (r'hand ?bells?|bells?', 'bell', 'metal'),
    (r'drumsticks?', 'drumsticks', 'wood'),
    (r'fishing rods?|fishing poles?|rods? and reels?', 'fishing_rod', 'wood'),
    (r'butterfly nets?|fishing nets?|landing nets?|nets?', 'net', 'cloth'),
    (r'shovels?|spades?|snow shovels?', 'shovel', 'metal'),
    (r'rakes?|hoes?', 'rake', 'wood'),
    (r'pick ?axes?|pickaxes?|mattocks?', 'pickaxe', 'metal'),
    (r'axes?|hatchets?', 'axe', 'metal'),
    (r'hacksaws?|handsaws?|chainsaws?|(?<=the )saws?|(?<=a )saw|(?<=your )saw', 'saw', 'metal'),
    (r'paint ?brush(es)?|paintbrush(es)?', 'paintbrush', 'wood'),
    (r'paint rollers?|rollers?', 'roller', 'plastic'),
    (r'screwdrivers?', 'screwdriver', 'metal'),
    (r'swords?|sabres?|sabers?|katanas?|cutlass(es)?', 'sword', 'metal'),
    (r'shields?', 'shield', 'metal'),
    (r'magic wands?|wands?', 'wand', 'wood'),
    (r'balloons?', 'balloon', 'plastic'),
    (r'flowers?|roses?|bouquets?|tulips?|daisies|daisy|sunflowers?', 'flower', 'cloth'),
    (r'ice[- ]creams?|ice[- ]cream cones?|popsicles?|ice lollies|ice lolly', 'ice_cream', 'paper'),
    (r'troph(y|ies)|medals?', 'trophy', 'metal'),
    (r'clipboards?', 'clipboard', 'paper'),
    (r'syringes?|needles?|injections?|vaccines?', 'syringe', 'plastic'),
    (r'teddy bears?|teddies|teddy|stuffed (animals?|toys?)|plush(ies| toys?)', 'teddy', 'cloth'),
    (r'(foot|basket|soccer|tennis|beach|bowling|rubber) ?balls?|balls?', 'ball', 'plastic'),
    (r'rackets?|racquets?', 'racket', 'plastic'),
    (r'candles?|candlesticks?|tea ?lights?', 'candle', 'plastic'),
    (r'envelopes?', 'envelope', 'paper'),
    (r'newspapers?|magazines?|comics?', 'newspaper', 'paper'),
    (r'spray ?cans?|spray paint|aerosols?|spray bottles?', 'spray_can', 'metal'),
    (r'plungers?', 'plunger', 'plastic'),
    (r'toilet (paper|rolls?)|loo rolls?|rolls? of toilet paper', 'toilet_paper', 'paper'),
    (r'flags?|pennants?', 'flag', 'cloth'),
    (r'matchsticks?|matches|lighters?|(?<=a )match', 'match', 'plastic'),
    (r'paddles?|oars?', 'paddle', 'wood'),
    (r'wallets?|purses?', 'wallet', 'cloth'),
    (r'tablets?|ipads?', 'tablet', 'plastic'),
    (r'bananas?', 'banana', 'paper'),
    (r'(?:aluminium |aluminum |tin )?foil|sheets? of (?:foil|paper|cardboard|card)|paper towels?', 'paper', 'paper'),     # 26 Nov: foil was drawn as a blanket
    (r'curtains?|blankets?|table ?cloths?|towels?|bed ?sheets?|(?<!metal )(?<!steel )(?<!baking )sheets?|tarps?|tarpaulins?|clothes|cloths?|coats?|jackets?|rugs?|duvets?|quilts?|sleeping bags?|drapes?|fabric|banners?', 'blanket', 'cloth'),
    (r'pillows?|cushions?|mattress(es)?|sofa cushions?', 'pillow', 'cloth'),
    (r'water bottles|bottles of water|six[- ]packs?|bottles', 'bottles', 'glass'),
    # 25 Nov Fire Station: an oxygen tank was drawn as a water jug, a bottle jack as a glass bottle, "toward your chest" as a box
    (r'(?:oxygen|gas|propane|scuba|air|helium|co2) (?:tanks?|cylinders?|bottles?)', 'extinguisher', 'metal'),
    (r'(?:bottle|hydraulic|car|floor|scissor) jacks?', 'wrench', 'metal'),
    (r'jugs?|canisters?|jerry ?cans?|gallons?|water cooler bottles?|kegs?|tanks?', 'jug', 'plastic'),
    (r'buckets?|pails?|popcorn buckets?', 'bucket', 'metal'),
    (r'trays?|baking sheets?|plates?|lids?', 'tray', 'metal'),
    (r'ladders?|step ?ladders?|pool ladders?', 'ladder', 'metal'),
    (r'brooms?|broomsticks?|mops?|stiff brush(es)?|brush(es)?', 'broom', 'wood'),
    (r'planks?|boards?|poles?|pipes?|rods?|metal bars?|iron bars?|sticks?|wooden beams?|steel beams?|shelf boards?', 'plank', 'wood'),
    (r'stock ?pots?|pots?|kettles?|saucepans?|pans?|basins?|woks?|cauldrons?', 'pot', 'metal'),
    (r'ice blocks?|blocks? of ice|bags? of ice|ice packs?|ice cubes?', 'ice', 'glass'),
    (r'bolt cutters|cutters|shears|scissors|wire cutters', 'cutters', 'metal'),
    (r'key ?cards?|id badges?|badges?|access cards?', 'card', 'plastic'),
    (r'fire hoses?|garden hoses?|hoses?|hose reels?', 'hose', 'plastic'),
    (r'(?<!apartment )(?<!city )(?<!office )(?<!cell )(?<!engine )(?<!ice )(?<!tower )(?<!mental )(?<!road)(?<!road )(?<!writer.s )blocks?\b(?! of flats)|bricks?|cinder ?blocks?', 'box', 'wood'),   # 28 Nov: "a solid wooden block" was nothing in the hands
    (r'crates?|cartons?|cardboard box(es)?|boxes|box|(?<!your )(?<!his )(?<!her )(?<!my )chests?|cases?|packages?|parcels?', 'box', 'paper'),
    (r'chairs?|stools?', 'chair', 'wood'),
    (r'bread bags?|bags? of \w+|bags?|sacks?|backpacks?|bin bags?|trash bags?|duffel bags?', 'bag', 'cloth'),
    (r'baskets?', 'basket', 'wood'),
    (r'bottle(?! jacks?)|flask|jar', 'bottle', 'glass'),
    # 25 Nov Fire Station: "You can't see your hands" put a tin can in his hand; a can is "a/the/two... can" or "cans"
    (r"cans|(?:(?<=a )|(?<=the )|(?<=one )|(?<=two )|(?<=tin )|(?<=soda )|(?<=food )|(?<=empty )|(?<=old )|(?<=paint )|(?<=metal ))can(?!['’]t)|tins?", 'can', 'metal'),
    (r'cups?|mugs?|glasses of', 'cup', 'plastic'),
    (r'radios?|walkie[- ]talkies?|transmitters?|receivers?', 'radio', 'plastic'),
    (r'flashlights?|penlights?|pen lights?|torches?|lamps?|headlamps?', 'flashlight', 'metal'),
    (r'lanterns?', 'lantern', 'metal'),
    (r'keys?', 'key', 'metal'),
    (r'phones?', 'phone', 'plastic'),
    (r'ropes?|cables?|cords?|chains?|wires?|extension leads?', 'rope', 'cloth'),
    (r'tape|duct tape', 'tape', 'plastic'),
    (r'wrench(es)?|spanners?|pliers|nozzles?|brass nozzles?', 'wrench', 'metal'),
    (r'hammers?|mallets?', 'hammer', 'metal'),
    (r'crowbars?|pry bars?', 'crowbar', 'metal'),
    (r'fire extinguishers?|extinguishers?', 'extinguisher', 'metal'),
    (r'maps?|notes?|papers?|lists?|notebooks?|letters?|signs?|posters?|cardboard', 'paper', 'paper'),
    (r'books?|manuals?', 'book', 'paper'),
    (r'snacks?|food|bread|sandwich(es)?|apples?|chips|popcorn|crackers|cereal|candy|chocolate|bars of', 'food', 'paper'),
    (r'carts?|trolleys?|luggage trolleys?|luggage carts?|baggage carts?|shopping carts?|shopping trolleys?', 'cart', 'metal'),
)
GRIP = dict(blanket='two', pillow='two', bottles='two', box='two', tray='two', plank='long', chair='two', basket='two', laptop='two',
            bucket='hang', jug='hang', bag='hang', lantern='hang', extinguisher='hang', cart='push', ladder='long', pot='two', ice='two')
GRIP.update({k: ('long' if k in rig.LONG else 'hang' if k in rig.HANG else 'two') for k in rig.MORE_BIG})
GRIP.update(controller='two', tablet='two', newspaper='two')
TAKE = re.compile(r"\b(grab\w*|hold\w*|pick\w* up|picks? up|take\w*|took|carr(y|ies|ied|ying)|fill\w*|drag\w*|stack\w*|lift\w*|haul\w*|"
                  r"wrap\w*|collect\w*|gather\w*|bring\w*|brought|fetch\w*|load\w*|move\w*|pull\w* (out|down|off)|tear\w* (down|off)|"
                  r"rip\w* (down|off)|scoop\w*|find\w*|found|unhook\w*|unscrew\w*|use\w*|hand\w*|lug\w*|heave\w*|tow(?!ards?\b)\w*|roll\w*)\b", re.I)
DROP = re.compile(r"\b(put\w*|set\w* (it|them|down)|sets?|plac\w*|drop\w*|lay\w*|lean\w* (?:it|them|the|a|an)\b|stack\w*|pile\w*|hang\w*|hung|leav\w*|left|"
                  r"wedg\w*|jam\w*|stuff\w*|spread\w*|wrap\w* (?:\w+ ){0,3}?(?:around|over|across) (?:the|a|an)\b|drap\w*|line\w*|empt(?:y|ies|ied) (?:it|them|the|out)|tip\w*|pour\w*|unload\w*|toss\w*|throw\w*|threw)\b", re.I)
DROP = re.compile(DROP.pattern.replace('|tip\\w*|', '|tip(?:s|ped|ping)? (?:it|them|the|over|out)|'), re.I)   # "the nozzle tip" drops nothing
HANDS_ON = ('carry', 'pick_up', 'put_down', 'lift', 'pull', 'push', 'hold', 'present', 'throw', 'drink', 'eat', 'reach', 'crank')
TRAVEL = rig.TRAVEL


PLACE_NOUNS = re.compile(r"\b(fuse ?box(?:es)?|breaker box|power box|electric(?:al)? box|junction box|post ?box|letter ?box|mail ?box|call box|phone box|signal box|food court|food hall|food aisle|bread aisle|water park|water tower|bag check|box office|card reader|key ?card reader|map room|paper mill|lamp ?posts?|street ?lamps?|lamp light|tank top|heat lamp|projector lamp)\b", re.I)


# 26 Nov train long: "You reach into your heavy jacket" carried a blanket, "You are the shield" walked with a shield, the
# loose metal plate of a luggage rack was a serving tray
WORN = re.compile(r"\b(?:your|his|her|their|my)\s+(?:[\w-]+\s+){0,2}?(?:jackets?|coats?|hoodies?|sweaters?|jumpers?|vests?|pockets?|sleeves?|"
                  r"tool ?belts?|belts?|shirts?|trousers|jeans|uniforms?|gloves?|boots?|hats?|caps?|scarf|scarves)\b|\byou(?:'re| are) (?:the|a|an|my|their) \w+", re.I)
NOT_THIS = dict(tray=r"\b(metal|steel|iron|loose|screws?|bolts?|frame|mount\w*|armou?r|license|licence|number|name|brass|hot)\s+plates?\b|\bplates?\s+(?:is|are)\s+(?:loose|bolted|screwed|rattl\w*|bang\w*|shak\w*|vibrat\w*)|\b(?:frame|screws?|bolts?|rack|hinges?|rivets?)\b")


def object_in(text):
    """(prop, material, the noun as said) of the first known object the sentence names after a hand verb, else the first
    one it names at all, else None."""
    text = WORN.sub(' ', PLACE_NOUNS.sub(' ', str(text or '')))
    text = re.sub(r'\byou (?:carefully |slowly )?wedge\b', 'you put', text, flags=re.I)
    verb = TAKE.search(text) or DROP.search(text)
    tail = text[verb.end():] if verb else ''
    for part in ((tail, text) if tail else (text,)):
        best = None
        for pattern, prop, material in OBJECTS:
            m = re.search(r'\b(' + pattern + r')\b', part, re.I)
            if m and prop in NOT_THIS and re.search(NOT_THIS[prop], part, re.I) and not re.search(r'\b(food|dinner|lunch|snacks?|meal|cookies?|cake)\b', part, re.I):
                continue
            if m and (best is None or m.start() < best[0] or (m.start() == best[0] and len(m.group(1)) > len(best[3]))):
                best = (m.start(), prop, material, m.group(1).lower())
        if best:
            return best[1:]
    return None


def material_of(prop):
    for _, p, material in OBJECTS:
        if p == prop:
            return material
    return 'plastic'


PLACE_IT = re.compile(r"\b(stack|pile|place|put|set|lay|line|stand)\w*\b[^.]*\b(under|on|onto|in|into|against|along|beside|next to|around|behind|by)\b", re.I)
CARRIES = ('pick_up', 'put_down', 'lift', 'carry', 'hold', 'throw', 'present')
PRONOUN = re.compile(r"\b(it|them|they|those|these)\b", re.I)
CONTENTS = dict(bottle=r'\b(water|drink|juice|soda)\b', bottles=r'\b(water|drinks?)\b', cup=r'\b(coffee|tea|water|drink)\b', jug=r'\b(water|fuel|gas)\b',
                bucket=r'\b(water|popcorn)\b', food=r'\b(snack|bite|meal)\b')
TOOLS = ('flashlight', 'torch', 'lantern', 'phone', 'wrench', 'hammer', 'crowbar', 'radio', 'key', 'bat', 'extinguisher', 'broom', 'cutters', 'card', 'hose')
IN_HAND = re.compile(r"\b((in|into) your (hands?|arms|grip|fist|palm)|you (hold|grip|clutch)|you are holding|you're holding|still holding|tight grip)\b", re.I)
SHINING = re.compile(r"\b(light|beam|glow|ray)s? (shines?|shone|cuts?|sweeps?|falls?|hits?|leads?|points?|shows?|fills?|spreads?|reaches?|lights? up)|\bshin(e|es|ing)\b|\bshone\b|\bbright light|circle of light|pool of light|follow(s)? the (light|beam)|the (light|beam) (leads|shows|cuts|moves)", re.I)
DIMS = re.compile(r"\b(dies|died|dead|goes out|went out|no light|turns? off|switch\w* off|flickers? out)\b", re.I)
LIGHT_WORDS = re.compile(r"\b(light|lights|beam|shine\w*|shone|glow\w*|blink\w*|flash\w*|bright|illuminat\w*|lit)\b", re.I)


def uses(say, found):
    """True when a "you" verb in the sentence acts with the object ("You swing the brass nozzle", "you hit it with the
    wrench"), not on a thing of the place ("you point at the lamp")."""
    for act, rest, negated in you_verbs(say):
        if negated or act == 'state':
            continue
        head = re.split(r"\b(at|toward|towards|to|into|onto)\b", rest, 1, flags=re.I)[0]
        tool = re.search(r"\bwith (?:the|a|an|your|his|her)?\s*(.{0,40})", rest, re.I)
        for part in ((head,) if act in ('swing', 'knock', 'throw', 'crank') else ()) + ((tool.group(1),) if tool else ()):
            got = object_in(part)
            if got and got[0] == found[0]:
                return True
    return False


def names_prop(say, prop):
    """True when the sentence names an object drawn as this prop."""
    say = WORN.sub(' ', PLACE_NOUNS.sub(' ', say or ''))
    if prop in NOT_THIS and re.search(NOT_THIS[prop], say, re.I):
        return False                     # the loose metal plate of the rack is no serving tray
    return any(p == prop and re.search(r'\b(' + pattern + r')\b', say, re.I) for pattern, p, _ in OBJECTS) or re.search(r'\b' + prop + r's?\b', say, re.I) is not None


def rig_action(actor, action_of):
    return action_of(actor.get('action')) if action_of else actor.get('action')


def held(shots, action_of=None):
    """Put the object each sentence handles into the main character's hands, and keep it there while he walks it to
    where it goes. A shot that picks up starts with the object on the floor (state 'pick'); one that puts it down ends
    with it there ('drop'). A cup he drinks from or the paper he writes on stays in that shot."""
    carrying, since = None, 0            # (prop, material) in the hands now, and for how many shots it was not named
    named = None                         # the last object a sentence named, held or not ("A suitcase hangs there. You grab it.")
    for shot in shots:
        if shot.get('kind') == 'title':
            carrying = None                  # a new chapter starts with empty hands
            continue
        if shot.get('kind') == 'card':
            continue
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        # "a stack of boxes" is how many, not stacking them
        say = re.sub(r"\b(a|the|one|another)\s+(stack|pile|line|row|load|set)\s+of\b", r"\1 bunch of", shot.get('say') or '', flags=re.I)
        found = object_in(say)
        takes, drops = TAKE.search(say), DROP.search(say)
        if found and not takes and not drops and re.search(r"\b(?:to|toward|towards|into|past|over to|up to|across to|around|near|behind)\s+(?:the|a|an|your|his|her)?\s*(?:[\w'’-]+\s+){0,3}?"
                                                           + re.escape(found[2]) + r"\b", say, re.I):
            if main and main.get('prop') == found[0]:
                main['prop'] = 'none'       # (the writer had put that box in his hands too)
            found = None                    # 26 Nov: "You walk toward the main power box" is where he goes, not a box he carries
        if DRESS.search(say):
            drops = None                    # "You put on your jacket" puts nothing down
            if re.search(r"\b(jacket|coat|sweater|jumper|hoodie|gloves|hat|scarf|boots|socks|vest)\b", say, re.I) and carrying and carrying[1] == 'cloth':
                carrying = None             # and the blanket he carried is not his jacket
                main['prop'] = 'none'
        if not any(v[0] != 'state' and not v[2] for v in you_verbs(say)) and not IN_HAND.search(say) \
                and re.match(r"\s*(?:[\w ,:']{0,30}?\b)?(he|she|they|the \w+|a \w+|mara|someone|somebody)\b", say, re.I):
            takes = drops = None            # "He grabs the wheel": the driver does, Kip keeps his wrench (25 Nov bus)
        elif found and not takes:
            # "You sweep the salt away with a broom": what he does it with is in his hand (24 Nov trial: he kept the hose)
            takes = re.search(r"\b(with|using)\s+(?:a|an|the|your|two|some)\s+(?:[\w-]+\s+){0,2}?" + re.escape(found[2]) + r"\b", say, re.I)
        if carrying and carrying[0] in TOOLS and re.search(r"\b(the (?:metal |flat |sharp |hooked )?(?:tip|end|blade|handle)|the lever|the bar)\b", say, re.I):
            found, takes, drops = carrying[:2] + (carrying[0],), None, None     # "You slide the metal tip under the crate": the crowbar's
            if main is not None:
                main.update(prop=carrying[0], material=carrying[1], hold='hold')
                since = 0
                continue
        if found:
            named = found
        if main is None:
            continue
        if shot.get('shelf_prop') or main.get('climb_surface'):
            # The shelf or ladder is part of the set. Mentioning it does not put it in the inventory.
            if carrying:
                main.update(prop=carrying[0], material=carrying[1], hold='hold')
            else:
                main.update(prop='none')
            continue
        if main.get('hold') == 'belt' and found:
            carrying, since = (found[0], found[1]), 0
            main.pop('tool', None)
            continue
        support = next((a for a in shot.get('actors') or [] if a.get('who') == 'support'), None)
        theirs = re.search(r"\b(she|he|mara)\s+(has|holds|carries|grabs|takes|brings|hands|pulls out|finds)\b", say, re.I)
        given = HANDOVER.search(say)
        if given and (found or (support and support.get('prop') not in (None, '', 'none'))):
            # "She has a flashlight in her bag and hands it to you": she holds it out, he takes it and has it from now on
            prop = found[0] if found else support['prop']
            material = found[1] if found else material_of(prop)
            if support:
                support.update(prop=prop, material=material, action='present')
            main.update(action='reach', prop='none')
            main.pop('hold', None)
            carrying, since = (prop, material, None), 0
            continue
        if support and found and theirs and (not takes or theirs.start() <= takes.start()):
            support['prop'], support['material'] = found[0], found[1]      # "Mara. She has a flashlight": in her hand, not his
            if main.get('prop') == found[0]:
                main['prop'] = 'none'
            continue
        if shot.get('moved'):
            carrying = None                  # a thing pushed along the floor is not in the hands, now or after
            main['prop'] = 'none'
            continue
        if carrying and carrying[0] == 'cart' and re.search(r"\b(cart|trolley)\w*\b[^.]*\b(scrap|roll|rattl|squeak|creak|clatter|wobbl|bump|glid)\w*", say, re.I):
            # "The trolley scrapes loudly on the carpet": he is pushing it, and the scrape is heard
            main.update(action='push', prop='cart', material='metal', hold='hold')
            main.pop('to', None)
            if shot.get('kind') == 'close':
                shot['kind'] = 'medium'
            since = 0
            continue
        if carrying and not found and re.search(CONTENTS.get(carrying[0], r'$^'), say, re.I):
            found = carrying[:2] + (carrying[0],)     # "The water glows green, easy to drink": the bottle he holds
        if shot.get('kind') == 'close' and carrying and (IN_HAND.search(say) or (found and found[0] == carrying[0])):
            shot['kind'] = 'medium'          # "The heavy tool is now in your hand": the hand and the tool are seen (25 Nov bus)
        if shot.get('kind') == 'close' and found and IN_HAND.search(say):
            shot['kind'] = 'medium'          # "Twenty bottles fall into your arms"
        if takes and drops and takes.start() == drops.start():
            takes = None                     # "You wrap them around the tables": they are put there
        if shot.get('kind') == 'close' and not found and not takes and not drops and not PRONOUN.search(say) \
                and rig_action(main, action_of) not in HANDS_ON:
            if carrying and carrying[0] in TOOLS:
                since += 1
            continue                         # a face close-up hides the hands: whatever is in them stays there
        action = action_of(main.get('action')) if action_of else main.get('action')
        own = main.get('prop') not in (None, '', 'none') and not main.get('tool')
        if shot.get('given'):
            # a script Claude wrote says what is in the hand in every shot (28 Nov: "his only alarm clock" put a clock in
            # the hand to the end); nothing is guessed from the words and nothing is carried on
            carrying = (main['prop'], main.get('material') or material_of(main['prop'])) if own else None
            since = 0
            continue
        if own and not main.get('lit') and not names_prop(say, main['prop']) and not (carrying and carrying[0] == main['prop'] and since < 3) \
                and not (main['prop'] in LIGHTS and LIGHT_WORDS.search(say)) and not (main['prop'] == 'phone' and action == 'phone') \
                and action not in ('read', 'write', 'drink', 'eat', 'type'):
            main['prop'] = 'none'            # 25 Nov Day 1: "You wrap yourself tightly" carried a writer's mirror
            own = False
        if not found and not carrying and named and takes and PRONOUN.search(say[takes.end():takes.end() + 12]):
            found = named
        pronoun = bool(carrying and not found and PRONOUN.search(say) and (takes or drops or action in CARRIES or action in TRAVEL or action in ('pull', 'push', 'reach')))
        if pronoun:
            found = carrying[:2] + (carrying[0],)            # "you pull them off the windows": the curtains, not the writer's bottle
            if len(carrying) > 2 and carrying[2]:
                main['variant'] = carrying[2]
            own = False
        if found and (pronoun or action in CARRIES or action in TRAVEL or takes or (drops and action in ('push', 'pull', 'reach', 'crank'))
                      or IN_HAND.search(say) or (action in ('swing', 'knock', 'throw', 'crank', 'point') and uses(say, found))
                      or (drops and carrying and carrying[0] == found[0])):
            prop, material = found[0], found[1]
            main['prop'], main['material'] = prop, material
            if re.search(r'\bpopcorn\b', say, re.I) and prop == 'bucket':
                main['variant'], main['material'] = 'popcorn', 'paper'       # cardboard: it lands with a soft thud, not a clank
                material = 'paper'
            main.pop('tool', None)              # a drawn prop is always the right object; painted tool names were "curtains the"
            since = 0
            if takes and drops and drops.start() > takes.start():
                main['hold'] = 'drop'
                carrying = None
            elif action in ('pick_up',) or (takes and re.search(r'\b(grab|pick|take|took|scoop|find|found|collect|gather|fetch)', say, re.I) and action not in TRAVEL):
                main['hold'] = 'pick'
                carrying = (prop, material, main.get('variant'))
            elif drops and not takes:
                main['hold'] = 'drop'
                carrying = None
            else:
                main['hold'] = 'hold'
                carrying = (prop, material, main.get('variant'))
        elif own:
            if main['prop'] == 'bottle' and re.search(r'\b(them|bottles|all of)\b', say, re.I):
                main['prop'] = 'bottles'          # "you carry them back": the pack, not one bottle
            main['material'] = material_of(main['prop'])
            if action in CARRIES or action in TRAVEL or main['prop'] in ('flashlight', 'torch', 'lantern', 'phone', 'radio'):
                carrying, since = (main['prop'], main['material']), 0
        elif carrying and (action in TRAVEL or action in ('idle', 'stare', 'look_around', 'hold', 'talk', 'nod', 'shake_head')
                           or (action == 'point' and carrying[0] in ('flashlight', 'torch', 'lantern', 'phone') and since < 4)
                           or (carrying[0] in TOOLS and since < 3 and action not in ('sleep', 'lie', 'climb', 'sit'))
                           or (carrying[1] == 'cloth' and (DRESS.search(say) or re.search(r'\bwrap\w*', say, re.I)))
                           or (IN_HAND.search(say) and since < 4)):
            since += 1
            if shot.get('kind') == 'close':
                continue                     # a face close-up does not show the hands
            main['prop'], main['material'] = carrying[:2]
            if len(carrying) > 2 and carrying[2]:
                main['variant'] = carrying[2]
            main['hold'] = 'drop' if drops else 'hold'
            if drops:
                carrying = None
        elif carrying and carrying[0] in TOOLS and since < 3:
            since += 1                       # a tool unnamed for three shots has been put away
        elif carrying and action not in ('point', 'talk', 'nod', 'shake_head'):
            carrying = None                  # he has put it down by now
        if main.get('prop') not in (None, '', 'none') and action in ('idle', 'stare', 'look_around') and main.get('hold') == 'hold':
            if GRIP.get(main['prop']) in ('two', 'long'):
                main['action'] = 'hold'          # a box is held in both arms, not dangled from a still body
        if main.get('prop') not in (None, '', 'none') and action in ('lift', 'idle', 'hold', 'reach') and PLACE_IT.search(say):
            main['hold'] = 'drop'               # "you stack them under the tables": put down there, not lifted overhead
            carrying = None
            action = 'reach'
        if main.get('hold') in ('pick', 'drop') and action in ('idle', 'stare', 'look_around', 'think', 'reach', 'hold', 'point'):
            main['action'] = 'pick_up' if main['hold'] == 'pick' else 'put_down'
        if main.get('prop') not in (None, '', 'none') and action == 'walk':
            main['action'] = 'carry' if GRIP.get(main['prop']) in ('two', 'long') else 'walk'
        if main.get('prop') == 'cart' and rig_action(main, action_of) in ('push', 'pull', 'walk') and main.get('hold') == 'pick':
            main['hold'] = 'hold'           # a trolley stands on its wheels: his hands are on its handle from the start (25 Nov hotel)
    return shots


# ------------------------------------------------------------------ what the narrator says is what is done

# owner, 24 Nov: [request]. The writer picks an action per shot, and in the
# 25 Nov videos it was often one shot off or plainly something else: "You point at the road ahead" talked, "you kick open the
# door" pushed, "You switch on your phone light" pushed, "you cannot blink" laughed, "He grabs the wheel" made Kip point.
# The verb of the sentence's "you" decides; a sentence about someone or something else leaves Kip reacting, not acting.
VERBS = (
    # 25 Nov: the verbs of the new actions come first, each as narrow as it can be said
    # 28 Nov idle audit (20-25 % of shots had the hero standing still under "You unclip / loop / squeeze / lean into it")
    (r"lean\w* (?:your )?(?:full |whole |entire )?(?:body ?weight|weight|body|shoulder)\b|lean\w* (?:hard )?(?:into|against|on) (?:it|them|the)\b|throw\w* your weight", 'push'),
    (r"un(?:clip|buckl|hook|fasten|strap|clasp|latch|zip|lock)\w*|detach\w*|zip\w*", 'pull'),
    (r"loop\w*|thread\w*|feed\w* (?:it|them|the)|knot\w*|lash\w*|secur\w* (?:it|them|the) (?:with|to)", 'crank'),
    (r"squeez\w*|crush\w*|crumpl\w*|knead\w*|wring\w*|wrung|snap\w* (?:it|the|a) (?:in half|open)", 'rub_hands'),
    (r"stamp\w* your feet|stomp\w* your feet|throw\w* a tantrum|threw a tantrum", 'tantrum'),
    (r"tak(?:e|es|ing) (?:a |another )?(?:photo|picture|selfie|snapshot)s?|took (?:a |another )?(?:photo|picture|selfie|snapshot)s?|photograph\w*|snap\w* (?:a )?(?:photo|picture)s?|film\w*", 'photo'),
    (r"march\w*", 'march'), (r"limp\w*|hobbl\w*", 'limp'), (r"tiptoe\w*|tip-toe\w*", 'tiptoe'), (r"skip(?:s|ped|ping)?(?! the| over| it| this| that)", 'skip'),
    (r"crawl\w*", 'crawl'), (r"jog\w*", 'jog'),
    (r"clap\w*|applaud\w*", 'clap'), (r"salut\w*", 'salute'), (r"scratch\w* (?:your|his|her) head", 'scratch_head'), (r"yawn\w*", 'yawn'),
    (r"stretch\w* (?:your|his|her) (?:arms|back|legs|body)|stretch\w* (?:out )?(?:and yawn|lazily)", 'stretch'),
    (r"hug\w*|embrac\w*|cuddl\w*", 'hug'), (r"punch\w*|jab\w*", 'punch'),
    (r"block\w* (?:the|his|her|a|its) (?:punch|blow|hit|attack|swing)|guard\w* your|rais\w* your fists", 'guard'),
    (r"beckon\w*|motion\w* (?:for|to) (?:him|her|them|it)|wave\w* (?:him|her|them) over", 'beckon'), (r"shoo\w*", 'shoo'),
    (r"cover\w* your ears|plug\w* your ears|hold\w* your ears", 'cover_ears'),
    (r"cover\w* your (?:eyes|face)|hid(?:e|es|ing) your (?:eyes|face)", 'cover_eyes'),
    (r"peek\w*|peep\w*|peer\w* (?:around|round|out|over)", 'peek'), (r"flex\w*", 'flex'),
    (r"rub\w* your hands|warm\w* your hands", 'rub_hands'), (r"tap\w* your (?:foot|feet)", 'tap_foot'), (r"pray\w*", 'pray'),
    (r"meditat\w*", 'meditate'), (r"(?:do|does|did|doing) (?:some )?(?:jumping jacks|star jumps)", 'jumping_jack'),
    (r"sneez\w*", 'sneeze'), (r"cough\w*", 'cough'), (r"blow\w*|blew", 'blow'), (r"listen\w*", 'listen'), (r"shush\w*|hush\w*", 'shush'),
    (r"wip\w* (?:the sweat from )?(?:your|his|her) (?:brow|forehead)", 'wipe_brow'),
    (r"check\w* (?:your|the|his|her) (?:watch|wristwatch)|glanc\w* at (?:your|the|his|her) watch|look\w* (?:down )?at (?:your|the) (?:watch|wristwatch)"
     r"|(?:on )?your (?:watch|wristwatch)(?:'s)? (?:\w+ )?(?:shows|reads|says|beeps|buzzes|glows|flashes)", 'check_watch'),     # 28 Nov: "The thermometer on your watch shows a steady drop" was an idle close-up
    (r"high[- ]fiv\w*", 'high_five'), (r"pump\w* your fist|fist[- ]pump\w*", 'fist_pump'), (r"shak\w* your fist", 'shake_fist'),
    (r"gasp\w*", 'gasp'), (r"fan\w* yourself|fan\w* your face", 'fan_self'), (r"balanc\w*|wobbl\w*", 'balance'),
    (r"hang\w* (?:from|on|onto)|hung (?:from|on|onto)|dangl\w*|swing\w* from", 'dangle'),
    (r"twirl\w*|pirouett\w*|spin\w* (?:round and round|in circles|on the spot)", 'twirl'), (r"sway\w*|rock\w* back and forth", 'sway'),
    (r"sweep\w*|swept|mop\w*|brush\w* (?:the|off the) (?:floor|snow|dust|leaves)|scrub\w*|wip\w* (?:the|down)", 'sweep'),
    (r"dig(?:s|ging)?(?! out)|dug(?! out)|shovel\w*", 'dig'), (r"saw(?:s|ed|ing)? (?:through|off|into|at)|sawing|sawed", 'saw'),
    (r"stir\w*|whisk\w*|mix\w*", 'stir'), (r"pour\w*|water\w* the", 'pour'), (r"paint\w*", 'paint'),
    (r"slic\w*|dic(?:e|es|ed|ing)\b|minc\w*|chop\w* (?:up )?(?:the|some) (?:onions?|vegetables?|veg|carrots?|bread|meat|herbs?|potatoes?)", 'slice'),
    (r"fish(?:es|ed|ing)?(?! out| around)|cast\w* (?:the|your|a) (?:line|rod)", 'fish'), (r"row(?:s|ed|ing)?(?= )|paddl\w*", 'row'),
    (r"drive\w*|drove|steer\w*", 'drive'), (r"strum\w*|play\w* (?:the|a|your) (?:guitar|ukulele|banjo)", 'strum'),
    (r"drum\w*|play\w* (?:the|a|your) drums?", 'drum'), (r"sing(?:s|ing)?\b|sang|hum(?:s|med|ming)?\b", 'sing'),
    (r"kick\w*|stomp\w*", 'kick'),
    (r"(?:switch|turn|flick|click|flip)\w* (?:on|off)|(?:switch|turn|flick|click|flip)\w* (?:\w+ ){1,4}(?:to )?(?:on|off)\b", 'switch'),
    (r"turn\w* (?:around|back|away|to)|spin\w* around", 'look_around'),
    (r"take\w* out|took out|pull\w* out|fish\w* out|dig\w* out", 'pick_up'),
    (r"grab\w*|pick\w* up|picks? up|take\w*|took|snatch\w*|seiz\w*|collect\w*|gather\w*|fetch\w*|scoop\w*|unhook\w*|retriev\w*", 'grab'),
    (r"find\w*|found|discover\w*", 'find'),
    (r"lift\w*|rais\w*|hoist\w*", 'lift'),
    (r"put\w* on|pull\w* on|zip\w* up|button\w* up|wear\w*|wrap\w* (?:yourself|up)|wrap\w* [^.]{0,30}?around (?:you|your)|cover\w* yourself|huddl\w*", 'dress'),
    (r"tr(?:y|ies|ied)|test\w*|jiggl\w*|rattl\w*", 'reach'),
    (r"sweep\w*|swept|wip\w*|clean\w*", 'reach'),
    # 25 Nov (owner: [request]): hands-on steps of the Carousel and Shelter videos that stood still
    (r"lean\w* (?:your |all your )?(?:whole )?(?:body|weight|shoulder)\w*(?: weight)? (?:into|on|onto|against)", 'push'),   # 26 Nov: into the wrench's turn
    (r"forc(?:e|es|ed|ing)|ram(?:s|med|ming)?\b", 'push'), (r"scrambl\w*|clamber\w*", 'crawl'),
    (r"weigh\w* (?:down|the|it|them)|weight(?:s|ed|ing)? (?:down|the|it|them)", 'put_down'),
    (r"clear\w* (?:the|away|out|it)", 'sweep'), (r"tip(?:s|ped|ping)? (?:the|it|over|them)", 'push'),
    (r"empt(?:y|ies|ied|ying) (?:the|it|out)", 'pour'), (r"fold\w*|bend\w*|bent\b", 'crank'), (r"cover\w* (?:the|it|them)", 'put_down'),
    (r"wrap\w*|drap\w*|spread\w*|put\w*|plac\w*|set\w*|lay\w*|lays|laid|drop\w*|leav\w*|left|line\w*|stack\w*|pil\w*|wedg\w*|jam\w*|stuff\w*|hang\w*|hung|prop\w*", 'put_down'),
    (r"push\w*|shov\w*|roll\w*|slid\w*|press\w*|nudg\w*|barricad\w*|block\w*|brac\w*|close\w*|shut\w*|slam\w*", 'push'),
    (r"pull\w*|drag\w*|haul\w*|yank\w*|tug\w*|heav(?:e|es|ed|ing)|tow(?!ards?\b)\w*|open\w*|pr[iy]\w*|tear\w*|rip\w*|peel\w*", 'pull'),
    (r"swing\w*|swung|strik\w*|struck|hit\w*|smash\w*|bash\w*|whack\w*|hammer\w*|break\w*|broke|shatter\w*|chop\w*|punch\w*", 'swing'),
    (r"knock\w*|bang\w*|pound\w*|rap\w* on|tap\w* on", 'knock'),
    (r"turn\w*|twist\w*|crank\w*|rotat\w*|(?<!the )(?<!a )(?<!of )(?<!into )(?<!big )wind(?:s|ing)?\b(?! (?:blows|blew|howls|picks|pushes|is|was|lifts|drops|turns|changes|comes))|wound up|unscrew\w*|screw\w*|tighten\w*|loosen\w*|unlock\w*|tie\w*|tape\w*|seal\w*|fix\w*|repair\w*|build\w*|pump\w*", 'crank'),
    (r"throw\w*|threw|toss\w*|hurl\w*|fling\w*|flung", 'throw'),
    (r"tilt\w*|aim\w*|angl\w*|point\w*|shine\w*|shone|signal\w*|blink\w*|flash\w*|direct\w*|count\w*|show\w*", 'point'),
    (r"hold\w*|held|grip\w*|clutch\w*|hug\w*", 'hold'),
    (r"carr(?:y|ies|ied|ying)|bring\w*|brought|lug\w*", 'carry'),
    (r"run\w*|ran|sprint\w*|rush\w*|dash\w*|rac\w*|flee\w*|fled|bolt\w*", 'run'),
    (r"sneak\w*|snuck|creep\w*|crept|tiptoe\w*|crawl\w*|slip\w*|squeez\w* through", 'sneak'),
    (r"climb\w*|scal\w*|ascend\w*|descend\w*", 'climb'),
    (r"walk\w*|step\w*|go|goes|went|head\w*|move\w*|follow\w*|enter\w*|exit\w*|cross\w*|approach\w*|return\w*|wander\w*|pac\w*|march\w*|leav\w*", 'walk'),
    (r"sit\w*|sat|settl\w*", 'sit'),
    (r"lie|lies|lying|lay down", 'lie'),
    (r"sleep\w*|slept|doz\w*|nap\w*", 'sleep'),
    (r"crouch\w*|duck\w*|hid\w*|squat\w*|kneel\w*|knelt", 'crouch'),
    (r"watch\w*|stare\w*|gaz\w*|look\w* up|freez\w*|froze", 'stare'),
    (r"look\w*|glanc\w*|peer\w*|peek\w*|check\w*|scan\w*|search\w*|inspect\w*|examin\w*|notic\w*|spot\w*|see|sees|saw|listen\w*|hear\w*", 'look_around'),
    (r"read\w*|stud(?:y|ies|ied)", 'read'),
    (r"writ\w*|wrote|draw\w*|drew|mark\w*|scratch\w*|scribbl\w*|sign\w*|not(?:e|es|ed) down|carv\w*|chalk\w*", 'write'),
    (r"typ\w*", 'type'),
    (r"call\w*|dial\w*|text\w*", 'phone'),
    (r"drink\w*|drank|sip\w*|gulp\w*|swallow\w*", 'drink'),
    (r"eat\w*|ate|bit(?:e|es)|chew\w*", 'eat'),
    (r"think\w*|thought|wonder\w*|remember\w*|realiz\w*|realis\w*|figur\w*|plan\w*|decid\w*|know|knew|guess\w*", 'think'),
    (r"breath\w*|relax\w*|rest\w*|wait\w*|stand\w*|stood|stay\w*|lean\w*|smile\w*|feel\w*|felt", 'idle'),
    (r"shout\w*|yell\w*|scream\w*|cry out|call out", 'scream'),
    (r"say|says|said|tell\w*|told|ask\w*|explain\w*|talk\w*|speak\w*|spoke|whisper\w*|answer\w*|repl(?:y|ies|ied)", 'talk'),
    (r"nod\w*", 'nod'), (r"wav\w*|meet\w*|met|greet\w*", 'wave'), (r"laugh\w*", 'laugh'), (r"cr(?:y|ies|ied)|sob\w*", 'cry'),
    (r"shiver\w*|trembl\w*|shak\w*", 'shiver'), (r"cheer\w*|celebrat\w*", 'celebrate'),
    (r"jump\w*|leap\w*|leapt|hop\w*|div\w*|vault\w*", 'jump'), (r"fall\w*|fell|trip\w*|collaps\w*", 'fall'),
    (r"reach\w*|stretch\w*|offer\w*|hand\w*|giv\w*|gave|pass\w*", 'reach'), (r"wak\w*|woke|nudg\w*|pat\w*", 'pat'),
    (r"fill\w*|pour\w*", 'hold'), (r"plug\w*|unplug\w*|connect\w*", 'reach'),
)
VERB_RES = tuple((re.compile(r"(?:" + p + r")\b", re.I), a) for p, a in VERBS)
STATE_VERB = re.compile(r"(?:have|has|had|are|were|'re|need|must|only have|still have|get to|got|can|could|will|would|should|may|might)\b", re.I)
YOU = re.compile(r"(?:^|[.!?;:,]\s*|\b(?:and|but|then|so|now|as|while|before|after|finally|quickly|slowly|carefully|together)\s+)"
                 r"(you|you'll|you've|you're)\s+((?:(?:\w+ly|then|now|finally|also|just|first|still|both|all)\s+)*)(cannot|can't|can not|do not|don't|did not|didn't|never|won't|no longer)?\s*([\w']+(?:[ ,'-]+[\w']+){0,12})", re.I)
UNFREEZE = re.compile(r"\b(figures|people|crowd|audience|passengers|everyone|everybody|they|the others|guests|shoppers)\b[^.]*\b(stand up|stands up|twitch\w*|move again|moves again|unfreez\w*|wake up|wakes up|gasp\w*|cheer\w*|come back to life|blink again)", re.I)
STILL = re.compile(r"\b(no one moves|nobody moves|nothing moves|(you )?(cannot|can't|can not) (move|blink|breathe)|frozen|motionless|stand(s)? still|stays? still|paralys\w*|paralyz\w*)\b", re.I)
SOLO = re.compile(r"\b(no driver|without a driver|no one else|nobody else|the only one|you are alone|all alone|empty but for you|nobody (is|was) here|every seat is empty)\b", re.I)
# a Kip action that a sentence must say: a writer's one in a sentence about someone else becomes a reaction
ACTIVE = ('point', 'swing', 'push', 'pull', 'pick_up', 'put_down', 'crank', 'throw', 'knock', 'type', 'write', 'talk', 'laugh', 'present',
          'celebrate', 'cheer', 'wave', 'jump', 'phone', 'eat', 'drink', 'reach', 'lift', 'kick', 'scream', 'dance', 'arms_up', 'thumbs_up',
          'whisper', 'handshake', 'pat', 'climb', 'run', 'walk', 'carry', 'sneak', 'panic', 'cry', 'fall', 'telescope', 'read', 'bow')
# the writer's action is kept when it is a finer way of doing what the verb says
COMPAT = dict(walk=('carry', 'sneak', 'run', 'shamble', 'climb'), run=('walk',), pick_up=('lift', 'reach', 'hold', 'carry'),
              put_down=('lift', 'reach', 'push', 'carry'), lift=('pick_up', 'carry', 'hold', 'arms_up'), carry=('walk', 'hold', 'lift', 'pick_up', 'put_down'),
              look_around=('stare', 'telescope', 'think', 'crouch'), stare=('look_around', 'telescope'), point=('present', 'phone', 'hold', 'telescope'),
              push=('pull', 'lift', 'crank', 'kick'), pull=('push', 'lift', 'crank', 'reach'), idle=('stare', 'think', 'look_around', 'hands_hips', 'arms_crossed', 'slump', 'shiver', 'sit', 'hold'),
              hold=('present', 'lift', 'point', 'drink', 'read', 'phone', 'shiver'), talk=('whisper', 'phone', 'scream', 'point', 'wave'),
              crank=('reach', 'push', 'pull', 'type', 'write'), write=('type', 'crank'), sit=('sleep', 'lie', 'eat', 'drink', 'write', 'type', 'read', 'slump'),
              swing=('throw', 'knock', 'push'), knock=('swing', 'push'), think=('stare', 'look_around', 'idle'), crouch=('kneel', 'sneak'),
              reach=('present', 'pick_up', 'put_down', 'crank', 'push', 'pull', 'handshake'), phone=('point', 'talk'), dress=('reach', 'hold', 'shiver'),
              wave=('talk', 'handshake', 'nod'), pat=('reach', 'push', 'shake_head'), sleep=('lie',), lie=('sleep',), drink=('hold',), eat=('hold',),
              read=('hold', 'think'), climb=('walk',), scream=('panic', 'talk'), shiver=('hold', 'idle'))
LIGHTS = ('flashlight', 'torch', 'lantern', 'phone')
# 25 Nov: the new actions in the same tables (a finer action of the writer stays; one that must be said)
ACTIVE = ACTIVE + ('clap', 'salute', 'punch', 'high_five', 'fist_pump', 'hug', 'sweep', 'dig', 'saw', 'stir', 'pour', 'paint', 'slice', 'fish',
                   'row', 'drive', 'photo', 'strum', 'drum', 'sing', 'jumping_jack', 'squat', 'sneeze', 'cough', 'blow', 'shake_fist',
                   'march', 'jog', 'skip', 'crawl', 'limp', 'tiptoe', 'twirl', 'tantrum', 'beckon', 'shoo', 'dangle')
for _k, _v in dict(walk=('march', 'limp', 'tiptoe', 'skip', 'jog', 'crawl'), run=('jog',), idle=('tap_foot', 'sway', 'rub_hands', 'check_watch', 'listen',
                   'wipe_brow', 'yawn', 'stretch', 'balance', 'pray', 'meditate', 'fan_self', 'flex', 'guard'),
                   talk=('sing', 'beckon', 'shush', 'shake_fist', 'listen', 'shoo'), look_around=('peek', 'listen', 'check_watch'),
                   stare=('peek', 'gasp', 'cover_eyes', 'listen'), hold=('pour', 'hug', 'photo', 'strum', 'fish', 'stir'),
                   reach=('sweep', 'paint', 'pour', 'high_five', 'beckon', 'stir'), push=('punch', 'sweep', 'dig', 'roll'), pull=('row', 'fish', 'saw', 'dig'),
                   crank=('stir', 'saw', 'drive', 'slice', 'dig', 'paint', 'sweep'), swing=('punch', 'dig', 'drum', 'slice', 'fish'),
                   point=('photo', 'beckon', 'shoo', 'salute'), sit=('row', 'drive', 'meditate'), crouch=('squat', 'crawl', 'peek', 'cover_ears', 'cover_eyes'),
                   wave=('salute', 'high_five', 'beckon', 'shoo'), scream=('cover_ears', 'shake_fist', 'tantrum', 'gasp'), think=('scratch_head', 'listen'),
                   shiver=('rub_hands', 'hug', 'sneeze', 'cough'), write=('paint',), sneak=('tiptoe', 'crawl', 'crouch', 'peek'),
                   celebrate=('cheer', 'fist_pump', 'dance', 'clap', 'jumping_jack', 'high_five'), panic=('cover_ears', 'cover_eyes', 'scream', 'tantrum'),
                   laugh=('clap',), cry=('cover_eyes',), sing=('dance', 'strum'), tiptoe=('sneak',), jog=('run',), dangle=('climb',),
                   clap=('celebrate', 'cheer'), punch=('guard',), strum=('dance', 'sing'), photo=('telescope',)).items():
    COMPAT[_k] = tuple(COMPAT.get(_k, ())) + tuple(x for x in _v if x not in COMPAT.get(_k, ()))


YOUR_WATCH = re.compile(r"\byour (?:watch|wristwatch)(?:'s)? (?:\w+ )?(?:shows|reads|says|beeps|buzzes|glows|flashes|ticks)\b", re.I)


def you_verbs(say):
    """[(action word, the words after it, negated)] for each "you <verb>" clause of a sentence, in order."""
    out = []
    for m in YOU.finditer(str(say or '')):
        rest, negated = m.group(4), bool(m.group(3))
        if STATE_VERB.match(rest) and not re.match(r"(?:have|has|had) (?:to )?(?:grab|take|push|pull|open|climb|move|run|find|get)\b", rest, re.I):
            out.append(('state', rest, negated))
            continue
        for rx, act in VERB_RES:
            v = rx.match(rest)
            if v:
                out.append((act, rest[v.end():], negated))
                break
    return out


def next_verb(rest):
    """The action of "... and <verb> ..." later in the same clause, or None."""
    m = re.search(r"\b(?:and|then)\s+(?:\w+ly\s+)?(\w+(?:\s+\w+){0,4})", rest or '', re.I)
    if not m:
        return None
    for rx, act in VERB_RES:
        v = rx.match(m.group(1))
        if v and act not in ('grab', 'find', 'state'):
            return act, m.group(1)[v.end():]
    return None


def says_does(shots, action_of=None):
    """Kip does what the narrator says he does, and only that. Returns how many shots changed."""
    changed = 0
    for shot in shots:
        if shot.get('kind') in ('card', 'title', 'insert') or shot.get('travel'):
            continue
        say = shot.get('say') or ''
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        if SOLO.search(say):
            keep = [a for a in shot.get('actors') or [] if not str(a.get('who', '')).startswith('extra')]
            if keep and len(keep) < len(shot.get('actors') or []):
                shot['actors'] = keep               # "with no driver": the writer's extra is not drawn sitting there
                changed += 1
        if main is None:
            continue
        if shot.get('given') and rig_action(main, action_of) not in ('idle', 'look_around', 'stare', None):
            continue        # 28 Nov: the script's "paint", "celebrate", "clap" became "think" and "idle"
        before = (main.get('action'), main.get('prop'))
        writer = rig_action(main, action_of)
        if UNFREEZE.search(say) and shot.get('kind') in ('wide', 'medium', 'close', 'crowd'):
            # "The frozen figures twitch and then stand up. The crowd gasps": the people are seen coming back to life
            shot['kind'] = 'wide'
            shot['crowd'] = dict(kind='person', count=10, action='arms_up', expression='surprised', avoid=[a.get('x', .5) for a in shot.get('actors') or []])
            main['action'] = 'look_around'
            changed += 1
            continue
        if STILL.search(say):
            for a in shot.get('actors') or []:
                if a.get('who') in ('main', 'support') or str(a.get('who', '')).startswith('extra'):
                    a['action'] = 'stare'
                    a.pop('to', None)
            main['still'] = True
            changed += before != (main.get('action'), main.get('prop'))
            continue
        verbs = [v for v in you_verbs(say) if not v[2] or v[0] in ('state',)]
        doing = [v for v in verbs if v[0] != 'state']
        act = None
        if doing:
            act, rest, _ = doing[0]
            if act in ('grab', 'find'):
                obj = object_in(rest.split(' and ')[0])
                then = next_verb(rest)
                if not obj and not PRONOUN.match(rest.strip()) and then:
                    act, rest = then                     # "You grab the wheel and pull it down hard": the pull is seen
                elif act == 'find' and not obj:
                    act = 'look_around'                 # "You find a warm spot near the vent" is no pick-up
                elif not obj and not PRONOUN.match(rest.strip()):
                    act = 'reach'                       # a grab at something of the place, not a prop
                    if writer == 'pick_up':
                        writer = 'idle'                  # "You scoop out the slush" lifts no radio off the floor
                elif obj and obj[0] == 'cart':
                    act = 'push'                        # a trolley is rolled, not lifted off the floor
                else:
                    act = 'pick_up'
            if act == 'switch':
                obj = object_in(rest) or object_in(say)
                light = obj[0] if obj and obj[0] in LIGHTS else None
                if light or re.search(r"\b(light|lamp|torch|flashlight|phone)\b", rest, re.I):
                    light = light or ('phone' if re.search(r'\bphone\b', say, re.I) else 'flashlight')
                    main['prop'], main['material'] = light, material_of(light)
                    main['lit'] = not re.search(r"\boff\b", rest, re.I)
                    act = 'point'                       # the light is held out where it shines, not to the ear
                    if shot.get('kind') == 'close':
                        shot['kind'] = 'medium'         # a close-up cut the hand and its light off at the frame edge
                    main.update(x=.3, face='right')     # room in front of him for the beam to be seen
                    if shot.get('fx') == 'blink':
                        shot.pop('fx')                  # "turn on" is his light, not a green blinking in the room
                else:
                    act = 'push'                        # a switch on the wall is pressed
            if act == 'dress':
                act = 'hold' if main.get('prop') in ('blanket',) or re.search(r'\b(blanket|towel|sheet|wrap\w*|fabric|cloth)\b', say, re.I) else 'reach'
        elif verbs and writer in ACTIVE and writer not in TRAVEL + ('climb',):
            act = 'think'                               # "You have 20 minutes to get out": nothing is cranked
        elif not verbs and YOUR_WATCH.search(say):
            act = 'check_watch'                         # 28 Nov: "The thermometer on your watch shows a steady drop": he looks at it
        elif not verbs and main.get('prop') not in (None, '', 'none') and re.search(r'\b' + re.escape(main['prop']) + r'', say, re.I):
            act = None                                  # "the phone is dead": he is still seen with it
        elif not verbs and writer in ACTIVE and writer not in TRAVEL + ('climb', 'hold'):
            act = 'stare' if shot.get('kind') == 'close' else 'look_around'   # "He grabs the wheel": Kip watches him do it
        if act and act != writer and writer not in COMPAT.get(act, ()):
            if act == 'walk' and main.get('prop') not in (None, '', 'none') and GRIP.get(main['prop']) in ('two', 'long'):
                act = 'carry'
            main['action'] = act
            if act not in TRAVEL and act not in ('climb',):
                main.pop('to', None)
        changed += before != (main.get('action'), main.get('prop'))
    return changed


HANDOVER = re.compile(r"\b(hands?|handed|gives?|gave|passes?|passed|tosses?|tossed|throws?|threw)\s+(?:it|them|(?:the|a|an|her|his|their|one)\s+(?:\w+\s+){0,2}?\w+)\s+(?:over\s+|across\s+)?to you\b|\b(hands?|handed|gives?|gave|passes?|passed|tosses?|tossed)\s+you\b", re.I)


# ------------------------------------------------------------------ places

GENERIC = {'the', 'a', 'of', 'and', 'room', 'area', 'wall', 'glass', 'main', 'big', 'small', 'old', 'new', 'side', 'front', 'back', 'floor',
           'level', 'upper', 'lower', 'empty', 'dark', 'corner', 'space', 'zone', 'section', 'part', 'inside', 'outside', 'near', 'by', 'door',
           'window', 'staff', 'public', 'north', 'south', 'east', 'west', 'central', 'ground', 'top', 'bottom', 'end', 'one', 'two'}


ADJECTIVES = {'narrow', 'long', 'short', 'wide', 'tall', 'high', 'dim', 'bright', 'quiet', 'cold', 'hot', 'warm', 'wet', 'dry', 'tiny',
              'huge', 'large', 'little', 'open', 'closed', 'secret', 'hidden', 'private', 'busy', 'abandoned', 'broken', 'final', 'last',
              'first', 'second', 'third', 'inner', 'outer', 'rear', 'grand', 'dusty', 'rusty', 'flooded', 'frozen', 'crowded', 'silent',
              'red', 'blue', 'green', 'white', 'black', 'yellow', 'golden', 'silver', 'wooden', 'metal', 'steel', 'stone', 'heavy', 'emergency'}


def role_word(word):
    """A word that names a person (passenger, driver, guard): the passenger is not the Passenger Cabin (26 Nov train
    long: every sentence about the passenger jumped to his cabin, 24 place changes in 170 shots)."""
    return any(re.fullmatch(r'(?:' + pattern + r')s?', word) for pattern, _ in ROLES)


def place_words(places):
    """Words that name each place and no other one: food_court -> {food court, court}, staff_pantry -> {pantry}.
    A single word is only the place's head noun (The Power Vault -> vault, never "power": 26 Nov airport long, "the
    main power box" jumped to the vault)."""
    out = {}
    words = {}
    for p in places:
        pid = p['id']
        heads = set()
        for name in (pid.replace('_', ' '), str(p.get('name') or '')):
            tokens = re.findall(r'[a-z]+', name.lower())
            last = tokens[-1] if tokens else ''
            if last not in GENERIC and last not in ADJECTIVES and len(last) > 3 and not role_word(last):
                heads.add(last)            # "Engine Room" has no head word of its own: only "engine room" names it
        words[pid] = heads
    for pid, ws in words.items():
        others = set().union(*[v for k, v in words.items() if k != pid]) if len(words) > 1 else set()
        own = {w for w in ws if w not in others}
        phrases = {pid.replace('_', ' ')} | {' '.join(str(p.get('name') or '').lower().split()) for p in places if p['id'] == pid}
        phrases = {re.sub(r'^the\s+', '', x) for x in phrases}
        phrases |= {re.sub(r'^(\w+) ', lambda m: m.group(1) + "'s ", x) for x in phrases if ' ' in x and role_word(x.split()[0])}   # the driver's cab
        out[pid] = {x for x in own | phrases if x and x not in GENERIC and not re.fullmatch(r'[a-z]+ \d+', x) and not role_word(x)}
    return out


def named_places(say, words):
    """The places a sentence names, in the order it names them: [(position, id)]."""
    text = str(say or '').lower()
    hits = []
    for pid, ws in words.items():
        found = [m.start() for w in ws for m in re.finditer(r'\b' + re.escape(w) + r's?\b', text)]
        if found:
            hits.append((min(found), pid))
    return sorted(hits)


NOT_YET = re.compile(r"\b(?:is|are)\s+next\b|\bnext\b|\bahead\b|\bwaits?\b|\bother side\b|\bbeyond\b|\bbehind (?:that|this|the) door\b|\bwill\b|\buntil\b|"
                     r"\b(?:tells?|asks?|orders?|wants?|needs?) you to\b|\bneed to\b|\bhave to\b|\bmust\b|\bshould\b|\bgoing to\b|\bstill\b|\bplan\b", re.I)
GOES = re.compile(r"^you\s+(?:\w+ly\s+)?(?:walk|step|go|head|run|rush|hurry|enter|climb|crawl|move|return|arrive|reach|squeeze|slip|sneak|duck|hide|race|dash|march|stumble|limp|follow|carry|drag|push|lead|make your way|get|descend|ascend|wade|swim|jump|drop|slide|cross)\w*\b", re.I)
FOLLOW = re.compile(r"^(?:s|es)?\s*(?:$|[,.;:!?)\-—]|(?:is|are|was|were|has|have|had|feels?|looks?|smells?|seems?|stays?|remains?|goes|gets?|becomes?|"
                    r"ahead|again|now|below|above|behind|itself|and|or|but|to|with|of|for|at|in|on|by|from|where|which|that|"
                    r"doors?|gates?|entrance|exit|windows?|floor|walls?|stairs|ceiling|corner|lights?|lamps?|air)\b)", re.I)


def place_moves(say, words):
    """The places a sentence really puts the scene in: [(position, id, goes)], goes=True when "you" walk there.
    A mention moves the scene when the sentence is something you do there ("You open the pantry door", "You grab
    the vests in the driver's cab") or starts with the place ("The dining car is silent", "In the basement, ...").
    Never a person's word ("the passenger"), something of someone ("the passenger's bag"), an object with "a"
    ("a luggage rack"), a word used as a name for something else ("the power box"), a place still ahead or only
    talked about ("The engine room is next", "She tells you to head down to the basement")."""
    out = []
    for sentence in re.split(r'(?<=[.!?])\s+', str(say or '')):
        low = sentence.lower()
        you = re.match(r'\s*you\b(?!r)', low) is not None
        if NOT_YET.search(sentence):
            continue
        for pid, ws in words.items():
            for w in sorted(ws, key=len, reverse=True):
                m = re.search(r'\b' + re.escape(w) + r'(?=s?\b)', low)
                if not m:
                    continue
                pos = m.start()
                after = low[m.end():]
                before = low[:pos]
                if re.match(r"s?['’]s\b", after) or re.search(r'\b(?:a|an|another|any|every|some)\s+$', before):
                    break
                if not FOLLOW.match(after):
                    break                       # "the power box", "the board game": the word names a thing here
                lead = not re.search(r'[a-z]', re.sub(r'^\s*(?:the|this|that|inside|in|inside the|in the)\b', '', before).strip())
                if you or lead:
                    out.append((pos, pid, bool(you and GOES.match(low.strip()))))
                break
    return sorted(out)


def resolve_place(name, plan_places):
    """A chapter's place as the writer called it ("engine_room", "passenger_cabin") to a place id ("driver_cab")."""
    ids = [p['id'] for p in plan_places]
    key = re.sub(r'[^a-z0-9]+', '_', str(name or '').lower()).strip('_')
    if not key:
        return None
    if key in ids:
        return key
    bare = re.sub(r'^the_', '', key)
    for p in plan_places:
        names = {re.sub(r'^the_', '', re.sub(r'[^a-z0-9]+', '_', str(p.get('name') or '').lower()).strip('_')), p['id']}
        if bare in names:
            return p['id']
    tokens = set(bare.split('_')) - GENERIC
    best, score = None, 0
    for p in plan_places:
        own = set(re.findall(r'[a-z]+', (p['id'].replace('_', ' ') + ' ' + str(p.get('name') or '')).lower())) - GENERIC
        common = len(tokens & own)
        if common > score:
            best, score = p['id'], common
    return best


def places(shots, plan_places, chapters=None):
    """Every shot happens in its chapter's place (26 Nov owner: [request]): a title card
    opens the chapter in its place; a sentence moves the scene only when it really is there (place_moves); "you walk
    into the X" moves the chapter on; a detour ("you grab the vests in the driver's cab") lasts until your next
    action, which is back in the chapter's place. The writer's own place per shot is used only when the chapter has
    none this code knows. Returns how many shots moved."""
    if not plan_places:
        return 0
    words = place_words(plan_places)
    ids = [p['id'] for p in plan_places]
    homes = [resolve_place((c or {}).get('place'), plan_places) for c in chapters or []]
    first = ids[0]
    moved = 0
    here = None
    home = None
    chapter = -1
    for index, shot in enumerate(shots):
        if shot.get('given') and shot.get('place') in ids:
            here = shot['place']        # 28 Nov: a script Claude wrote names each shot's place; the roof stays the roof
            continue
        if shot.get('kind') == 'title' and homes:
            chapter += 1
            if chapter < len(homes) and homes[chapter] and (here is None or chapter == 0 or homes[chapter] == here or told_there(shots, index, homes[chapter], words)):
                home = here = homes[chapter]
            # else the chapter goes on where the story is (27 Nov "The Lever and Tarp": the whole story stays at one
            # gate, yet chapters 4-7 jumped to a roadside, a bridge deck and a living room no sentence went to)
        if shot.get('kind') in ('card', 'title'):
            if here:
                if shot.get('place') != here:
                    moved += 1
                shot['place'] = here
            continue
        if shot.get('travel'):
            here = shot.get('place')          # a walk already cut in two keeps its two places
            continue
        given = shot.get('place') if shot.get('place') in ids else None
        if here is None:
            # the opening: where the writer starts it, else the first chapter's place
            here = given if given and shot.get('place_given') is not False else (next((h for h in homes if h), None) or first)
            home = here
        hits = place_moves(shot.get('say'), words)
        you = re.match(r'\s*you\b(?!r)', str(shot.get('say') or ''), re.I) is not None
        if hits:
            # "from the pantry back to the food court": the last place named is where it ends up
            new = hits[-1][1]
            if hits[-1][2]:
                home = new                    # you walked there: the chapter goes on there
        elif not homes or (chapter >= 0 and chapter < len(homes) and not homes[chapter]):
            new = (here if shot.get('place_given') is False else given) or here or first   # no known chapter place
        elif you and home:
            new = home                        # your next action is back where the chapter is
        else:
            new = here                        # a result or a look stays where it was
        if new != shot.get('place'):
            moved += 1
            shot['place'] = new
        here = new
    # one picture somewhere else between two in the same place is a jump, not a visit, unless you walk there
    pictures = [i for i, x in enumerate(shots) if x.get('kind') not in ('card', 'title')]
    for a, b, c in zip(pictures, pictures[1:], pictures[2:]):
        mid = shots[b]
        if shots[a].get('place') == shots[c].get('place') != mid.get('place') and not mid.get('travel') and not mid.get('given') \
                and not any(goes for _, _, goes in place_moves(mid.get('say'), words)):
            mid['place'] = shots[a]['place']
            moved += 1
    return moved


def told_there(shots, title, place, words):
    """True when the chapter that opens at shots[title] is told in `place`: its title or one of its first sentences
    names it, or a sentence of the chapter goes there."""
    for k in range(title, len(shots)):
        shot = shots[k]
        if k > title and shot.get('kind') == 'title':
            break
        say = shot.get('say') or ''
        if any(pid == place for _, pid in named_places(say, words)) and (k - title <= 4 or any(pid == place and goes for _, pid, goes in place_moves(say, words))):
            return True
    return False


GOING = re.compile(r"\b(?:to|into|towards?|back to|back into|over to|across to|through to|down to|up to|out to)\s+(?:the\s+|your\s+)?([a-z ]{3,40})", re.I)


def travel(shots, plan_places):
    """A walk or a carry whose sentence goes to another place is seen leaving here and arriving there: the shot is cut
    in two, the first half walking out of the frame in the old place, the second half walking in, in the new one."""
    if not plan_places:
        return shots
    words = place_words(plan_places)
    out = []
    here = None
    for shot in shots:
        if shot.get('kind') in ('card', 'title', 'insert', 'close') or shot.get('travel'):
            out.append(shot)               # (a shot already cut in two stays as it is: the passes can run again)
            here = shot.get('place') if shot.get('kind') not in ('card', 'title') else here
            continue
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        go = GOING.search(shot.get('say') or '')
        dest = None
        if go and main and main.get('action') in TRAVEL:
            hit = named_places(go.group(0), words)
            dest = hit[0][1] if hit else None
        start = here if here and here != shot.get('place') else None
        if dest and dest == shot.get('place') and start:
            # the sentence goes from the last place into this one
            pass
        elif dest and dest != shot.get('place'):
            start = shot.get('place')
        else:
            start = None
        if dest and start and start != dest and len(shot.get('actors') or []) <= 2:
            leave = dict(shot, place=start, kind='wide', actors=[dict(a) for a in shot['actors']], travel='leave')
            arrive = dict(shot, place=dest, kind='wide', actors=[dict(a) for a in shot['actors']], travel='arrive', say='')
            for a in leave['actors']:
                face = -1 if a.get('face') == 'left' else 1
                a['x'], a['to'] = (.45, 1.12) if face > 0 else (.55, -.12)
            for a in arrive['actors']:
                face = -1 if a.get('face') == 'left' else 1
                a['x'], a['to'] = (-.12, .45) if face > 0 else (1.12, .55)
                if a.get('hold') == 'pick':
                    a['hold'] = 'hold'
            for a in leave['actors']:
                if a.get('hold') == 'drop':
                    a['hold'] = 'hold'
            leave.pop('moving', None)
            arrive.pop('fx', None)
            out.extend([leave, arrive])
            here = dest
            continue
        out.append(shot)
        here = shot.get('place')
    return out


def split_times(shots):
    """Shots cut in two by travel() share their start and end; the halves get half the time each (called after timing)."""
    i = 0
    while i < len(shots) - 1:
        a, b = shots[i], shots[i + 1]
        if a.get('travel') == 'leave' and b.get('travel') == 'arrive' and a.get('start') == b.get('start'):
            mid = (a['start'] + a['end']) / 2
            a['end'] = b['start'] = round(mid, 3)
            i += 2
            continue
        i += 1
    return shots


# ------------------------------------------------------------------ beats

LATCH = re.compile(r"\b(handle|knob|latch|lock|locks|unlock\w*|padlock|key|bolt|deadbolt|switch|button|catch|clasp|buckle|seal|lid|cap|valve|dial)\b", re.I)
DOOR = re.compile(r"\b(door|doors|gate|hatch|shutter|cupboard|cabinet|locker|fridge|freezer|drawer|panel|cover)\b", re.I)
SOUNDS = dict(cloth='rustle', glass='clink', metal='clank', wood='knock_wood', plastic='thock', paper='paper')
WORDS = dict(cloth='FWUMP', glass='CLINK', metal='CLANK', wood='THUNK', plastic='THOCK', paper='THUD')


def beat(t, mark, sound=None, word=None, at='hand', size=1., seconds=None):
    out = dict(t=round(max(0., t), 3), mark=mark, at=at, size=size)
    if sound:
        out['sound'] = sound
    if word:
        out['word'] = word
    if seconds:
        out['seconds'] = round(seconds, 2)
    return out


def steps(action, length, start=0.):
    """Footfalls of a walk cycle: the rig's legs swing with sin(2 pi f t); a foot lands where the swing turns."""
    f = rig.GAIT_FREQ.get(action, .95)
    out = []
    k = 0
    while True:
        t = (k / 2 + .25) / f
        if t >= length - .05:
            break
        if t >= start:
            out.append(t)
        k += 1
    return out


def beats(shot, action, length):
    """The contact moments of the main character's movement in one shot (seconds from its start), each with a drawn
    mark, a sound and, for the one that matters, a word drawn on screen. Nothing for a still or a thinking pose."""
    say = shot.get('say') or ''
    main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), {})
    prop = main.get('prop') or 'none'
    material = main.get('material') or (material_of(prop) if prop != 'none' else None)
    hold = main.get('hold')
    kind = shot.get('kind')
    out = []
    latch = LATCH.search(say)
    door = DOOR.search(say)
    if kind == 'insert':
        what = ' '.join(str(shot.get(k) or '') for k in ('insert_what', 'insert', 'label')).replace('_', ' ').replace('-', ' ')
        turns = re.search(r"\b(handle|knob|key|dial|valve|lock|latch|wheel|tap|switch)\b", what + ' ' + say, re.I)
        if shot.get('hand') or latch or turns or re.search(r"\bclick\w*", say, re.I):
            word = 'CLICK' if latch or turns or re.search(r"\bclick\w*", say, re.I) else 'CLACK'
            b = beat(min(length * .45, .9), 'click', 'latch' if word == 'CLICK' else 'click', word, at='centre', size=1.6)
            if turns and re.search(r"\b(handle|knob|key|dial|valve|wheel|tap)\b", what + ' ' + say, re.I):
                b['turn'] = True
                # a round knob turning cannot be seen: a curved arrow goes round it as it turns
                out.append(dict(beat(max(0., b['t'] - .3), 'turn', None, None, at='centre', size=2.2), life=.75))
            out.append(b)
        return out
    if kind in ('card', 'title') or not main:
        return out
    close = kind == 'close'
    if latch and action not in ('pull', 'push', 'crank', 'reach', 'knock', 'swing') and re.search(r"\b(try|tries|turn\w*|twist\w*|rattl\w*|jiggl\w*|test\w*|check\w*|grab\w*|yank\w*)\b", say, re.I):
        stuck = re.search(r"\b(not|won't|doesn't|does not|locked|stuck|jammed|nothing)\b", say, re.I)
        out.append(beat(.4, 'click', 'latch', 'RATTLE' if stuck else 'CLICK', at='hand' if not close else 'scene', size=1.))
        if stuck:
            out.append(beat(.62, 'none', 'latch'))
        return out
    if prop in ('flashlight', 'torch', 'lantern', 'phone') and re.search(r"\b(blink\w*|flash\w*|signal\w*|switch\w* (it )?on|turn\w* (it )?on|shine\w*|flicker\w*)\b", say, re.I):
        n = 3 if re.search(r"\b(one, two, three|three times|three)\b", say, re.I) else 2 if re.search(r"\b(twice|two)\b", say, re.I) else 1
        switch = re.search(r"\b(switch\w*|turn\w*|flick\w*|click\w*) (it |the \w+ |your \w+ |\w+ )?on\b|\b(switch|turn|flick|click)\w* on\b", say, re.I)
        for k in range(n):
            out.append(dict(beat(.35 + k * .55, 'flash', 'click', 'CLICK' if switch and k == 0 else None, at='hand', size=1.1), life=.3))
        return out
    if action in TRAVEL and not close:
        run = action == 'run'
        for t in steps(action, length):
            out.append(beat(t, 'dust' if run else 'step', 'step_run' if run else ('step_soft' if action == 'sneak' else 'step'), at='foot', size=.6))
        if prop != 'none' and material == 'glass':
            out.append(beat(length * .5, 'none', 'clink'))
        if hold == 'drop':
            out.append(beat(length * .85, 'puff', SOUNDS.get(material, 'thud'), WORDS.get(material), at='floor', size=1.))
        return out
    if action == 'pick_up':
        grab = min(max(.25, length * .3), 1.2)
        out.append(beat(grab, 'grab', SOUNDS.get(material, 'grab'), None, at='hand', size=.8))
        if prop in ('bottles',):
            out.append(beat(grab + .15, 'none', 'clink'))
        return out
    if action == 'put_down':
        down = min(max(.25, length * .3), 1.2)
        out.append(beat(down, 'puff', SOUNDS.get(material, 'thud'), WORDS.get(material, 'THUD'), at='floor', size=1.))
        return out
    if action == 'lift':
        out.append(beat(.8, 'strain', 'heave', None, at='hand', size=.9))
        if hold in ('drop',) or re.search(r'\b(stack|pile|onto|on top)\b', say, re.I):
            out.append(beat(min(length - .2, 1.5), 'puff', SOUNDS.get(material, 'thud'), WORDS.get(material, 'THUD'), at='hand', size=.9))
        return out
    if action in ('pull', 'push') and shot.get('moved'):
        # a thing of the place slides along the floor: the strain as it starts, the scrape while it goes, the bump where it stops
        heavy = shot['moved']['kind'] in ('machine', 'shelf', 'sofa', 'table')
        out.append(beat(.3, 'strain', 'heave', None, at='hand', size=1.))
        out.append(beat(.38, 'lines', 'scrape', None, at='hand', size=1., seconds=max(.6, length - .8)))
        if re.search(r"\b(against|into|in front of|under|up to|to the|across)\b", say, re.I):
            out.append(beat(max(.6, length - .4), 'puff', 'thud' if heavy else 'knock_wood', 'THUMP' if heavy else 'THUNK', at='floor', size=1.2))
        return out
    if action in ('pull', 'push'):
        if (latch or door) and re.search(r"\b(kick\w*|slam\w*|bang\w*|hit\w*|ram\w*|smash\w*|shoulder\w*)\b", say, re.I):
            out.append(beat(.45, 'impact', 'thud', 'THUMP', at='hand', size=1.2))
            return out
        if latch or door:
            out.append(beat(.3, 'click', 'latch', 'CLICK', at='hand', size=1.1))
            if door:
                out.append(beat(.55, 'lines', 'creak' if action == 'pull' else 'door_push', None, at='hand', size=1., seconds=min(1.4, max(.6, length - .7))))
            return out
        out.append(beat(.25, 'lines', 'scrape' if prop in ('box', 'chair', 'cart', 'plank', 'none') else SOUNDS.get(material, 'scrape'), None, at='hand', size=1.,
                        seconds=min(2., max(.6, length - .5))))
        if action == 'pull' and re.search(r'\b(tear|rip|peel|tape|yank)\w*', say, re.I):
            out.append(beat(.5, 'burst', 'rip', 'RIIIP', at='hand', size=1.))
        elif action == 'push' and re.search(r'\b(slam|shove|kick|jam|wedge|barricade|block)\w*', say, re.I):
            out.append(beat(min(length - .3, 1.1), 'impact', 'thud', 'THUMP', at='hand', size=1.1))
        return out
    if action == 'kick':
        hit = .72
        word = 'BANG' if door or latch else 'THUMP'
        out.append(beat(hit, 'impact', 'thud', word, at='foot', size=1.2))
        if door and length > 1.6:
            out.append(beat(hit + .2, 'lines', 'door_push', None, at='foot', size=1., seconds=min(1.2, length - hit - .3)))
        return out
    if action == 'crank':
        if latch:
            out.append(beat(.35, 'click', 'latch', 'CLICK', at='hand', size=1.))
        n = 0
        t = .4
        while t < length - .2 and n < 6:
            out.append(beat(t, 'turn', 'squeak' if re.search(r'\b(valve|wheel|crank|tap|bolt|screw)\w*', say, re.I) else 'ratchet', None, at='hand', size=.8))
            t += 1 / .9
            n += 1
        return out
    if action == 'knock':
        n = 0
        t = .25
        while t < length - .1 and n < 6:
            out.append(beat(t, 'impact', 'knock', 'KNOCK' if n == 0 else None, at='hand', size=.8))
            t += .5
            n += 1
        return out
    if action == 'swing':
        t = .55
        n = 0
        while t < length - .1 and n < 4:
            out.append(beat(t, 'impact', 'clang' if re.search(r'\b(metal|pipe|lock|chain|steel|bolt|glass)\b', say, re.I) else 'thud', 'BANG' if n == 0 else None, at='hand', size=1.2))
            t += 1 / .9
            n += 1
        return out
    if action == 'throw':
        out.append(beat(length * .47, 'whoosh', 'whoosh', None, at='hand', size=1.))
        return out
    if action in ('drink', 'eat'):
        if re.search(r"\b(not|never|cannot|can't|don't|won't|no)\b", say, re.I):
            return out                       # "You cannot drink that": no gulp
        t = .62
        n = 0
        while t < length - .2 and n < 3:
            out.append(beat(t, 'none', 'gulp' if action == 'drink' else 'crunch', ('GULP' if action == 'drink' else 'CRUNCH') if n == 0 else None, at='head', size=.7))
            t += 2.5
            n += 1
        return out
    if action == 'write':
        out.append(beat(.3, 'scribble', 'scribble', None, at='hand', size=.8, seconds=min(2.5, max(.5, length - .6))))
        return out
    if action == 'type':
        out.append(beat(.2, 'none', 'typing', None, seconds=min(3., max(.5, length - .4))))
        return out
    if action == 'reach' and (latch or door):
        stuck = re.search(r"\b(not|won't|doesn't|does not|locked|stuck|jammed|nothing)\b", say, re.I)
        out.append(beat(.5, 'click', 'latch', 'RATTLE' if stuck else 'CLICK', at='hand', size=1.))
        if stuck:
            out.append(beat(.72, 'none', 'latch'))
        return out
    if action == 'climb':
        t = .3
        while t < length - .1:
            out.append(beat(t, 'none', 'clank_light'))
            t += 1 / .9 / 2
        return out
    if action == 'fall':
        out.append(beat(.5, 'impact', 'thud', 'OOF', at='body', size=1.3))
        return out
    if action == 'jump':
        out.append(beat(1.25, 'dust', 'step_run', None, at='foot', size=.8))
        return out
    if action in MORE_BEATS:
        return more_beats(say, action, length, prop, material, out)
    if re.search(r"\b(put\w* on|zip\w* up|pull\w* on|wrap\w* (yourself|it|a)|wear\w*|button\w* up|tie\w* (your|the) (shoe|lace|scarf))\b", say, re.I) and kind != 'close':
        out.append(beat(.3, 'grab', 'rustle', None, at='hand', size=.9))
        out.append(beat(.9, 'grab', 'rustle', None, at='hand', size=.7))
        return out
    if action in ('think', 'idle', 'stare', 'point', 'look_around') and re.search(r"\b(idea|realiz\w*|figure\w* out|you know exactly|remember\w*|you notice|you spot|then it hits you|that's it|clever|trick)\b", say, re.I):
        out.append(beat(.25, 'bulb', 'ding', None, at='head', size=1.))
        return out
    if action in ('panic', 'scream'):
        out.append(beat(.2, 'shock', None, None, at='head', size=1.))
        return out
    if action in ('sit',):
        out.append(beat(.15, 'none', 'rustle'))
        return out
    if action in ('celebrate', 'cheer'):
        out.append(beat(.3, 'shine', None, None, at='head', size=1.))
        return out
    return out



def _every(first, step, length, n=6, end=.1):
    t, k = first, 0
    while t < length - end and k < n:
        yield k, t
        t += step
        k += 1


def more_beats(say, action, length, prop, material, out):
    """The contact moments of the 25 Nov actions, timed to their pose cycles in stickman_rig.more_pose()."""
    if action == 'clap':
        for k, t in _every(1 / 3.6, 1 / 3.6, length, 8):
            out.append(beat(t, 'impact', 'thock', 'CLAP' if k == 0 else None, at='hand', size=.5))
    elif action == 'punch':
        for k, t in _every(.25 / 1.6, .5 / 1.6, length, 6):
            out.append(beat(t, 'impact', 'thud', 'POW' if k == 0 else None, at='hand', size=.9))
    elif action == 'high_five':
        out.append(beat(.45, 'impact', 'thock', 'SLAP', at='hand', size=.9))
    elif action in ('sweep', 'dig', 'saw'):
        f = dict(sweep=1.1, dig=.7, saw=1.6)[action]
        for k, t in _every(.25 / f, 1 / f, length, 6):
            out.append(beat(t, 'dust' if action != 'saw' else 'lines', dict(sweep='rustle', dig='scrape', saw='scrape')[action],
                            ('SHHK' if action == 'sweep' else 'CHUNK' if action == 'dig' else 'RRRK') if k == 0 else None,
                            at='floor' if action != 'saw' else 'hand', size=.7, seconds=.5 if action == 'saw' else None))
    elif action == 'stir':
        for k, t in _every(.3, 1 / .9, length, 4):
            out.append(beat(t, 'turn', 'clink' if prop in ('spoon', 'pot', 'none') else 'thock', None, at='hand', size=.7))
    elif action == 'pour':
        out.append(beat(.8, 'splash', 'pour', 'GLUG', at='hand', size=.8, seconds=max(.6, length - 1.)))
    elif action == 'paint':
        out.append(beat(.3, 'scribble', 'rustle', None, at='hand', size=.9, seconds=min(2.5, max(.5, length - .6))))
    elif action == 'slice':
        for k, t in _every(.1, 1 / 2.5, length, 8):
            out.append(beat(t, 'none', 'knock_wood', 'CHOP' if k == 0 else None, at='hand', size=.6))
    elif action == 'fish':
        out.append(beat(.85, 'whoosh', 'whoosh', None, at='hand', size=1.))
        if length > 1.6:
            out.append(beat(min(length - .3, 1.5), 'splash', 'splash', 'PLOP', at='scene', size=.7))
    elif action in ('row', 'drum'):
        f = .7 if action == 'row' else 2.2
        for k, t in _every(.25 / f, (1 if action == 'row' else .5) / f, length, 8):
            out.append(beat(t, 'splash' if action == 'row' else 'impact', 'splash' if action == 'row' else 'knock', ('SPLOSH' if action == 'row' else 'BA-DUM') if k == 0 else None,
                            at='hand', size=.6))
    elif action == 'photo':
        out.append(beat(min(.6, length * .4), 'flash', 'click', 'CLICK', at='hand', size=1.))
    elif action in ('strum', 'sing'):
        out.append(beat(.2, 'note', None, None, at='head' if action == 'sing' else 'hand', size=1., seconds=max(.8, length - .3)))
    elif action in ('sneeze', 'cough'):
        cycle = 2.2 if action == 'sneeze' else 1.1
        for k, t in _every(cycle * (.47 if action == 'sneeze' else .1), cycle, length, 3):
            out.append(beat(t, 'puff', 'whoosh' if action == 'sneeze' else 'thud', ('ACHOO!' if action == 'sneeze' else 'KOFF') if k == 0 else None, at='head', size=.6))
    elif action == 'yawn':
        out.append(beat(.6, 'none', 'whoosh', 'YAWN', at='head', size=.6))
    elif action == 'blow':
        out.append(beat(.3, 'whoosh', 'whoosh', 'FWOO', at='head', size=.7))
    elif action in ('jumping_jack', 'tantrum', 'march'):
        f = dict(jumping_jack=1.2, tantrum=3., march=1.)[action]
        for k, t in _every(.5 / f, 1 / f if action == 'jumping_jack' else .5 / f, length, 8):
            out.append(beat(t, 'dust', 'step_run' if action != 'march' else 'step', 'STOMP' if action == 'tantrum' and k == 0 else None, at='foot', size=.5))
    elif action == 'tap_foot':
        for k, t in _every(.25 / 2.2, 1 / 2.2, length, 8):
            out.append(beat(t, 'none', 'step_soft', None, at='foot', size=.4))
    elif action in ('gasp', 'cover_ears', 'cover_eyes'):
        out.append(beat(.15, 'shock', None, None, at='head', size=1.))
    elif action in ('wipe_brow', 'fan_self'):
        out.append(beat(.3, 'sweat', None, None, at='head', size=.9, seconds=1.2))
    elif action in ('scratch_head', 'check_watch'):
        out.append(beat(.4, 'question' if action == 'scratch_head' else 'none', 'rustle' if action == 'scratch_head' else 'click', None, at='head', size=.9))
    elif action in ('hug', 'pray', 'meditate'):
        out.append(beat(.5, 'heart' if action == 'hug' else 'shine', 'rustle' if action == 'hug' else None, None, at='head', size=.9))
    elif action in ('fist_pump', 'flex', 'salute'):
        out.append(beat(.35, 'shine', None, None, at='head', size=.9))
    elif action == 'twirl':
        out.append(beat(.2, 'dizzy', 'whoosh', None, at='head', size=.9, seconds=max(.8, length - .4)))
    elif action == 'shake_fist':
        out.append(beat(.2, 'fume', None, None, at='head', size=.9, seconds=max(.8, length - .4)))
    elif action == 'drive':
        out.append(beat(.2, 'none', 'engine', None, seconds=max(.6, length - .3)))
    return out


MORE_BEATS = ('clap', 'punch', 'high_five', 'sweep', 'dig', 'saw', 'stir', 'pour', 'paint', 'slice', 'fish', 'row', 'drum', 'photo', 'strum',
              'sing', 'sneeze', 'cough', 'yawn', 'blow', 'jumping_jack', 'tantrum', 'march', 'tap_foot', 'gasp', 'cover_ears', 'cover_eyes',
              'wipe_brow', 'fan_self', 'scratch_head', 'check_watch', 'hug', 'pray', 'meditate', 'fist_pump', 'flex', 'salute', 'twirl',
              'shake_fist', 'drive')


# ------------------------------------------------------------------ objects of the place that move

FURNITURE = (
    (r'tables?|desks?|counters?|workbench(es)?', 'table'),
    (r'sofas?|couch(es)?|benches|bench|armchairs?', 'sofa'),
    (r'shelves|shelf|shelving|bookcases?|racks?|cabinets?|lockers?|wardrobes?', 'shelf'),
    (r'vending machines?|fridges?|freezers?|machines?|coolers?', 'machine'),
    (r'carts?|trolleys?|wheelchairs?', 'cart'),
    (r'crates?|boxes|box|barrels?|drums?|pallets?|bins?|trash cans?|dumpsters?', 'box'),
    (r'bags?|sacks?|bundles?|suitcases?|luggage|backpacks?|duffels?|parcels?|packages?|holdalls?', 'bag'),
    (r'chairs?|stools?', 'chair'),
    (r'mattress(es)?|beds?', 'sofa'),
)
SHOVE = re.compile(r"\b(push\w*|shov\w*|slid\w*|drag\w*|pull\w*|haul\w*|barricad\w*|block\w*|wedg\w*|mov\w*|roll\w*|tip\w*|tow(?!ards?\b)\w*|heav(?:e|es|ed|ing)|scoot\w*|nudg\w*|jam\w*)\b", re.I)


def moved_object(shot, action):
    """What a push or a pull moves along the floor: the table to the door, the cart down the aisle (24 Nov: [request]). The renderer cuts it out of the painting when the place was

    measured with it, else draws one."""
    say = shot.get('say') or ''
    if action not in ('push', 'pull', 'hold', 'carry', 'walk', 'idle', 'stare', 'lift') or shot.get('kind') in ('card', 'title', 'insert', 'close'):
        return None
    verb = SHOVE.search(say)
    if not verb:
        return None
    if action not in ('push', 'pull'):
        # "you roll the heavy cart into the corner" was written as holding it: it is a push (a drag is a pull)
        action = 'pull' if re.match(r'(drag|pull|haul|tow)', verb.group(1), re.I) else 'push'
    tail = say[verb.start():]
    best = None
    for pattern, kind in FURNITURE:
        m = re.search(r'\b(' + pattern + r')\b', tail, re.I)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), kind, m.group(1).lower())
    if not best or LATCH.search(say[:verb.end() + 30]) and DOOR.search(say[:verb.end() + 30]) and best[0] > 30:
        return None
    if re.search(r"\b(tip|crowbar|crow bar|pry ?bar|lever|blade|wedge|bar)\b", tail[:best[0]], re.I):
        return None             # 28 Nov: "You slide the metal tip under the edge of the crate" levers it with the bar in hand
    return dict(kind=best[1], noun=singular(best[2]), way='push' if action == 'push' else 'pull')


def singular(noun):
    last = noun.split()[-1]
    for end, rep in (('shelves', 'shelf'), ('ves', 'f'), ('ches', 'ch'), ('shes', 'sh'), ('xes', 'x'), ('sses', 'ss'), ('ies', 'y'), ('s', '')):
        if last.endswith(end) and len(last) > len(end) + 1:
            last = last[:-len(end)] + rep
            break
    return ' '.join(noun.split()[:-1] + [last])


def mark_moves(shots, action_of=None):
    """Mark the shots whose push or pull moves a thing of the place."""
    for shot in shots:
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        if not main:
            continue
        action = action_of(main.get('action')) if action_of else main.get('action')
        if shot.get('given') and action not in ('push', 'pull', 'kick'):
            shot.pop('moved', None)     # 29 Nov wedding: "the waiters carry every bread roll to the tables" pushed a table
            continue
        found = moved_object(shot, action)
        if found:
            shot['moved'] = found
            main['action'] = found['way']
            if shot.get('kind') in ('medium', 'top', 'crowd', 'pov'):
                shot['kind'] = 'wide'           # the whole slide is seen
            main.pop('to', None)
            main['prop'] = 'none'
            main.pop('hold', None)
        else:
            shot.pop('moved', None)
    return shots


OPENS = re.compile(r"\b(open\w*|unlock\w* and open\w*|pull\w* open|push\w* open|swing\w* open|slid\w* open|pri\w* open|pry\w* open)\b[^.]*\b(door|doors|gate|hatch|cupboard|locker|fridge|freezer|cabinet|closet|shutter)\b|"
                   r"\b(door|doors|gate|hatch|cupboard|locker|fridge|freezer|cabinet|closet)\s+(?:(?:is|are|was|were|keeps|starts)\s+)?(?:suddenly\s+|slowly\s+)?"
                   r"(swing\w*|slid\w*|creak\w*|pop\w*|click\w*|fall\w*|blow\w*|blew|burst\w*|fl(?:y|ies|ew|ying)|bang\w*|crash\w*|slam\w*)\s+open\b", re.I)
# 26 Nov: "The wind pushes the door back and forth" — the door itself bangs to and fro (the hero only watched)
SWINGS = re.compile(r"\b(door|doors|gate|shutter|hatch)\b[^.]{0,40}\b(back and forth|to and fro|bang\w*|rattl\w*|flapp\w*|swing\w* (?:back|in the wind))|"
                    r"\b(wind|storm|gust\w*)\b[^.]{0,30}\b(push\w*|bang\w*|rattl\w*|slam\w*|shak\w*)\b[^.]{0,20}\b(door|doors|gate|shutter)\b", re.I)
# a thing of the place falls, collapses or tips over: the drawn thing itself does
FALLS = re.compile(r"\b(shelf|shelves|bookcase|bookshelf|rack|lamp|ladder|stack|pile|tower|cabinet|chair|picture|painting|sign|crate|box|boxes|"
                   r"wardrobe|mirror|clock|plant|statue|tv|television|cart|trolley|table|bin|barrel|drum|board)\b[^.]{0,30}?\b"
                   r"(gives? way|gave way|collaps\w*|falls?(?! asleep)|fell|toppl\w*|tips? over|tipped over|crash\w* (?:down|to the floor|over)|comes? down|came down|tumbl\w*|keel\w* over)", re.I)
FALL_KIND = dict(shelf='shelf', shelves='shelf', bookcase='shelf', bookshelf='shelf', rack='shelf', cabinet='shelf', wardrobe='shelf', chair='chair',
                 cart='cart', trolley='cart', table='table', crate='box', box='box', boxes='box', bin='box', barrel='box', drum='box', stack='box', pile='box')
CLOSES = re.compile(r"\b(clos\w*|shut\w*|slam\w*)\b[^.]*\b(door|doors|gate|hatch|cupboard|locker|fridge|freezer|cabinet|closet)\b|"
                    r"\b(door|doors|gate|hatch)\s+(slams?|swings?|clicks?)\s+shut\b", re.I)


def mark_doors(shots, action_of=None):
    """A sentence that opens or shuts a door of the place: the painted door itself swings (the renderer finds it in the
    measured painting) and stays that way for the rest of the video."""
    for shot in shots:
        if shot.get('kind') in ('card', 'title', 'insert') or shot.get('moved'):
            continue
        say = shot.get('say') or ''
        if shot.get('kind') == 'close':
            if not SWINGS.search(say) and not (OPENS.search(say) and not re.search(r"\byou\b", say, re.I)):
                continue
            shot['kind'] = 'wide'           # the door that bangs in the wind is the event: it is seen, not his face
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        if SWINGS.search(say):
            shot['door'] = 'swing'
        elif OPENS.search(say) and not re.search(r"\b(not|won't|doesn't|cannot|can't|never)\b", say, re.I):
            shot['door'] = 'open'
        elif CLOSES.search(say) and not re.search(r"\b(not|won't|doesn't|cannot|can't|never)\b", say, re.I):
            shot['door'] = 'close'
        else:
            shot.pop('door', None)
            continue
        yours = re.search(r"\byou\b[^.]*\b(open|close|shut|slam|push|pull|kick|unlock|swing)", say, re.I)
        if main and action_of and action_of(main.get('action')) in ('idle', 'stare', 'look_around', 'walk', 'think'):
            if yours:
                main['action'] = 'pull' if shot['door'] == 'open' else 'push'
            else:
                main.update(action='stare', expression='surprised')      # the wind does it: he watches it happen
    return shots


def mark_falls(shots, action_of=None):
    """A sentence where a thing of the place falls ("A shelf in the hallway gives way"): that thing tips over in the
    picture and stays down; the hero, when he does nothing himself, flinches at it (26 Nov: he stood still while the
    narrator described the collapse). Returns how many shots got a fall."""
    n = 0
    for shot in shots:
        if shot.get('kind') in ('card', 'title', 'insert') or shot.get('moved') or shot.get('door'):
            continue
        m = FALLS.search(shot.get('say') or '')
        if not m or re.search(r"\b(not|almost|nearly|won't|could|might|before it)\b", shot.get('say') or '', re.I):
            continue
        noun = m.group(1).lower()
        shot['topple'] = dict(kind=FALL_KIND.get(noun, noun), noun=noun)
        if shot.get('kind') == 'close':
            shot['kind'] = 'wide'           # the fall is seen whole
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        if main and not re.search(r"\byou\s+\w+", shot.get('say') or '', re.I):
            main.update(action='gasp', expression='scared')
            main.pop('to', None)
        n += 1
    return n


SOUNDISH = re.compile(r"\b(thud|crash|bang|crack|boom|thunder|voice|voices|calls?|crying|cries|screams?|knock\w*|footsteps?|creak\w*|whistl\w*|rattl\w*|hum|noise|sound)\b", re.I)
COLDISH = re.compile(r"\b(cold|freezing|frost|icy|shiver\w*|temperature (?:is )?(?:drop|fall)\w*|chill\w*|draft|draught)\b", re.I)
DARKISH = re.compile(r"\b(power (?:dies|goes out|fails|cuts? out)|lights? (?:go|goes|went) out|everything goes (?:black|dark)|blackout|pitch black)\b", re.I)


def react(shots, action_of=None):
    """A sentence that is an event and not something the hero does: he reacts to that event (listens to a sound,
    shivers in the cold, looks about in the dark) instead of standing about (26 Nov: 13 of 80 shots stood idle while
    the narrator described what happened). Returns how many changed."""
    n = 0
    for shot in shots:
        if shot.get('kind') in ('card', 'title', 'insert') or shot.get('door') or shot.get('topple') or shot.get('moved') or shot.get('given'):
            continue        # 29 Nov wedding: a written look_around became shiver because the kitchen was "cold"
        say = shot.get('say') or ''
        if re.search(r"\byou\s+(?!are\b|feel\b|know\b|realize\w*\b|have\b|need\b)\w+", say, re.I):
            continue
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        if not main or main.get('action') not in ('idle', 'look_around', 'stare', 'think'):
            continue
        before = (main.get('action'), main.get('expression'))
        if DARKISH.search(say):
            main.update(action='look_around', expression='scared')
        elif COLDISH.search(say):
            main.update(action='shiver', expression='worried')
        elif SOUNDISH.search(say):
            main.update(action='listen', expression='worried' if main.get('expression') in (None, 'neutral') else main['expression'])
        n += before != (main.get('action'), main.get('expression'))
    return n


def establish(shots):
    """The first shot in a place the story has just moved to shows the whole place (24 Nov: [request]): a close or medium shot there becomes a wide one. Returns how many changed.
"""
    here, changed = None, 0
    for shot in shots:
        if shot.get('kind') in ('card', 'title', 'insert'):
            continue
        if shot.get('place') != here:
            if here is not None and shot.get('kind') in ('close', 'medium') and shot.get('actors') and not shot.get('controlled'):
                shot['kind'] = 'wide'
                for a in shot['actors']:
                    a.pop('to', None)
                changed += 1
            here = shot.get('place')
    return changed


def smooth_places(shots, plan_places):
    """A shot that jumps to another place and the next one jumps back, with nothing said about going there, stays where
    the story is (the 24 Nov mall script flipped between the cinema and the food court sentence by sentence)."""
    words = place_words(plan_places or [])
    scene = [s for s in shots if s.get('kind') not in ('card', 'title')]
    changed = 0
    for a, b, c in zip(scene, scene[1:], scene[2:]):
        if a.get('place') == c.get('place') != b.get('place') and not place_moves(b.get('say'), words) and not b.get('travel') and not b.get('given'):
            main = next((x for x in b.get('actors') or [] if x.get('who') == 'main'), {})
            if main.get('action') not in TRAVEL:
                b['place'] = a['place']
                changed += 1
    return changed


BIG_PROPS = ('box', 'bucket', 'blanket', 'pillow', 'bottles', 'jug', 'tray', 'plank', 'chair', 'basket', 'bag', 'cart', 'extinguisher', 'ladder', 'pot', 'ice') + tuple(rig.MORE_BIG)


def carry_in(shots):
    """When the hands hold something and the next shot is in another place, he is seen walking in with it first (owner,
    24 Nov: [request])."""
    out = []
    last = None
    for shot in shots:
        if shot.get('kind') in ('card', 'title'):
            out.append(shot)
            continue
        if shot.get('travel') == 'arrive' and out and out[-1].get('travel') == 'arrive' and out[-1].get('place') == shot.get('place'):
            continue                       # never two arrivals in a row
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        prev_main = next((a for a in (last or {}).get('actors') or [] if a.get('who') == 'main'), None) if last else None
        # only what is really carried somewhere (a box, a bucket, curtains), never a notebook into a lift shaft (24 Nov)
        held = lambda m: m and m.get('prop') in BIG_PROPS and m.get('hold') in ('hold', 'pick')
        if last and main and shot.get('place') != last.get('place') and not shot.get('travel') and not last.get('travel') \
                and (held(prev_main) or (main.get('hold') == 'hold' and main.get('prop') in BIG_PROPS)) and shot.get('kind') != 'insert':
            src = prev_main if held(prev_main) else main         # what he brings from the last place, never what he picks up here
            walker = dict(who='main', action='carry' if GRIP.get(src['prop']) in ('two', 'long') else 'walk', prop=src['prop'],
                          material=src.get('material'), hold='hold', expression=main.get('expression', 'determined'))
            if src.get('variant'):
                walker['variant'] = src['variant']
            face = -1 if main.get('face') == 'left' else 1
            walker['x'], walker['to'] = (-.12, .42) if face > 0 else (1.12, .58)
            out.append(dict(say='', kind='wide', place=shot['place'], hud=shot.get('hud'), actors=[walker], travel='arrive', sound='none'))
        out.append(shot)
        if shot.get('kind') not in ('close', 'insert') or shot.get('place') != (last or {}).get('place'):
            last = shot                     # a face close-up between does not empty the hands
    return out


CLOCK = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)|\b(\d{1,2}):(\d{2})\b", re.I)


def clock_minutes(text):
    """Minutes after midnight of each clock time said ("10:00 PM", "6:58 AM", "7:00"), in order."""
    out = []
    for m in CLOCK.finditer(str(text or '')):
        if m.group(1):
            h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3).lower()[0]
            h = h % 12 + (12 if ap == 'p' else 0)
        else:
            h, mi = int(m.group(4)), int(m.group(5))
        if h < 24 and mi < 60:
            out.append(h * 60 + mi)
    return out


def elapsed_counter(shots):
    """A counter that counts up ("HOUR 3", "DAY 12") follows the hour or day the narrator or a card says, from that shot on
    (25 Nov Fire Station: "HOUR 3" stood in the corner while he said "It is hour 12", "Hour 16", "Hour 20", "Hour 24")."""
    changed, now = 0, None
    for shot in shots:
        hud = shot.get('hud') or ''
        m = re.match(r'^\s*(HOUR|DAY|MINUTE|WEEK)\s+(\d+)\s*$', hud, re.I)
        said = [int(x) for x in re.findall(r'\b' + (m.group(1) if m else r'(?:hour|day|minute|week)') + r'\s+(\d+)\b', shot.get('say') or '', re.I)] if m or now else []
        if said and (now is None or max(said) >= now[1]):
            now = ((m.group(1).upper() if m else now[0]), max(said))
        if m and now and m.group(1).upper() == now[0] and int(m.group(2)) < now[1]:
            shot['hud'] = f'{now[0]} {now[1]}'
            changed += 1
    return changed


def clock_counter(shots, plan):
    """A countdown in minutes or hours follows the times the narrator says (24 Nov Short: "MINUTES LEFT: 540" stayed on
    the screen while he said "At 6:58 AM"). The deadline is the last time in the mission."""
    up = elapsed_counter(shots)
    hud = next((s.get('hud') for s in shots if s.get('hud')), '') or ''
    m = re.match(r'^\s*(MINUTES|HOURS|MINS|HRS)\s+LEFT\s*:?\s*(\d+)\s*$', hud, re.I)
    times = clock_minutes(plan.get('mission')) or clock_minutes(plan.get('goal'))
    elapsed = any(re.search(r"\b(at|by|after) (minute|hour) \d+\b", x.get('say') or '', re.I) for x in shots)
    if not m or not (times or elapsed):
        return up
    deadline = times[-1] if times else None
    unit = 60 if m.group(1).upper().startswith('H') else 1
    anchors = [(0, int(m.group(2)) * unit)]
    for i, shot in enumerate(shots):
        said = clock_minutes(shot.get('say'))
        have = re.search(r"\byou (?:have|get|still have)\s+(\d+)\s+(hours?|minutes?)\b", shot.get('say') or '', re.I)
        if have and i:
            anchors.append((i, int(have.group(1)) * (60 if have.group(2).lower().startswith('h') else 1)))   # "you have 9 hours": 540 there
        elif said and shot.get('kind') != 'card' and i and deadline is not None:
            anchors.append((i, (deadline - said[-1]) % (24 * 60)))
        gone = re.search(r"\b(?:at|by|after) (minute|hour) (\d+)\b", shot.get('say') or '', re.I)
        if gone and i:
            # "at minute 18" of a 20-minute countdown: 2 left
            anchors.append((i, max(0, int(m.group(2)) * unit - int(gone.group(2)) * (60 if gone.group(1).lower() == 'hour' else 1))))
    changed = 0
    for i, shot in enumerate(shots):
        # between two times the narrator says, the countdown runs down shot by shot
        before = max((a for a in anchors if a[0] <= i), key=lambda a: a[0])
        after = min((a for a in anchors if a[0] > i), key=lambda a: a[0], default=None)
        left = before[1]
        if after and after[1] < before[1]:
            left = before[1] + (after[1] - before[1]) * (i - before[0]) / (after[0] - before[0])
            left = int(round(left / (10 if left > 60 else 1))) * (10 if left > 60 else 1)
        value = int(left // unit) if unit > 1 else int(left)
        current = f'{m.group(1).upper()} LEFT: {value}'
        if shot.get('hud') and shot['hud'] != current:
            shot['hud'] = current
            changed += 1
    return changed + up


# ------------------------------------------------------------------ the other people the sentences are about

ROLES = (
    (r'driver|bus driver|cab driver|technician|mechanic|repairman|janitor|cleaner|worker|engineer|electrician|plumber|builder', 'worker'),
    (r'guard|security guard|officer|policeman|police officer|cop|ranger', 'guard'),
    (r'doctor|nurse|paramedic|medic', 'doctor'),
    (r'chef|cook|baker', 'chef'),
    (r'soldier', 'soldier'),
    (r'kid|child|boy|girl|toddler|baby', 'kid'),
    (r'old man|old woman|grandpa|grandma|elder', 'elder'),
    (r'passenger|stranger|man|woman|neighbou?r|cashier|clerk|teacher|pilot|captain|customer|visitor|tourist|friend|rescuer|rescue team|firefighter', 'person'),
)
OTHER_POSE = (
    (r"slump\w*|passed out|unconscious|out cold|does not move|doesn't move|limp|collaps\w*", 'slump', 'sleeping'),
    (r"asleep|sleep\w*|snor\w*|dozes?|nods? off", 'sleep', 'sleeping'),
    (r"snaps? (his|her|their) eyes open|wakes?|woke|jolts?|jumps?|startl\w*|gasps?", 'arms_up', 'surprised'),
    (r"grabs?|grips?|holds?|steers?|takes? the wheel|seizes?", 'hold', 'determined'),
    (r"slams? on|brakes?|pulls? (the|a) lever|pushes?|presses?", 'push', 'determined'),
    (r"nods?|agrees?", 'nod', 'happy'),
    (r"thanks?|smiles?|laughs?|cheers?|hugs?", 'cheer', 'happy'),
    (r"asks?|says?|tells?|shouts?|calls?|yells?|explains?", 'talk', 'surprised'),
    (r"points?|shows?", 'point', 'neutral'),
    (r"waits?|stands?|watches?|stares?|looks?", 'stare', 'neutral'),
    (r"walks?|comes?|arrives?|runs?|enters?", 'walk', 'neutral'),
)


def role_in(text):
    """The other person a sentence is about, as an extra kind, with the words that named him."""
    m = re.search(r'\b(?:the|a|an|your|one|every|another)\s+((?:[a-z]+\s+)?(?:' + '|'.join(p for p, _ in ROLES) + r'))s?\b(?![\'\u2019]s\b)', str(text or ''), re.I)   # "the passenger's bag" is no passenger
    if not m:
        return None
    if re.search(r"\b(?:you are|you're|you were|you work as|as)\s*$", str(text)[:m.start()], re.I):
        return None             # "You are a student nurse": that is you, not another person (28 Nov)
    noun = m.group(1).lower()
    for pattern, kind in ROLES:
        if re.search(r'\b(' + pattern + r')$', noun):
            return kind, noun
    return None


FORCE = re.compile(r"\b(push\w*|pull\w*|shov\w*|drag\w*|kick\w*|slam\w*|press\w*|open\w*|wedg\w*|lean\w*|forc\w*|pr[iy]\w*|yank\w*|tug\w*|haul\w*|heav(?:e|es|ed|ing)|ram\w*|barricad\w*|block\w*|jam\w*|lift\w*|tear\w*|rip\w*|clos\w*|shut\w*|bang\w*|knock\w*|turn\w*|twist\w*|crank\w*|roll\w*|tip\w*|move\w*|break\w*|snap\w*|bend\w*|squeez\w*|flip\w*|switch\w*|unplug\w*|plug\w*|stuff\w*|tape\w*|tie\w*|wrap\w*|seal\w*|grab\w*|hold\w*|take\w*|use\w*)\b", re.I)
DRESS = re.compile(r"\b(put\w* on|zip\w* up|pull\w* on|wear\w*|button\w* up)\b", re.I)


def dressing(shots, action_of=None):
    """Putting on a jacket is done with the hands (24 Nov mall: "You put on your jacket" was a thinking pose)."""
    for shot in shots:
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        if main and rig_action(main, action_of) in ('push', 'pull') and not FORCE.search(shot.get('say') or '') and not shot.get('controlled'):
            main['action'] = 'look_around' if re.search(r"\blook\w*\b", shot.get('say') or '', re.I) else 'stare'   # nothing is pushed in "A suitcase hangs on the rack"
            continue
        if main and DRESS.search(shot.get('say') or '') and rig_action(main, action_of) in ('think', 'idle', 'stare', 'look_around'):
            main['action'] = 'reach'
            if shot.get('kind') == 'close':
                shot['kind'] = 'medium'
    return shots


SIT_IN = re.compile(r"\b(?:sit|sits|sitting|climb|climbs|get|gets|curl|curls|hide|hides)\s+(?:down\s+)?(?:inside|in|into|on|onto)\s+(?:the|a|an|your)\s+(?:\w+\s+)?(cart|trolley|crate|box|chair|stool|sofa|couch|bench|tub|bathtub|barrel)\b", re.I)
SIT_KIND = dict(cart='cart', trolley='cart', crate='box', box='box', chair='chair', stool='chair', sofa='sofa', couch='sofa', bench='sofa', tub='box', bathtub='box', barrel='box')


def stage_key_action(shot):
    """Resolve the location and direction that the generic rig action loses."""
    say = shot.get('say') or ''
    main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
    if not main or shot.get('controlled') or shot.get('hands') or shot.get('kind') in ('card', 'title'):
        return
    match = re.match(r"\s*you\s+(?:carefully\s+)?(climb|ascend|descend|walk|go|step)\s+((?:[a-z]+\s+){0,4})(stairs?|steps|staircase|stairwell|ladder|stool)\b", say, re.I)
    if match:
        verb, modifiers, noun = (v.lower() for v in match.groups())
        words = modifiers.split()
        if verb in ('walk', 'go', 'step') and not {'up', 'down', 'onto'}.intersection(words):
            return
        if {'past', 'toward', 'towards', 'beside', 'near', 'under', 'to'}.intersection(words):
            return
        if noun == 'stool' and 'onto' not in words:
            return
        main.update(action='climb', climb_surface=noun if noun in ('ladder', 'stool') else 'stairs',
                    descending=verb == 'descend' or 'down' in modifiers.split())
        main.pop('sit_in', None)
        if main.get('prop') == 'ladder':
            main.update(prop='none')
        shot['kind'] = 'wide'
        return
    found = object_in(say)
    if not found:
        return
    if re.match(r"\s*you (?:find|spot|notice|discover) ", say, re.I) and re.search(r"\bon (?:a|the) shelf\b", say, re.I) and found[0] in rig.BIG:
        shot.update(kind='medium', shelf_prop=found[0])
        main.update(action='point', prop='none', x=.32, face='right')
        main.pop('hold', None)
        main.pop('tool', None)
    elif re.match(r"\s*you (?:grab|take|pull|draw) ", say, re.I) and re.search(r"\bfrom your (?:tool )?belt\b", say, re.I):
        main.update(action='reach', prop=found[0], hold='belt')
        shot['kind'] = 'medium'


def sitting_in(shots, action_of=None):
    """"You sit inside the cart": the cart is drawn under him and he sits in it (24 Nov supermarket: he sat on a box)."""
    for shot in shots:
        m = SIT_IN.search(shot.get('say') or '')
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        if m and main and shot.get('kind') not in ('card', 'title', 'insert'):
            main['sit_in'] = SIT_KIND[m.group(1).lower()]
            main['action'] = 'sit'
            main.pop('to', None)
            if shot.get('kind') == 'close':
                shot['kind'] = 'medium'
    return shots


def others(shots):
    """Show the person the sentence is about (24 Nov bus Short: "The driver is slumped over the wheel" showed only Kip).
    He is drawn in the shot doing what the sentence says, a later "he" or "she" keeps him, and a close-up of a sentence
    about him is on him. Returns how many shots got him."""
    current, place, added = None, None, 0
    story = ' '.join(x.get('say') or '' for x in shots)
    if not re.search(r"\b(zombie\w*|undead|infected|walkers?|the dead)\b", story, re.I) and not any(x.get('given') for x in shots):
        for shot in shots:
            for a in shot.get('actors') or []:
                if a.get('who') == 'extra:zombie':
                    a['who'] = 'extra:person'          # nobody shambles in a story without zombies (24 Nov bus Short)
                    if a.get('action') == 'shamble':
                        a['action'] = 'idle'
            if (shot.get('crowd') or {}).get('kind') == 'zombie':
                shot['crowd']['kind'] = 'person'
    for index, shot in enumerate(shots):
        if shot.get('kind') in ('card', 'title', 'insert') or shot.get('given'):
            continue        # a script Claude wrote names its own people ("never argue with a man who…" is no extra)
        say = shot.get('say') or ''
        if shot.get('place') != place:
            place = shot.get('place')
            current = None if not current or not current.get('stays') else current
        found = role_in(say)
        if found and re.search(r"\b(until|unless|if|when|before|will|would|could|might|waiting for)\b[^.]*\b" + re.escape(found[1].split()[-1]), say, re.I):
            found = None                # "Until the rescue team arrives": not here yet
        if found:
            current = dict(kind=found[0], noun=found[1], stays=True, at=index)
        about = bool(found) or bool(current and index - current.get('at', index) <= 2 and re.match(r"\s*(he|she|his|her|him)\b|\s*they\b", say, re.I)
                                    and (not re.match(r"\s*they\b", say, re.I) or current['noun'].endswith('s') or 'team' in current['noun']))
        if about and current:
            current['at'] = index
        if not current or not about:
            continue
        if current['noun'].split()[-1] in str(shot.get('place') or '').replace('_', ' ').split():
            # the driver's seat was painted with its driver: he is already there, and a drawn second one is not
            shot['actors'] = [a for a in shot.get('actors') or [] if not str(a.get('who', '')).startswith('extra')] or shot.get('actors')
            continue
        extra = next((a for a in shot.get('actors') or [] if str(a.get('who', '')).startswith('extra')), None)
        if found and re.search(r"\b(every|all|no|nobody|none)\b[^.]*\b" + re.escape(found[1].split()[-1]), say, re.I) and not re.search(r"\b(the|a) " + re.escape(found[1].split()[-1]), say, re.I):
            continue                    # "every passenger" is a crowd, not one person
        action, face = 'stare', 'neutral'
        for pattern, act, expr in OTHER_POSE:
            if re.search(r'\b(' + pattern + r')\b', say, re.I):
                action, face = act, expr
                break
        if extra:
            # the writer's extra in a sentence about him is him
            extra.update(who='extra:' + current['kind'], action=action, expression=face, name=current['noun'])
            added += 1
            continue
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        x = .72 if not main or float(main.get('x', .4)) < .5 else .28
        if main and shot.get('kind') != 'close':
            main['x'] = .28 if x > .5 else .72        # the two stand apart, never one over the other
            main.pop('to', None)
        other = dict(who='extra:' + current['kind'], action=action, expression=face, prop='none', x=x, name=current['noun'],
                     face='left' if x > .5 else 'right')
        if shot.get('kind') == 'close':
            # a close-up of a sentence about him is on him
            other['x'] = .5
            shot['actors'] = [other]
        else:
            shot['actors'] = (shot.get('actors') or [])[:3] + [other]
            if main:
                main['face'] = 'right' if x > float(main.get('x', .4)) else 'left'
        added += 1
    for shot in shots:
        # nobody stands on top of anybody: a writer's extra at Kip's spot moves to the other side
        if shot.get('kind') in ('card', 'title', 'insert', 'close', 'crowd'):
            continue
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        for a in shot.get('actors') or []:
            if main and a is not main and abs(float(a.get('x', .5)) - float(main.get('x', .5))) < .28 and a.get('to') is None and main.get('to') is None:
                mx = float(main.get('x', .5))
                a['x'] = mx + .36 if mx < .5 else mx - .36
                a['face'] = 'left' if a['x'] > mx else 'right'
    return added


ANIMAL_WORDS = ((r'goats?|kid goats?|billy goats?', 'goat'), (r'sheep|lambs?|ewes?|rams?', 'sheep'), (r'cows?|cattle|calf|calves|bulls?|oxen|ox', 'cow'),
                (r'pigs?|piglets?|hogs?|boars?', 'pig'), (r'horses?|ponies|pony|foals?|donkeys?|mules?', 'horse'), (r'rabbits?|bunny|bunnies|hares?', 'rabbit'),
                (r'chickens?|hens?|roosters?|chicks?', 'chicken'), (r'ducks?|ducklings?|geese|goose', 'duck'),
                (r'pigeons?|birds?|flock|seagulls?|gulls?|crows?', 'bird'), (r'cats?|kittens?', 'cat'),
                (r'dogs?|puppies|puppy|pack of dogs|retrievers?|labradors?|terriers?|spaniels?|collies?|sheepdogs?|poodles?|huskies|husky|beagles?|dachshunds?', 'dog'), (r'mice|mouse|rats?', 'mouse'))
GONE = re.compile(r"\b(last \w+ (flies|runs|walks|goes|is) (out|through|away|off)|all (gone|out)|(fly|flies|flew|run|ran) (out|away)|empty again)\b", re.I)


def animals(shots):
    """Animals the story is about are seen (24 Nov: a Short about 400 pigeons showed none): from the sentence that
    brings them in, a flock of them is in every shot of that place until a sentence sends them out."""
    current, added = None, 0
    for shot in shots:
        if shot.get('kind') in ('card', 'title', 'insert') or shot.get('given'):
            continue        # 29 Nov library: "Birds of the River Valley" (a book) filled the store room with pigeons
        say = shot.get('say') or ''
        # a title or a kind of book is not an animal in the room: "Birds of the River Valley", "bird books", "a book about dogs"
        say = re.sub(r"\b[A-Z][a-z]+(?:\s+(?:of|the|and|in|on|[A-Z][a-z]+))+\b", ' ', say)
        say = re.sub(r"\b(\w+)\s+(books?|magazines?|posters?|pictures?|photos?|stickers?|toys?|stamps?|cards?|songs?)\b|\b(books?|films?|pictures?|songs?) (?:about|of) (?:the )?\w+\b", ' ', say, flags=re.I)
        for pattern, kind in ANIMAL_WORDS:
            m = re.search(r'\b(\d+\s+)?(' + pattern + r')\b', say, re.I)
            if m and not re.search(r"\b(no|not|never|without)\b[^.]*" + re.escape(m.group(2)), say, re.I):
                # how many: the number right before the animal, a flock word, or a plural (28 Nov: "six people and one dog"
                # at 7:40 drew a pack of fourteen dogs, because any number in the sentence counted)
                before = say[max(0, m.start() - 24):m.start()]
                word = m.group(2).lower()
                plural = word in ('flock', 'pack', 'herd', 'swarm', 'pack of dogs', 'cattle', 'sheep', 'geese', 'mice', 'puppies', 'bunnies', 'ponies', 'calves', 'oxen', 'huskies') or \
                    (word.endswith('s') and not word.endswith('ss'))
                one = not plural and re.search(r"\b(a|an|one|the|his|her|their|our|your|single|lone)\s+(?:[a-z]+\s+){0,2}$", before, re.I)
                many = (not one) and (plural or re.search(r'\b(\d+|two|three|four|five|six|seven|eight|nine|ten|dozens?|hundreds?|flock|pack|swarm|herd|lots of|many)\s+(?:[a-z]+\s+){0,2}$', before, re.I)
                                      or (m.group(1) or '').strip() not in ('', '1') or m.group(2).lower().endswith('s') and not m.group(2).lower().endswith('ss'))
                current = dict(kind=kind, count=14 if many else 1, place=shot.get('place'))
                break
        if not current:
            continue
        if shot.get('place') != current['place'] and not re.search(r'\b(they|them|flock|follow)', say, re.I):
            continue
        named = any(re.search(r'\b(' + p + r')\b', say, re.I) for p, k in ANIMAL_WORDS if k == current['kind']) or re.search(r'\b(they|them|the flock)\b', say, re.I)
        if named and shot.get('kind') in ('medium', 'close') and shot.get('actors'):
            shot['kind'] = 'wide'
            for a in shot['actors']:
                a.pop('to', None)
        if shot.get('kind') in ('wide', 'top') and not shot.get('crowd'):
            moving = re.search(r'\b(walk\w*|follow\w*|mov\w*|run\w*|fly|flies|flew|go(es)?|march\w*|waddl\w*)\b', say, re.I)
            shot['crowd'] = dict(kind=current['kind'], count=current['count'], action='walk' if moving else 'idle',
                                 avoid=[a.get('x', .5) for a in shot.get('actors') or []])
            added += 1
        if GONE.search(say):
            if shot.get('crowd'):
                # "the last pigeon flies through the open back door": the flock is seen leaving, not standing there
                shot['crowd'].update(leave=True, action='walk', face='right' if float((shot.get('actors') or [{}])[0].get('x', .3)) < .5 else 'left')
            current = None
    return added


VEHICLE_GOES = re.compile(r"\b(train|bus|car|truck|van|taxi|tram|lorry|ambulance|police car|fire truck|subway)\b[^.]*\b(starts? (moving|to move|rolling|to roll)|pulls? (away|out|off)|drives? (off|away|past)|speeds? (off|away|past)|rolls? (away|past|by)|departs?|leaves|disappears?|races? (past|by|off)|moves? again)|\btail ?lights?\b[^.]*\b(disappear\w*|fade\w*|vanish\w*)", re.I)
VEHICLE_STOPS = re.compile(r"\b(train|bus|car|truck|van|tram|subway|carriage|lift|elevator)\b[^.]*\b(stops?|stopped|halts?|jerks?|lurches?|brakes?|jolts?|shudders?|coasts?|starts? moving|moves? again)\b|\bslams? on the brakes\b", re.I)
INSIDE = re.compile(r"\b(train|carriage|bus|cabin|driver|seat|cockpit|car|wagon|tram|subway|elevator|lift|van|truck|interior)\b", re.I)


def vehicles(shots):
    """A vehicle the sentence sets moving is seen (25 Nov train: "The train starts moving again. You watch the red tail
    lights disappear" showed a still walkway). From inside a vehicle it is not drawn driving past: the cabin jolts."""
    made = 0
    for shot in shots:
        if shot.get('kind') in ('card', 'title', 'insert'):
            continue
        say = shot.get('say') or ''
        inside = INSIDE.search(str(shot.get('place') or '').replace('_', ' '))
        if inside:
            moves = [m for m in shot.get('moving') or [] if m.get('kind') != 'vehicle']
            if len(moves) != len(shot.get('moving') or []):
                shot['moving'] = moves          # "The bus stops completely" inside the bus drew a bus driving across the aisle
                if not moves:
                    shot.pop('moving')
            if VEHICLE_STOPS.search(say) and not shot.get('fx'):
                shot['fx'] = 'shake'
                made += 1
            continue
        m = VEHICLE_GOES.search(say)
        if m and not any(x.get('kind') == 'vehicle' for x in shot.get('moving') or []):
            what = (m.group(1) or 'train').lower()
            shot.setdefault('moving', []).append(dict(kind='vehicle', what=what, where='left', colour='grey' if what in ('train', 'subway', 'tram') else '', label=''))
            if shot.get('kind') in ('close', 'medium'):
                shot['kind'] = 'wide'
            made += 1
    return made


GRAB_LIGHT = re.compile(r"\b(pick\w* up|grab\w*|take\w*|took|mov\w*|carr\w*|lift\w*|bring\w*|retriev\w*)\s+(?:up\s+)?(?:the|your|it|that)?\s*(light|flashlight|lamp|torch|penlight|lantern)?", re.I)
LIGHT_OFF = re.compile(r"\b(switch\w*|turn\w*|flick\w*|click\w*)\s+(?:it\s+|the\s+\w+\s+|your\s+\w+\s+)?off\b|\b(battery|batteries) (dies|die|died|is dead)\b", re.I)


def lights(shots):
    """A light that is switched on keeps shining (25 Nov pigeons: "You turn on your flashlight ... You place it at the far
    end ... A bright light shines down the corridor" showed no light at all). In the hand it is drawn with a long bright
    beam; put down, it lies at the far end of the place shining along the floor until it is picked up again."""
    state, light, place, made, spot = None, 'flashlight', None, 0, .86
    for shot in shots:
        if shot.get('kind') in ('card', 'title'):
            continue
        say = shot.get('say') or ''
        main = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), None)
        if state == 'floor' and shot.get('place') != place:
            state = None                         # left behind in the other place
        if LIGHT_OFF.search(say):
            state = None
            if main:
                main.pop('lit', None)
            continue
        if main is None:
            continue
        prop = main.get('prop')
        if prop in ('flashlight', 'torch') and (SHINING.search(say) or shot.get('fx') == 'beam') and not main.get('lit') and not DIMS.search(say):
            main['lit'] = True                   # "The beam cuts the dark shaft": the penlight in his hand is on
        if main.get('lit'):
            state, light = 'hand', prop if prop in LIGHTS else light
            if shot.get('fx') == 'beam':
                shot.pop('fx')                   # the drawn light cone is the beam; the laser line was red
        if state == 'floor':
            m = GRAB_LIGHT.search(say)
            if m and (m.group(2) or re.search(r'\b(light|flashlight|lamp|torch|penlight|lantern)\b', say, re.I)) and prop in (None, '', 'none'):
                main.update(prop=light, material=material_of(light), hold='pick' if re.search(r'\b(pick|grab|take|took)', m.group(1), re.I) else 'hold')
                state, prop = 'hand', light
        if state == 'hand' and prop in LIGHTS:
            main['lit'] = True
            made += 1
            if main.get('hold') == 'drop' or rig_action(main, None) == 'put_down':
                state, place = 'floor', shot.get('place')
                # the dropped light itself is drawn shining where it lands; later shots keep it at that spot
                spot = min(.9, max(.1, float(main.get('x', .5)) + (.06 if main.get('face', 'right') == 'right' else -.06)))
                continue
        elif state == 'hand' and prop in (None, '', 'none') and SHINING.search(say) and shot.get('kind') != 'close' \
                and not any(a.get('prop') in LIGHTS for a in shot.get('actors') or [] if a is not main):
            main.update(prop=light, material=material_of(light), lit=True, hold='hold')
            made += 1
        if state == 'floor' and shot.get('kind') in ('wide', 'medium', 'top', 'crowd'):
            if abs(float(main.get('x', .5)) - spot) < .25:
                main['x'] = .3 if spot > .5 else .7        # he does not stand on it
                main.pop('to', None)
            shot['floor_light'] = dict(x=spot)
            made += 1
    return made

NUMBER_WORDS = dict(zero=0, one=1, two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10, eleven=11, twelve=12,
                    fifteen=15, twenty=20, thirty=30, forty=40, fifty=50, sixty=60, seventy=70, hundred=100)


def said_numbers(say):
    out = {float(x.replace(',', '')) for x in re.findall(r"\b\d[\d,]*(?:\.\d+)?\b", say or '')}
    out |= {float(v) for k, v in NUMBER_WORDS.items() if re.search(r'\b' + k + r'\b', say or '', re.I)}
    return out


def cards_say(shots):
    """A counting card lands on the number the narrator says (25 Nov supermarket: "You have 9 hours" while the card ran
    from 9 down to 0 and showed 2 most of the time). When only the start is said, the card shows that number."""
    fixed = 0
    for shot in shots:
        card = shot.get('card') if shot.get('kind') == 'card' else None
        if not card or card.get('type') not in ('counter', 'meter'):
            continue
        try:
            a, b = float(card.get('from', 0)), float(card.get('to', 0))
        except (TypeError, ValueError):
            continue
        said = said_numbers(shot.get('say'))
        if a in said and b not in said:
            card['to'] = card['from']
            fixed += 1
        elif a not in said and b not in said and len(said) == 1 and card.get('type') == 'counter' \
                and re.search(r"\b(\d+|" + '|'.join(NUMBER_WORDS) + r")\s+(seconds?|minutes?|hours?|days?)\b", shot.get('say') or '', re.I):
            # "You have 2 minutes" over a card counting 120 seconds down showed 24: the said number is shown
            card['from'] = card['to'] = next(iter(said))
            fixed += 1
    return fixed


# ------------------------------------------------------------------ people the story names

INTRO = re.compile(r"\b([A-Z][a-z]{2,12})(?:,| is| was| who)\s+(?:a|an|the)\s+(?:(?:\w+|\w+-\w+)\s+){0,3}?(boy|girl|kid|child|student|teen\w*|man|woman|guy|lady|old man|old woman|"
                   r"grandma|grandpa|beginner|tourist|passenger|guest|neighbou?r|worker|nurse|doctor|guard|chef|driver|pilot|stranger)\b|"
                   r"\b(?:boy|girl|kid|child|student|man|woman|guy|lady|passenger|guest|tourist|beginner) (?:named|called) ([A-Z][a-z]{2,12})\b")
KID = ('boy', 'girl', 'kid', 'child', 'student', 'teen', 'beginner')
GROUP = re.compile(r"\b(?:the|your|five|four|three|six|two|all the|whole|entire) (?:\w+ )?(students|kids|children|group|beginners|passengers|guests|tourists|family|team|class)\b", re.I)
NOT_NAMES = {'You', 'Your', 'The', 'They', 'Hour', 'Day', 'Minute', 'New', 'People', 'Rule', 'First', 'Next', 'Now', 'Then', 'Inside', 'Outside', 'But', 'And', 'Just'}


ASLEEP = re.compile(r"\b(sleeping|asleep|in (?:their|his|her) (?:own )?beds?|tucked in|snor\w*|fast asleep|dreaming)\b", re.I)
SLEEPERS = re.compile(r"\b(children|kids|boys|girls|twins|babies|guests|patients|people|family|campers|everyone|they|kid|child|boy|girl|baby)\b", re.I)
AWAKE = re.compile(r"\b(wakes?|woke|waking|awake|gets? up|got up|sits? up|stands? up|jumps? out|climbs? out|runs?|screams?|cries)\b", re.I)


def sleepers(shots):
    """People the story says are asleep lie in the beds of that place (28 Nov babysitting trial: "Twelve children are
    sleeping in the west wing" showed an empty room, and "It hits the sleeping children" two kids standing and shivering).
    From the sentence that puts them to bed until one that wakes them, the extras of that place sleep; the sentence that
    names them shows two of them, in a wide shot so the beds are seen."""
    asleep = set()
    changed = 0
    for shot in shots:
        if shot.get('kind') in ('card', 'title', 'insert'):
            continue
        say = shot.get('say') or ''
        place = shot.get('place')
        named = bool(ASLEEP.search(say) and SLEEPERS.search(say)) and not re.search(r"\b(not|no longer|never|can't|cannot)\s+(?:\w+\s+)?(sleep|asleep)", say, re.I)
        woken = AWAKE.search(say) and SLEEPERS.search(say) and not named
        if named:
            asleep.add(place)
        elif woken:
            asleep.discard(place)
        if place not in asleep:
            continue
        actors = shot.setdefault('actors', [])
        extras = [a for a in actors if str(a.get('who', '')).startswith('extra') and a.get('who') != 'extra:animal']
        if named:
            kind = 'kid' if re.search(r"\b(children|kids|boys|girls|twins|babies|kid|child|boy|girl|baby)\b", say, re.I) else 'person'
            while len(extras) < 2 and len(actors) < 3:
                extra = dict(who='extra:' + kind, prop='none', x=.0, face='right')
                actors.append(extra)
                extras.append(extra)
            if shot.get('kind') in ('close', 'medium'):
                shot['kind'] = 'wide'
        for k, e in enumerate(extras):
            if named and e.get('who') == 'extra:person' and not e.get('name') and re.search(r"\b(children|kids|boys|girls|babies)\b", say, re.I):
                e['who'] = 'extra:kid'
            e.update(action='sleep', expression='sleeping', bed=k)
            e.pop('to', None)
            changed += 1
    return changed


def named_people(shots, cast=()):
    """The people the story names are seen where a sentence is about them (28 Nov: "You lay the silver sheet over Sarah"
    and "You pull the blanket over the entire group" showed only the hero). Each named person keeps one look; a sentence
    about the group shows two of them beside the hero. Returns how many shots got someone."""
    people = {}
    story = ' '.join(x.get('say') or '' for x in shots)
    for m in INTRO.finditer(story):
        name, what = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), 'person')
        if name and name not in NOT_NAMES and name not in cast:
            people.setdefault(name, 'kid' if any(what.startswith(k) for k in KID) else 'person')
    # "Leo and Sarah are already turning pale" after Leo was introduced as a boy: the name beside a known one is a person too
    for m in re.finditer(r"\b([A-Z][a-z]{2,12}) and ([A-Z][a-z]{2,12})\b", story):
        a, b = m.group(1), m.group(2)
        for x, y in ((a, b), (b, a)):
            if x in people and y not in people and y not in NOT_NAMES and y not in cast:
                people[y] = people[x]
    group_kind = next(iter(people.values()), 'person')
    added = 0
    covered = {}        # who is under a blanket from that sentence on: name (or '*' for the whole group) -> colour
    for shot in shots:
        if shot.get('kind') in ('card', 'title', 'insert', 'pov', 'top') or shot.get('given'):
            continue        # a script Claude wrote puts its own people in ("make the guests slower" added two strangers)
        say = shot.get('say') or ''
        actors = shot.setdefault('actors', [])
        have = {a.get('name') for a in actors if a.get('name')}
        named = [n for n in people if re.search(r"\b" + n + r"\b", say) and n not in have]
        want = [(n, people[n]) for n in named][:2]
        if not want and GROUP.search(say) and not any(str(a.get('who', '')).startswith('extra') for a in actors):
            known = list(people)[:2]
            want = [(n, people[n]) for n in known] or [(None, group_kind), (None, group_kind)]
        if not want:
            continue
        main = next((a for a in actors if a.get('who') == 'main'), None)
        side = (main or {}).get('x', .35)
        for i, (name, kind) in enumerate(want):
            if len(actors) >= 3:
                break
            if any(a.get('name') == name and name for a in actors):
                continue
            free = next((a for a in actors if str(a.get('who', '')).startswith('extra') and not str(a.get('name') or '')[:1].isupper()), None)
            if free and name:
                free['name'] = name         # the writer's own extra is that person ("Leo, a boy …" already had a kid)
                continue
            near = .2 if re.match(r"\s*you\b", say, re.I) else .3       # what you do to them is done within reach
            x = min(.85, max(.15, (side + near + i * .17) if side < .5 else (side - near - i * .17)))
            extra = dict(who='extra:' + kind, action='shiver' if re.search(r"\b(cold|shiver\w*|freez\w*|pale|teeth)\b", say, re.I) else 'stare',
                         expression='worried', prop='none', x=round(x, 2), face='left' if x > side else 'right')
            if name:
                extra['name'] = name
            actors.append(extra)
            added += 1
        if shot.get('kind') == 'close' and len(actors) > 1:
            shot['kind'] = 'medium'         # the one the sentence is about is in the picture with him
    # 28 Nov: "You pull the silver thermal blanket over the entire group" / "You lay the silver sheet over Sarah": from then
    # on they are seen under it
    for shot in shots:
        say = shot.get('say') or ''
        m = COVER.search(say)
        if m:
            colour = 'silver' if re.search(r"\b(silver|foil|thermal|emergency|space)\b", say, re.I) else 'blue' if re.search(r"\btarp\b", say, re.I) else 'wool'
            target = m.group(2)
            hit = [n for n in people if re.search(r"\b" + n + r"\b", target)]
            for n in hit or (['*'] if GROUP.search(say) or re.search(r"\b(them|everyone|everybody|the group|the kids)\b", target, re.I) else []):
                covered[n] = colour
        if re.search(r"\b(throw\w* off|pull\w* off|take\w* off|remove\w*) (?:the|your|their|her|his) (blanket|sheet|tarp|cover)\b", say, re.I):
            covered.clear()
        for a in shot.get('actors') or []:
            if str(a.get('who', '')).startswith('extra') and (a.get('name') in covered or ('*' in covered and (a.get('name') in people or not people))):
                a['covered'] = covered.get(a.get('name')) or covered['*']
    return added


COVER = re.compile(r"\b(lay|lays|laid|pull\w*|drap\w*|wrap\w*|tuck\w*|spread\w*|throw\w*|threw|put\w*|cover\w*)\b[^.]{0,40}?\b(?:blanket|sheet|foil|tarp|cover|coat|jacket)s?\b\s+(?:over|around|across|on)\s+([^.,;]+)", re.I)
