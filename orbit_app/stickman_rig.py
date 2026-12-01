"""The stickman look of the animation studio: one main character, one recurring second character and any number of
extras, drawn in code so every episode shows exactly the same people.

The owner (15 Nov, with two long reference videos: [request] in a supermarket and "Every passenger on your
plane"): the old puppets moved and looked wrong. From now on only stickmen: a round white head with a neutral but
characterful face, thick black line limbs, a coloured top; small, simple movements that always fit what the narrator
says. What the references do, measured: a shot every 3.3-3.6 s, the character small in a wide painted place or big
in a close-up on a dark blurred ground, flat infographic cards, one word of caption at a time.

Pose angles are degrees from straight down; positive turns a limb towards where the character faces. "front" is the
limb nearer the facing direction. Everything is in units of the figure height F (feet to the top of the head).
The drawing functions need numpy and OpenCV (media runtime); the vocabulary and the pose maths are plain Python so the
studio core and the tests can check a script without them."""
import math
import random

# ------------------------------------------------------------------ vocabulary the writer may use

ACTIONS = ('idle', 'walk', 'run', 'sneak', 'talk', 'point', 'shrug', 'look_around', 'think', 'panic', 'celebrate', 'sit',
           'crouch', 'push', 'pull', 'carry', 'pick_up', 'throw', 'type', 'eat', 'drink', 'sleep', 'lie', 'wave', 'knock',
           'climb', 'fall', 'jump', 'nod', 'shake_head', 'shiver', 'cry', 'laugh', 'swing', 'read', 'phone', 'crank', 'lift',
           'facepalm', 'scream', 'stare', 'dance', 'shamble', 'hold',
           # from the figures/stix pose library (MIT, Cherif Yaya / Bassime Ledath), turned into this rig's joint angles
           'cheer', 'arms_up', 'reach', 'present', 'hands_hips', 'thumbs_up', 'pat', 'whisper', 'bow', 'kneel', 'slump', 'handshake',
           'write', 'telescope', 'arms_crossed', 'put_down', 'kick',
           # 25 Nov (owner: [request]): other ways to walk, gestures and everyday work, each with its own pose
           'march', 'limp', 'tiptoe', 'skip', 'crawl', 'jog',
           'clap', 'salute', 'scratch_head', 'yawn', 'stretch', 'hug', 'punch', 'guard', 'beckon', 'shoo', 'cover_ears',
           'cover_eyes', 'peek', 'flex', 'rub_hands', 'tap_foot', 'pray', 'meditate', 'squat', 'jumping_jack', 'sneeze',
           'cough', 'blow', 'listen', 'shush', 'wipe_brow', 'check_watch', 'high_five', 'fist_pump', 'shake_fist', 'gasp',
           'fan_self', 'balance', 'dangle', 'twirl', 'sway', 'tantrum',
           'sweep', 'dig', 'saw', 'stir', 'pour', 'paint', 'slice', 'fish', 'row', 'drive', 'photo', 'strum', 'drum', 'sing', 'cycle')
# how a figure travels: the walk-cycle frequency of every action that goes somewhere (renderer, camera and Foley use it)
GAIT_FREQ = dict(walk=.95, shamble=.55, sneak=.6, carry=.85, run=1.6, march=1., limp=.7, tiptoe=.8, skip=1.1, crawl=.7, jog=1.25, cycle=1.1)
TRAVEL = tuple(GAIT_FREQ)
# what the hands hold for a working action when the writer gave no prop (an empty-handed sweep reads as nothing)
ACTION_PROP = dict(sweep='broom', dig='shovel', saw='saw', stir='spoon', pour='bottle', paint='paintbrush', slice='knife', fish='fishing_rod',
                   row='paddle', photo='camera', strum='guitar', drum='drumsticks', sing='microphone', check_watch='none')
# the words a sentence must have before the studio keeps one of the new actions the writer chose (else it is idle or
# look_around): a song needs singing, a tantrum stamping (stickman_studio RARE / EVIDENCE)
EVIDENCE_MORE = dict(
    clap=r'clap|applau', salute=r'salut', scratch_head=r'scratch|puzzl|confus|no idea', yawn=r'yawn|tired|sleepy|bored', stretch=r'stretch|stiff|wake',
    hug=r'hug|embrac|cuddl', punch=r'punch|jab|fight|box', guard=r'block|guard|defend|fists|brace', beckon=r'beckon|come here|follow me|motion|this way',
    shoo=r'shoo|go away|get out|away from', cover_ears=r'ears|loud|noise|deafen|shriek|siren', cover_eyes=r"eyes|can't look|cannot look|blind|horrible",
    peek=r'peek|peep|peer|around the corner|round the corner', flex=r'flex|muscle|strong', rub_hands=r'rub|warm|freez|cold|scheme',
    tap_foot=r'tap|wait|impatien|hurry', pray=r'pray|hope|please|lucky', meditate=r'meditat|calm|breath|focus', squat=r'squat|exercis|workout|train',
    jumping_jack=r'jumping jack|star jump|exercis|warm up|workout', sneeze=r'sneez|achoo|pepper|pollen|dust', cough=r'cough|smoke|dust|fumes',
    blow=r'blow|blew|candle|puff|cool', listen=r'listen|hear|sound|noise|quiet|whisper', shush=r'shush|hush|quiet|silen',
    wipe_brow=r'wipe|sweat|phew|relief|hot', check_watch=r'watch|time|minute|late|clock', high_five=r'high.five|nice|teamwork|together',
    fist_pump=r'yes|win|won|did it|success', shake_fist=r'fist|angry|curse|furious|how dare', gasp=r'gasp|shock|oh no|cannot believe',
    fan_self=r'fan|hot|heat|sweat|warm', balance=r'balanc|wobbl|ledge|beam|tightrope|narrow', dangle=r'hang|dangl|ledge|bar|branch',
    twirl=r'twirl|spin|pirouett|dance', sway=r'sway|music|rock|dizzy|song', tantrum=r'tantrum|stamp|stomp|furious|unfair',
    sweep=r'sweep|swept|mop|broom|clean|scrub|wipe', dig=r'dig|dug|shovel|spade|hole|bury', saw=r'\bsaw(s|ing|ed)? (through|off|into)|sawing|hacksaw|handsaw|cut through',
    stir=r'stir|mix|whisk|soup|stew|pot', pour=r'pour|fill|water the|glug', paint=r'paint|brush|colou?r|mural', slice=r'slic|chop|dice|knife|cut the',
    fish=r'fish|rod|cast', row=r'\brow|paddl|oar|canoe|kayak|raft|boat', drive=r'driv|steer|wheel|car\b|truck|van\b|bus\b',
    photo=r'photo|picture|camera|selfie|snap', strum=r'guitar|strum|ukulele|banjo', drum=r'drum|beat the', sing=r'\bsing|sang|song|hum\b|humm|tune|melod')
EXPRESSIONS = ('neutral', 'happy', 'sad', 'scared', 'angry', 'surprised', 'worried', 'determined', 'tired', 'smug',
               'disgusted', 'crying', 'laughing', 'thinking', 'sleeping', 'confused', 'relieved',
               'excited', 'bored', 'embarrassed', 'sick', 'dizzy', 'love', 'suspicious', 'wink')
PROPS = ('none', 'phone', 'flashlight', 'box', 'bag', 'key', 'paper', 'cup', 'can', 'bat', 'book', 'laptop', 'torch',
         'umbrella', 'money', 'wrench', 'bottle', 'food', 'map', 'crowbar', 'radio', 'clock', 'sign', 'rope', 'bucket',
         'hammer', 'extinguisher', 'hose', 'lantern', 'mirror', 'tape', 'cart',
         # 24 Nov: what the stories really carry (curtains, popcorn buckets, packs of bottles, planks), drawn big enough to read
         'blanket', 'pillow', 'bottles', 'jug', 'tray', 'plank', 'chair', 'basket',
         # 30 Nov toy boat: a story about a toy boat drew a full-size boat the hero could never lift
         'toy_boat',
         # 24 Nov evening: what 33 runs carried with no drawing of its own (hoses as ropes, ladders as planks, pots as nothing)
         'ladder', 'pot', 'ice', 'broom', 'cutters', 'card',
         # 25 Nov: a big drawn stock of tools, kitchen things, music, sport, play and the things people carry about
         'knife', 'spatula', 'spoon', 'frying_pan', 'pen', 'camera', 'binoculars', 'magnifier', 'compass', 'remote',
         'controller', 'microphone', 'megaphone', 'whistle', 'bell', 'drumsticks', 'fishing_rod', 'net', 'shovel', 'rake',
         'axe', 'saw', 'paintbrush', 'roller', 'screwdriver', 'sword', 'shield', 'wand', 'balloon', 'flower', 'ice_cream',
         'trophy', 'clipboard', 'syringe', 'teddy', 'ball', 'racket', 'candle', 'envelope', 'newspaper', 'spray_can',
         'plunger', 'toilet_paper', 'flag', 'match', 'pickaxe', 'paddle', 'wallet', 'tablet', 'banana',
         'wedge', 'cake', 'suitcase', 'toolbox', 'first_aid', 'watering_can', 'gift', 'tire', 'barrel', 'fishbowl', 'plant',
         'tv', 'log', 'surfboard', 'drum', 'guitar', 'cooler', 'sandbag')
EXTRAS = ('person', 'zombie', 'guard', 'worker', 'doctor', 'soldier', 'kid', 'elder', 'chef', 'alien', 'robot', 'shadow',
          'cat', 'dog', 'bird', 'mouse',
          # 25 Nov: a story about forty goats showed no goat at all
          'goat', 'sheep', 'cow', 'pig', 'horse', 'rabbit', 'chicken', 'duck')
FARM = ('goat', 'sheep', 'cow', 'pig', 'horse', 'rabbit', 'chicken', 'duck')
ANIMALS = ('cat', 'dog', 'bird', 'mouse') + FARM
# the words that bring an animal into a sentence (the studio keeps a drawn animal only where the words name one)
ANIMAL_NAMES = (r'cat|kitten|dog|puppy|bird|pigeon|seagull|crow|mouse|mice|rat|goat|kid goat|sheep|lamb|ewe|cow|cattle|calf|calves|bull|ox|oxen|'
                r'pig|piglet|hog|horse|pony|foal|donkey|rabbit|bunny|bunnies|hare|chicken|hen|rooster|chick|duck|duckling|goose|geese')
HAIR = ('signature', 'none', 'tuft', 'spiky', 'bun', 'long', 'curly', 'cap', 'beanie', 'helmet', 'bald', 'ponytail', 'hood')
TOPS = ('hoodie', 'tshirt', 'jacket', 'vest', 'dress', 'coat', 'apron', 'uniform', 'sweater')
MARKS = ('bandaid', 'pencil', 'freckles', 'scar')
ACCESSORIES = ('none', 'glasses', 'scarf', 'badge', 'headphones', 'backpack', 'lanyard', 'mustache', 'bowtie')

# Words a local writer actually uses, mapped onto the vocabulary (the 9B model says "walks", "running away", "smiles").
ACTION_WORDS = {
    'cheers': 'cheer', 'cheer': 'cheer', 'hooray': 'cheer', 'raise': 'arms_up', 'surrender': 'arms_up', 'reach': 'reach', 'stretch': 'reach',
    'offer': 'present', 'present': 'present', 'show': 'present', 'hand': 'present', 'thumbs': 'thumbs_up', 'pat': 'pat', 'whisper': 'whisper',
    'bow': 'bow', 'kneel': 'kneel', 'slump': 'slump', 'sag': 'slump', 'handshake': 'handshake', 'shake': 'handshake', 'write': 'write',
    'sign': 'write', 'scribble': 'write', 'telescope': 'telescope', 'spyglass': 'telescope', 'fold': 'arms_crossed',
    'pump': 'crank', 'pumps': 'crank', 'pumping': 'crank', 'tie': 'crank', 'ties': 'crank', 'tying': 'crank', 'squeeze': 'crank', 'squeezes': 'crank',
    'stand': 'idle', 'standing': 'idle', 'wait': 'idle', 'waiting': 'idle', 'listen': 'idle', 'watch': 'stare', 'look': 'stare',
    'walking': 'walk', 'walks': 'walk', 'step': 'walk', 'enter': 'walk', 'leave': 'walk', 'approach': 'walk', 'pace': 'walk',
    'running': 'run', 'runs': 'run', 'flee': 'run', 'chase': 'run', 'sprint': 'run', 'rush': 'run', 'escape': 'run',
    'tiptoe': 'sneak', 'creep': 'sneak', 'speak': 'talk', 'say': 'talk', 'explain': 'talk', 'argue': 'talk', 'shout': 'scream',
    'yell': 'scream', 'search': 'look_around', 'scan': 'look_around', 'check': 'look_around', 'wonder': 'think', 'plan': 'think',
    'freak': 'panic', 'win': 'celebrate', 'seat': 'sit', 'sitting': 'sit', 'hide': 'crouch',
    'duck': 'crouch', 'shove': 'push', 'drag': 'pull', 'grab': 'pick_up', 'take': 'pick_up', 'collect': 'pick_up', 'toss': 'throw',
    'typing': 'type', 'computer': 'type', 'eating': 'eat', 'drinking': 'drink', 'sleeping': 'sleep', 'rest': 'sit', 'lay': 'lie',
    'lying': 'lie', 'greet': 'wave', 'bang': 'knock', 'hammer': 'knock', 'trip': 'fall', 'collapse': 'fall', 'faint': 'fall',
    'leap': 'jump', 'agree': 'nod', 'refuse': 'shake_head', 'cold': 'shiver', 'tremble': 'shiver', 'shake': 'present', 'rattle': 'present', 'whistle': 'blow', 'sob': 'cry',
    'giggle': 'laugh', 'hit': 'swing', 'fight': 'swing', 'attack': 'swing', 'strike': 'swing', 'study': 'read', 'call': 'phone',
    'text': 'phone', 'turn': 'crank', 'wind': 'crank', 'raise': 'lift', 'stagger': 'shamble', 'lurch': 'shamble', 'zombie': 'shamble',
    'count': 'point', 'show': 'point', 'hold': 'hold', 'carrying': 'carry', 'move': 'walk', 'work': 'type', 'build': 'crank', 'fix': 'crank',
    # 16 Nov (owner): [request]: every verb a narrator uses for a body movement gets its movement
    'scale': 'climb', 'ascend': 'climb', 'descend': 'climb', 'hang': 'climb', 'haul': 'pull', 'pry': 'pull', 'lever': 'pull', 'yank': 'pull',
    'crawl': 'sneak', 'squeeze': 'sneak', 'slip': 'sneak', 'kick': 'kick', 'kicks': 'kick', 'stomp': 'kick', 'slam': 'push', 'barricade': 'push', 'brace': 'push', 'lean': 'push',
    'stack': 'carry', 'pile': 'carry', 'load': 'carry', 'drag': 'pull', 'swing': 'swing', 'smash': 'swing', 'break': 'swing', 'chop': 'swing',
    'tape': 'crank', 'tie': 'crank', 'screw': 'crank', 'unscrew': 'crank', 'dig': 'swing', 'wave': 'wave', 'signal': 'wave', 'hug': 'shiver',
    'shout': 'scream', 'whisper': 'talk', 'tell': 'talk', 'ask': 'talk', 'listen': 'idle', 'freeze': 'stare', 'wait': 'idle', 'stare': 'stare',
    'nap': 'sleep', 'doze': 'sleep', 'wake': 'sit', 'sink': 'sit', 'kneel': 'crouch', 'duck': 'crouch', 'dive': 'jump', 'vault': 'jump', 'hop': 'jump',
}
# 24 Nov 3-minute trial: "You open the pantry door", "You stack popcorn buckets", "You open the front panel" stood still
# (open/find had no movement, stack meant walking with a box and was then stopped for lack of walking words)
ACTION_WORDS.update({'open': 'pull', 'opens': 'pull', 'unlock': 'crank', 'unplug': 'pull', 'plug': 'reach', 'connect': 'reach',
                     'find': 'pick_up', 'finds': 'pick_up', 'scrape': 'crank', 'scoop': 'pick_up', 'press': 'push', 'tap': 'push',
                     'sweep': 'reach', 'tear': 'pull', 'rip': 'pull', 'peel': 'pull', 'stack': 'lift', 'pile': 'lift', 'fill': 'hold',
                     'pour': 'hold', 'cover': 'reach', 'hang': 'reach', 'mount': 'reach', 'flip': 'push',
                     'switch': 'push', 'stuff': 'push', 'seal': 'crank', 'block': 'push', 'jam': 'push', 'wedge': 'push'})
# 25 Nov: the words for the new actions (a direct name of an action always wins over these)
ACTION_WORDS.update({
    'marching': 'march', 'parade': 'march', 'hobble': 'limp', 'limping': 'limp', 'tiptoeing': 'tiptoe', 'tiptoes': 'tiptoe', 'tiptoe': 'tiptoe',
    'skipping': 'skip', 'crawling': 'crawl', 'crawl': 'crawl', 'jogging': 'jog', 'clapping': 'clap', 'applaud': 'clap', 'applause': 'clap',
    'saluting': 'salute', 'yawning': 'yawn', 'stretching': 'stretch', 'hugging': 'hug', 'embrace': 'hug', 'cuddle': 'hug',
    'punching': 'punch', 'jab': 'punch', 'boxing': 'punch', 'defend': 'guard', 'parry': 'guard',
    'beckoning': 'beckon', 'summon': 'beckon', 'shooing': 'shoo', 'peeking': 'peek', 'peep': 'peek', 'flexing': 'flex',
    'pray': 'pray', 'praying': 'pray', 'meditating': 'meditate', 'squatting': 'squat', 'exercise': 'jumping_jack', 'workout': 'jumping_jack',
    'sneezing': 'sneeze', 'coughing': 'cough', 'blowing': 'blow', 'blew': 'blow', 'listening': 'listen', 'listen': 'listen', 'hush': 'shush',
    'shushing': 'shush', 'wipe': 'sweep', 'gasping': 'gasp', 'fan': 'fan_self',
    'balancing': 'balance', 'wobble': 'balance', 'dangling': 'dangle', 'twirling': 'twirl', 'spin': 'twirl', 'pirouette': 'twirl',
    'swaying': 'sway', 'rock': 'sway', 'stamp': 'tantrum', 'sweeping': 'sweep', 'sweep': 'sweep', 'mop': 'sweep', 'mopping': 'sweep',
    'digging': 'dig', 'shovel': 'dig', 'shoveling': 'dig', 'sawing': 'saw', 'stirring': 'stir', 'whisk': 'stir', 'mix': 'stir',
    'pouring': 'pour', 'pour': 'pour', 'painting': 'paint', 'slicing': 'slice', 'cut': 'slice', 'dice': 'slice',
    'cycling': 'cycle', 'bike': 'cycle', 'biking': 'cycle', 'bicycle': 'cycle', 'pedal': 'cycle', 'pedals': 'cycle', 'pedalling': 'cycle', 'cycles': 'cycle',
    'fishing': 'fish', 'cast': 'fish', 'rowing': 'row', 'paddle': 'row', 'paddling': 'row', 'driving': 'drive', 'steer': 'drive',
    'photograph': 'photo', 'picture': 'photo', 'selfie': 'photo', 'film': 'photo', 'camera': 'photo', 'strumming': 'strum',
    'guitar': 'strum', 'drumming': 'drum', 'drums': 'drum', 'singing': 'sing', 'sang': 'sing', 'hum': 'sing'})
EXPRESSION_WORDS = {
    'calm': 'neutral', 'blank': 'neutral', 'serious': 'determined', 'focused': 'determined', 'smile': 'happy', 'smiling': 'happy',
    'glad': 'happy', 'joy': 'happy', 'proud': 'smug', 'upset': 'sad', 'unhappy': 'sad', 'afraid': 'scared',
    'terrified': 'scared', 'fear': 'scared', 'nervous': 'worried', 'anxious': 'worried', 'uneasy': 'worried', 'mad': 'angry',
    'furious': 'angry', 'shocked': 'surprised', 'amazed': 'surprised', 'exhausted': 'tired', 'sleepy': 'tired', 'gross': 'disgusted',
    'tears': 'crying', 'laugh': 'laughing', 'puzzled': 'confused', 'curious': 'thinking', 'asleep': 'sleeping', 'relief': 'relieved',
}
EXPRESSION_WORDS.update({'thrilled': 'excited', 'eager': 'excited', 'hyped': 'excited', 'excited': 'excited', 'bored': 'bored', 'boring': 'bored',
                         'meh': 'bored', 'unimpressed': 'bored', 'blush': 'embarrassed', 'blushing': 'embarrassed', 'ashamed': 'embarrassed',
                         'awkward': 'embarrassed', 'shy': 'embarrassed', 'ill': 'sick', 'nauseous': 'sick', 'queasy': 'sick', 'green': 'sick',
                         'dazed': 'dizzy', 'woozy': 'dizzy', 'stunned': 'dizzy', 'loving': 'love', 'adoring': 'love', 'smitten': 'love',
                         'crush': 'love', 'suspicious': 'suspicious', 'sceptical': 'suspicious', 'skeptical': 'suspicious', 'doubtful': 'suspicious',
                         'wary': 'suspicious', 'winking': 'wink', 'cheeky': 'wink', 'playful': 'wink'})
PROP_WORDS = {'flash': 'flashlight', 'lamp': 'flashlight', 'torchlight': 'flashlight', 'crate': 'box', 'package': 'box',
              'parcel': 'box', 'backpack': 'bag', 'sack': 'bag', 'keys': 'key', 'note': 'paper', 'letter': 'paper', 'list': 'paper',
              'ticket': 'paper', 'pass': 'paper', 'mug': 'cup', 'coffee': 'cup', 'tin': 'can', 'cans': 'can', 'stick': 'bat',
              'club': 'bat', 'notebook': 'book', 'computer': 'laptop', 'flame': 'torch', 'cash': 'money',
              'coin': 'money', 'tool': 'wrench', 'spanner': 'wrench', 'snack': 'food', 'sandwich': 'food',
              'apple': 'food', 'pizza': 'food', 'bread': 'food', 'walkie': 'radio', 'alarm': 'clock', 'cable': 'rope',
              'chain': 'rope', 'wire': 'rope', 'hanger': 'rope', 'laser': 'flashlight', 'pointer': 'flashlight', 'trolley': 'cart',
              'candle': 'lantern', 'duct': 'tape', 'mallet': 'hammer', 'axe': 'hammer', 'firehose': 'hose',
              'stockpot': 'pot', 'kettle': 'pot', 'pan': 'pot', 'saucepan': 'pot', 'basin': 'pot', 'wok': 'pot', 'mop': 'broom', 'brush': 'broom',
              'cutter': 'cutters', 'scissors': 'cutters', 'shears': 'cutters', 'keycard': 'card', 'badge': 'card', 'stepladder': 'ladder'}
PROP_WORDS.update({
    'axe': 'axe', 'hatchet': 'axe', 'knives': 'knife', 'blade': 'knife', 'dagger': 'knife', 'cleaver': 'knife', 'turner': 'spatula',
    'ladle': 'spoon', 'fork': 'spoon', 'pan': 'frying_pan', 'skillet': 'frying_pan', 'frying': 'frying_pan', 'pencil': 'pen', 'marker': 'pen',
    'crayon': 'pen', 'chalk': 'pen', 'polaroid': 'camera', 'binocular': 'binoculars', 'magnifying': 'magnifier', 'lens': 'magnifier',
    'joystick': 'controller', 'gamepad': 'controller', 'mic': 'microphone', 'bullhorn': 'megaphone', 'loudhailer': 'megaphone',
    'drumstick': 'drumsticks', 'fishingrod': 'fishing_rod', 'spade': 'shovel', 'hoe': 'rake', 'handsaw': 'saw',
    'paint': 'paintbrush', 'screwdriver': 'screwdriver', 'blade_': 'sword', 'katana': 'sword', 'wand': 'wand', 'balloons': 'balloon',
    'flowers': 'flower', 'rose': 'flower', 'bouquet': 'flower', 'tulip': 'flower', 'icecream': 'ice_cream', 'cone': 'ice_cream',
    'cup_': 'trophy', 'medal': 'trophy', 'prize': 'trophy', 'chart': 'clipboard', 'needle': 'syringe', 'injection': 'syringe',
    'vaccine': 'syringe', 'bear': 'teddy', 'plush': 'teddy', 'toy': 'teddy', 'football': 'ball', 'basketball': 'ball',
    'soccer': 'ball', 'tennis': 'racket', 'racquet': 'racket', 'candle': 'candle', 'candles': 'candle', 'mail': 'envelope',
    'newspaper': 'newspaper', 'magazine': 'newspaper', 'spraycan': 'spray_can', 'aerosol': 'spray_can', 'spray': 'spray_can',
    'loo': 'toilet_paper', 'pennant': 'flag', 'banner': 'flag', 'matches': 'match', 'lighter': 'match', 'matchstick': 'match',
    'pick': 'pickaxe', 'oar': 'paddle', 'purse': 'wallet', 'ipad': 'tablet', 'birthday': 'cake', 'cupcake': 'cake',
    'luggage': 'suitcase', 'briefcase': 'suitcase', 'toolkit': 'toolbox', 'medkit': 'first_aid', 'aid': 'first_aid',
    'present': 'gift', 'tyre': 'tire', 'keg': 'barrel', 'drum_': 'barrel', 'goldfish': 'fishbowl',
    'aquarium': 'fishbowl', 'pot_plant': 'plant', 'cactus': 'plant', 'houseplant': 'plant', 'television': 'tv',
    'monitor': 'tv', 'firewood': 'log', 'trunk': 'log', 'surf': 'surfboard', 'guitars': 'guitar', 'ukulele': 'guitar',
    'icebox': 'cooler', 'sandbags': 'sandbag',
    # 26 Nov: the mansion episode carried cushions, curtains, carafes and a thermos with empty hands
    'cushion': 'pillow', 'curtain': 'blanket', 'drape': 'blanket', 'quilt': 'blanket', 'duvet': 'blanket', 'towel': 'blanket',
    'carafe': 'bottle', 'thermos': 'bottle', 'flask': 'bottle', 'glass': 'cup', 'teacup': 'cup', 'beaker': 'cup',
    'tealight': 'candle', 'nightlight': 'lantern', 'jerrycan': 'barrel', 'crowbar': 'crowbar'})
for _k in [k for k in PROP_WORDS if k.endswith('_')]:
    del PROP_WORDS[_k]                    # placeholders only: a "cup" stays a cup, a "drum" stays a drum


def singular(w):
    """jars -> jar, boxes -> box, batteries -> battery (a prop word in the plural is still that prop)."""
    if len(w) <= 3 or w.endswith('ss') or not w.endswith('s'):
        return w
    if w.endswith('ies'):
        return w[:-3] + 'y'
    if w.endswith(('xes', 'ches', 'shes', 'sses', 'zes')):
        return w[:-2]
    return w[:-1]


def word_of(value, allowed, words, default):
    """The vocabulary word for whatever the writer wrote ("Walking slowly" -> walk)."""
    text = str(value or '').lower().replace('-', '_').strip()
    if text in allowed:
        return text
    tokens = text.replace('_', ' ').replace(',', ' ').split()
    for first, second in zip(tokens, tokens[1:]):
        if first + '_' + second in allowed:
            return first + '_' + second          # "a fishing rod", "scratch head", "first aid kit"
    for token in tokens:
        if token in allowed:
            return token
        if token in words:
            return words[token]
        one = singular(token)
        if one in allowed:
            return one
        if one in words:
            return words[one]
        for stem in (token[:-1] if token.endswith('s') else '', token[:-2] if token.endswith('es') else ''):
            if stem in allowed:
                return stem
            if stem in words:
                return words[stem]
        if token.endswith('ing') and token[:-3] in allowed:
            return token[:-3]
    return default


def action_of(value):
    return word_of(value, ACTIONS, ACTION_WORDS, 'idle')


def expression_of(value):
    return word_of(value, EXPRESSIONS, EXPRESSION_WORDS, 'neutral')


def prop_of(value):
    return word_of(value, PROPS, PROP_WORDS, 'none')


# ------------------------------------------------------------------ the two recurring characters

# 16 Nov (owner): [request].
# Kip: a rust-red beanie with a cream fold, a pompom and a pencil tucked in the fold (he is the one who plans), three
# black strands poking out at the front, a plaster on the cheek (he has been through things), a mustard hoodie.
MAIN = dict(name='Kip', role='main', skin='#FFFFFF', hair='signature', hair_colour='#C9452E', hat_band='#F1E6CF', top='hoodie', top_colour='#E3A42B',
            second_colour='#B97A12', legs='#1E1E1E', accessory='none', marks=['pencil', 'bandaid'], height=1.0, eyes='dot',
            about='Kip, the ordinary guy who always finds a way: calm, slightly tired, one eyebrow ready to rise. Rust-red beanie with a pencil in the fold, plaster on the cheek, mustard hoodie.')
SUPPORT = dict(name='Mara', role='support', skin='#FFFFFF', hair='bun', hair_colour='#6B4A32', top='jacket', top_colour='#2F7F86',
               second_colour='#F2F2F2', legs='#1E1E1E', accessory='badge', height=.96, eyes='dot',
               about='A gyakorlatias társ, aki mindig tudja, mit kell tenni. Kontyos barna haj, türkiz dzseki, kitűző.')

HEX = __import__('re').compile(r'^#[0-9A-Fa-f]{6}$')


def clean_design(value, base):
    """A character design from the owner's settings page, every field checked against its own list."""
    d = dict(base)
    if not isinstance(value, dict):
        return d
    name = ' '.join(str(value.get('name') or '').split())[:20]
    if name:
        d['name'] = name
    for key, allowed in (('hair', HAIR), ('top', TOPS), ('accessory', ACCESSORIES)):
        if value.get(key) in allowed:
            d[key] = value[key]
    if isinstance(value.get('marks'), list):
        d['marks'] = [m for m in MARKS if m in value['marks']]
    for key in ('skin', 'hair_colour', 'top_colour', 'second_colour', 'legs', 'hat_band'):
        if isinstance(value.get(key), str) and HEX.match(value[key]):
            d[key] = value[key].upper()
    if value.get('eyes') in ('dot', 'round', 'sleepy'):
        d['eyes'] = value['eyes']
    try:
        d['height'] = min(1.1, max(.8, float(value.get('height', d['height']))))
    except (TypeError, ValueError):
        pass
    about = ' '.join(str(value.get('about') or '').split())[:300]
    if about:
        d['about'] = about
    return d


def extra_design(kind, seed):
    """An extra: a stranger, a zombie, a guard. Seeded, so the same crowd member keeps the same clothes in a shot."""
    r = random.Random(seed)
    muted = ['#7B8FA6', '#A26769', '#6D8B74', '#B7A57A', '#8E7DBE', '#C98B5B', '#5E7A8C', '#9C6B98', '#7C9A6A', '#B9806B']
    hair = r.choice(['none', 'bun', 'long', 'curly', 'ponytail', 'bald', 'spiky'])
    d = dict(name=kind, role='extra', skin='#FFFFFF', hair=hair, hair_colour=r.choice(['#2B2B2B', '#5A3E2B', '#8A6A44', '#B0B0B0']),
             top=r.choice(['tshirt', 'jacket', 'sweater', 'coat', 'dress']), top_colour=r.choice(muted), second_colour='#EDEDED',
             legs='#1E1E1E', accessory='none', height=r.uniform(.9, 1.02), eyes='dot', kind=kind)
    if kind == 'zombie':
        d.update(skin=r.choice(['#B8C4A4', '#A9B79B', '#C2C7B0']), eyes='zombie')
    elif kind == 'guard':
        d.update(hair='cap', hair_colour='#24324A', top='uniform', top_colour='#2F4466', accessory='badge')
    elif kind == 'worker':
        d.update(hair='helmet', hair_colour='#F2B233', top='vest', top_colour='#E8772E')
    elif kind == 'doctor':
        d.update(top='coat', top_colour='#F4F4F4', second_colour='#7DB4C9')
    elif kind == 'soldier':
        d.update(hair='helmet', hair_colour='#556B3A', top='uniform', top_colour='#64754A')
    elif kind == 'kid':
        d.update(height=r.uniform(.62, .72))
    elif kind == 'elder':
        d.update(hair_colour='#D6D6D6', hair=r.choice(['bald', 'curly', 'bun']), top='sweater')
    elif kind == 'chef':
        d.update(hair='beanie', hair_colour='#FFFFFF', top='apron', top_colour='#F4F4F4', second_colour='#D9D9D9')
    elif kind == 'alien':
        d.update(skin='#9EDC8C', hair='none', eyes='round', top='tshirt', top_colour='#5A5A8C')
    elif kind == 'robot':
        d.update(skin='#C9D1D9', hair='none', eyes='round', top='uniform', top_colour='#7D8B99')
    elif kind == 'shadow':
        d.update(skin='#2A2A2A', hair='none', top='coat', top_colour='#2A2A2A', eyes='glow')
    return d


# ------------------------------------------------------------------ poses

BASE = dict(lean=0., tilt=0., turn=0., bs=-7., be=6., fs=7., fe=-6., bh=-4., bk=0., fh=5., fk=0., lift=0., dx=0., spin=0.,
            hand=None)


def wave(t, freq, phase=0.):
    return math.sin((t * freq + phase) * math.tau)


# Joint positions from figures/src/figures.js (MIT; its pose library comes from stix, MIT). Hip at 0,0, y down, x towards
# where the figure faces; neck, head, back arm (la), front arm (ra), back leg (ll), front leg (rl) as [elbow/knee, hand/foot].
FIGURES = dict(
    cheer=dict(la=[[-22, -58], [-30, -76]], ra=[[22, -58], [30, -76]]),
    arms_up=dict(la=[[-10, -65], [-8, -80]], ra=[[10, -65], [8, -80]]),
    reach=dict(ra=[[30, -25], [45, -20]]),
    present=dict(la=[[20, -28], [38, -32]], ra=[[22, -24], [42, -28]]),
    hands_hips=dict(la=[[-24, -22], [-10, -6]], ra=[[24, -22], [10, -6]]),
    thumbs_up=dict(ra=[[22, -30], [24, -50]]),
    pat=dict(ra=[[24, -42], [44, -44]]),
    whisper=dict(neck=[7, -41], head=[11, -58], ra=[[16, -30], [16, -50]]),
    bow=dict(neck=[16, -38], head=[28, -50], la=[[6, -22], [10, -6]], ra=[[22, -22], [26, -6]]),
    kneel=dict(ll=[[-20, 22], [-38, 30]], rl=[[16, 30], [14, 53]]),
    slump=dict(neck=[6, -40], head=[12, -55], la=[[-12, -18], [-12, -2]], ra=[[18, -18], [18, -2]]),
    handshake=dict(ra=[[24, -26], [40, -24]]),
    write=dict(la=[[-10, -18], [8, -8]], ra=[[22, -22], [36, -14]], ll=[[-22, 2], [-24, 30]], rl=[[24, 2], [24, 30]], seated=True),
    telescope=dict(la=[[16, -34], [30, -46]], ra=[[18, -30], [30, -40]]),
    arms_crossed=dict(la=[[14, -26], [4, -24]], ra=[[12, -28], [6, -25]]),
)


def figures_pose(name):
    """A figures/stix pose as this rig's angles: each limb's direction from its joint (0 = down, 90 = forward)."""
    src = FIGURES[name]
    neck = src.get('neck', [0, -42])
    shoulder = (neck[0] * .9, neck[1] + 5)
    deg = lambda a, b: math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
    out = dict(lean=math.degrees(math.atan2(neck[0], -neck[1])))
    if 'head' in src:
        out['tilt'] = math.degrees(math.atan2(src['head'][0] - neck[0], -(src['head'][1] - neck[1]))) - out['lean']
    for limb_, (s_, e_) in (('ra', ('fs', 'fe')), ('la', ('bs', 'be'))):
        if limb_ in src:
            elbow, hand = src[limb_]
            up = deg(shoulder, elbow)
            out[s_] = up
            out[e_] = deg(elbow, hand) - up
    for limb_, (h_, k_) in (('rl', ('fh', 'fk')), ('ll', ('bh', 'bk'))):
        if limb_ in src:
            knee, foot = src[limb_]
            up = deg((0, 0), knee)
            out[h_] = up
            out[k_] = deg(knee, foot) - up
    if src.get('seated'):
        # the source is drawn half from the front: seen from the side both thighs go forward
        out['seated'] = True
        out['bh'], out['bk'] = out.get('fh', 85.) - 6, out.get('fk', -85.) + 4
    return out


FIGURE_ANGLES = {}


_GAIT = {}


def gait_speed(action):
    """How fast (body heights per second) the planted foot of a walking or running pose pushes back at its own
    cadence: the speed at which the body must travel for the feet not to slide (28 Nov foot-skate audit). The planted
    foot is the leg with the straighter knee; measured once per action from the pose itself."""
    if action not in _GAIT:
        total, n, prev = 0., 0, None
        for i in range(1, 121):
            t = i / 30
            p = pose(action, t, 4.)
            j = skeleton(p, 0., 1., 1., 1)
            side = 'f' if abs(p.get('fk', 0.)) <= abs(p.get('bk', 0.)) else 'b'
            if prev and prev[0] == side:
                total -= j[side + 'foot'][0] - prev[1]
                n += 1
            prev = (side, j[side + 'foot'][0])
        _GAIT[action] = max(.05, total / max(1, n) * 30)
    return _GAIT[action]


def stride_share(action, distance, size, seconds, most=1.):
    """The share of an asked walk (pixels) the body really covers in `seconds` at its pose's own cadence, so the planted
    foot does not slide; never less than 0.65 of it keeps an aimed walk close to where it was going."""
    v = gait_speed(action)
    if action not in TRAVEL or distance <= 0 or v <= .06:
        return 1.       # a gait whose planted foot does not push back (crawl, skip …) moves as it was asked
    return min(most, max(.65, v * size * seconds / distance))


def pose(action, t, length, seed=0):
    """The pose of an action at t seconds into a shot of the given length. Every action loops or settles, so a shot of
    any length works, and a tiny breath keeps even a still pose alive."""
    p = dict(BASE)
    breath = wave(t, .28, seed * .13)
    p['lean'] += breath * 1.2
    p['bs'] -= breath * 2
    p['fs'] += breath * 2
    u = min(1., t / max(.3, length))
    a = action
    if a in ('idle', 'stare', 'hold'):
        p['tilt'] = wave(t, .11, seed * .3) * 3
        if a == 'hold':
            p.update(fs=40., fe=55.)
    elif a in ('walk', 'shamble', 'sneak', 'carry'):
        f = {'walk': 0.95, 'shamble': .55, 'sneak': .6, 'carry': .85}[a]
        s = wave(t, f)
        c = wave(t, f, .25)
        amp = {'walk': 24, 'shamble': 14, 'sneak': 18, 'carry': 20}[a]
        # 28 Nov: the knee was bent while the leg swung BACK, so the straight (planted) foot slid forward: a moonwalk. A
        # leg bends while it swings forward through the air and is straight while it carries the body back.
        p.update(fh=amp * s, bh=-amp * s, fk=-max(0., c) * 38, bk=-max(0., -c) * 38)
        p['lift'] = 0.        # 28 Nov: the planted leg's own geometry already bobs the hip; the extra lift floated both feet
        p.update(fs=-amp * .8 * s, bs=amp * .8 * s, fe=14., be=14.)
        if a == 'shamble':
            p.update(fs=88. + 4 * s, fe=-4., bs=82. - 4 * s, be=-2., tilt=10 + 3 * c, lean=6.)
        elif a == 'sneak':
            p.update(lean=18., fh=p['fh'] + 18, bh=p['bh'] + 18, fk=p['fk'] - 40, bk=p['bk'] - 40, fs=35., fe=60., bs=20., be=60.)
            p['lift'] = -.06
        elif a == 'carry':
            p.update(fs=55., fe=35., bs=50., be=40., lean=-3.)
    elif a == 'run':
        s = wave(t, 1.6)
        c = wave(t, 1.6, .25)
        p.update(lean=14., fh=42 * s + 8, bh=-42 * s + 8, fk=-max(0., c) * 80 - 10, bk=-max(0., -c) * 80 - 10,
                 fs=-55 * s, fe=85., bs=55 * s, be=85., lift=abs(c) * .04)
    elif a == 'talk':
        g = max(0., wave(t, .45, seed * .2))
        p.update(fs=25 + 35 * g, fe=60 + 30 * g, tilt=wave(t, .6) * 4, lean=2.)
    elif a == 'point':
        r = min(1., t / .35)
        p.update(fs=7 + 88 * r, fe=-6 + 6 * r, lean=4 * r, tilt=-3.)
    elif a == 'shrug':
        r = min(1., t / .4) if t < length - .5 else max(0., (length - t) / .5)
        p.update(fs=20 + 30 * r, fe=-20 - 80 * r, bs=-20 - 30 * r, be=20 + 80 * r, tilt=8 * r)
    elif a == 'look_around':
        p['turn'] = math.copysign(min(1., abs(wave(t, .35)) * 1.6), wave(t, .35))
        p['tilt'] = wave(t, .35) * 5
    elif a == 'think':
        p.update(fs=40., fe=150., tilt=10., turn=.3, bs=30., be=70.)
    elif a == 'panic':
        s = wave(t, 2.2)
        p.update(fs=150 + 20 * s, fe=20 * s, bs=-150 + 20 * s, be=-20 * s, lift=max(0., wave(t, 2.2, .1)) * .03,
                 tilt=s * 6, spin=s * 1.5)
    elif a == 'celebrate':
        j = max(0., wave(t, 1.1))
        p.update(fs=155., fe=15., bs=-155., be=-15., lift=j * .08, fk=-30 * j, bk=-30 * j)
    elif a in ('sit', 'type', 'eat', 'drink', 'read'):
        p.update(fh=88., fk=-88., bh=84., bk=-84., seated=True)
        if a == 'type':
            p.update(fs=50., fe=40 + 6 * wave(t, 3.), bs=46., be=44 + 6 * wave(t, 3., .5), tilt=-6.)
        elif a in ('eat', 'drink'):
            up = max(0., wave(t, .4))
            p.update(fs=30 + 20 * up, fe=60 + 75 * up, tilt=-3 * up)
        elif a == 'read':
            p.update(fs=40., fe=70., bs=36., be=74., tilt=-12.)
    elif a == 'crouch':
        p.update(fh=70., fk=-125., bh=55., bk=-115., lean=22., fs=40., fe=50., bs=30., be=55., tilt=-4.)
        p['turn'] = wave(t, .3) * .6
    elif a == 'push':
        j = wave(t, 1.8) * 2
        p.update(lean=26., fs=88. + j, fe=-4., bs=82. + j, be=-2., fh=20., fk=-25., bh=-32., bk=-8.)
    elif a == 'kick':
        # wind up, the front foot snaps out at hip height (the beat's THUMP lands at .72 s), holds, comes back; every 1.8 s
        q = (t % 1.8) / 1.8
        if q < .25:
            r = q / .25
            fh, fk = -25 * r, -70 * r
        elif q < .4:
            r = (q - .25) / .15
            fh, fk = -25 + 110 * r, -70 + 65 * r
        elif q < .55:
            fh, fk = 85., -5.
        else:
            r = (q - .55) / .45
            fh, fk = 85 * (1 - r), -5 * (1 - r)
        k = max(0., fh) / 85
        p.update(fh=fh, fk=fk, bh=-6. * k, bk=-6., lean=-12. * k, fs=-35. * k + 10, fe=50., bs=45. * k, be=35., tilt=-4. * k)
    elif a == 'pull':
        j = wave(t, 1.6) * 3
        p.update(lean=-20. + j, fs=75., fe=10., bs=70., be=15., fh=26., fk=-12., bh=-18., bk=-10.)
    elif a in ('pick_up', 'put_down'):
        # down to the floor and up again: the hands reach the object on the ground at the lowest point (24 Nov: the hands
        # stopped at knee height, so a picked-up object jumped into them)
        r = math.sin(min(1., t / max(.8, length * .6)) * math.pi)
        p.update(lean=68 * r, fh=48 * r, fk=-84 * r, bh=36 * r, bk=-76 * r, fs=7 + 14 * r, fe=-6 + 4 * r, bs=-7 + 20 * r, be=6 - 2 * r, tilt=-14 * r)
    elif a == 'throw':
        k = t / max(.6, length)
        if k < .4:
            r = k / .4
            p.update(fs=7 - 140 * r, fe=40 * r, lean=-8 * r)
        else:
            r = min(1., (k - .4) / .15)
            p.update(fs=-133 + 230 * r, fe=40 - 40 * r, lean=-8 + 22 * r, fh=15 * r, bh=-15 * r)
    elif a in ('sleep', 'lie', 'fall'):
        r = 1. if a != 'fall' else min(1., t / .5) ** 2
        p.update(spin=-86 * r, fs=10., fe=-10., bs=-10., be=10.)
        p['lift'] = 0.
    elif a == 'wave':
        p.update(fs=150., fe=25 * wave(t, 1.6), tilt=5.)
    elif a == 'knock':
        k = max(0., wave(t, 2.))
        p.update(fs=70., fe=60 + 40 * k, lean=4.)
    elif a == 'climb':
        # hand over hand up a ladder (owner, 16 Nov: [request]):
        # one arm reaches high for the next rung while the other pulls, the opposite knee steps up; the renderer
        # draws the ladder and lifts the body over the shot
        s = wave(t, .9)
        # the arms open to both sides of the big head, as if holding the two rails, one hand higher than the other
        reach = 22 * s
        p.update(lean=4., tilt=-6., fs=138. + reach, fe=-28. + 18 * max(0., -s), bs=-138. + reach, be=28. - 18 * max(0., s),
                 fh=62. * max(0., -s) + 8, fk=-95. * max(0., -s), bh=62. * max(0., s) + 8, bk=-95. * max(0., s), lift=0.)
    elif a == 'jump':
        j = max(0., wave(t, .8))
        p.update(lift=j * .14, fs=120 * j, bs=-120 * j, fk=-40 * j, bk=-40 * j, fh=20 * j, bh=20 * j)
    elif a == 'nod':
        p['tilt'] = -8 * max(0., wave(t, 1.2))
    elif a == 'shake_head':
        p['turn'] = wave(t, 1.6) * .8
    elif a == 'shiver':
        j = wave(t, 7.)
        p.update(fs=-20 + j * 2, fe=130., bs=20 + j * 2, be=-130., tilt=j * 1.5, spin=j * .8)
    elif a == 'cry':
        j = wave(t, 3.)
        p.update(fs=60., fe=130., bs=-60., be=-130., tilt=12 + j * 2, lean=8.)
    elif a == 'laugh':
        j = wave(t, 3.)
        p.update(lean=-10 + j * 3, fs=35., fe=95., bs=-35., be=-95., tilt=-10 + j * 3, lift=max(0., j) * .01)
    elif a == 'swing':
        k = (t * .9) % 1.
        r = math.sin(k * math.pi)
        p.update(fs=-60 + 170 * r, fe=20., bs=40 * r, be=60., lean=10 * r, fh=15., bh=-20.)
    elif a == 'phone':
        p.update(fs=40., fe=140., tilt=6., turn=.2)
    elif a == 'crank':
        p.update(fs=70 + 18 * wave(t, .9), fe=30 + 30 * wave(t, .9, .25), lean=10., bs=10., fh=12., bh=-14.)
    elif a == 'lift':
        r = min(1., t / .8)
        p.update(fs=40 + 130 * r, fe=30 - 20 * r, bs=-40 - 130 * r, be=-30 + 20 * r, lean=-4 * r)
    elif a == 'facepalm':
        p.update(fs=35., fe=150., tilt=14., lean=6.)
    elif a in FIGURES:
        if a not in FIGURE_ANGLES:
            FIGURE_ANGLES[a] = figures_pose(a)
        settle = min(1., t / .35)          # the figures engine springs into a pose in about 0.4 s
        for k, v in FIGURE_ANGLES[a].items():
            p[k] = v if k == 'seated' else p.get(k, 0.) + (v - p.get(k, 0.)) * (1 - (1 - settle) ** 3)
        if a in ('cheer', 'arms_up'):
            # the big head hides arms that only go straight up: they open out to both sides of it
            e = 1 - (1 - settle) ** 3
            p.update(fs=110 * e + p['fs'] * (1 - e), fe=55 * e, bs=-110 * e + p['bs'] * (1 - e), be=-55 * e)
            if a == 'cheer':
                p['fs'] += wave(t, 2.2) * 8
                p['bs'] -= wave(t, 2.2) * 8
            p['lift'] = abs(wave(t, 1.6)) * .02 if a == 'cheer' else 0.
        elif a == 'bow':
            p.update(lean=18 * (1 - (1 - settle) ** 3), tilt=6., fs=12., fe=-6., bs=-8., be=8.)
        elif a == 'kneel':
            # one knee on the floor, the other foot flat in front (the source pose reads as a lunge from the side)
            p.update(fh=80., fk=-80., bh=-8., bk=-82., lean=4.)
        elif a == 'whisper':
            p['tilt'] += wave(t, .8) * 2
    elif a == 'scream':
        j = wave(t, 6.)
        p.update(fs=40., fe=150., bs=-40., be=-150., lean=-6., tilt=j * 2)
    elif a == 'dance':
        s = wave(t, 1.)
        p.update(fs=90 + 60 * s, fe=40., bs=-90 + 60 * s, be=-40., lean=8 * s, lift=max(0., wave(t, 2.)) * .03, fh=15 * s, bh=-15 * s)
    elif a in MORE_POSES:
        more_pose(a, t, length, p, seed)
    return p


def _settle(t, k=.35):
    """0 -> 1 in about k seconds, easing out (the way the figures engine springs into a pose)."""
    return 1 - (1 - min(1., t / k)) ** 3


def _to(p, e, **angles):
    """Ease the pose towards these angles by e (0 = unchanged, 1 = there)."""
    for k, v in angles.items():
        p[k] = p.get(k, 0.) + (v - p.get(k, 0.)) * e


def _gait(p, t, f, amp, knee, swing):
    s, c = wave(t, f), wave(t, f, .25)
    p.update(fh=amp * s, bh=-amp * s, fk=-max(0., -c) * knee, bk=-max(0., c) * knee, fs=-swing * s, bs=swing * s, fe=14., be=14.)
    p['lift'] = abs(c) * .012
    return s, c


def more_pose(a, t, length, p, seed=0):
    """The 25 Nov actions: other gaits, gestures and everyday work. Same conventions as pose(); every one moves."""
    e = _settle(t)
    s = wave(t, 1.)
    if a == 'march':
        s, c = _gait(p, t, 1., 0, 0, 45)
        up, down = max(0., s), max(0., -s)
        p.update(fh=52 * up - 6 * down, bh=52 * down - 6 * up, fk=-95 * up, bk=-95 * down, fe=75., be=75., lean=-3., tilt=-3.)
    elif a == 'limp':
        s, c = _gait(p, t, .7, 20, 30, 12)
        p['bk'] = -4.                                    # the bad leg stays stiff
        p['lift'] = -.025 * max(0., -s)                  # the body dips when it takes the weight
        p.update(lean=7., tilt=6 * max(0., -s), bs=30., be=60.)
    elif a == 'tiptoe':
        s, c = _gait(p, t, .8, 13, 22, 0)
        p.update(lift=.025 + abs(c) * .01, fs=72., fe=85., bs=64., be=88., lean=-4., tilt=-4. + 3 * c)
    elif a == 'skip':
        s, c = _gait(p, t, 1.1, 0, 0, 60)
        p.update(fh=42 * max(0., s) - 8, bh=42 * max(0., -s) - 8, fk=-75 * max(0., s), bk=-75 * max(0., -s),
                 lift=max(0., wave(t, 2.2)) * .06, fe=35., be=35., tilt=-5.)
        p['fs'] += 25
        p['bs'] += 25
    elif a == 'crawl':
        # on hands and knees: the body level, the thighs down to the knees on the floor, the hands under the shoulders
        s = wave(t, .7)
        p.update(lean=78., tilt=-62. + 4 * s, fh=6 + 12 * s, bh=6 - 12 * s, fk=-92., bk=-92., fs=25 + 14 * s, fe=26., bs=25 - 14 * s, be=26., lift=0.)
    elif a == 'jog':
        s, c = _gait(p, t, 1.25, 32, 60, 40)
        p.update(lean=7., fe=88., be=88., lift=abs(c) * .025)
        p['fh'] += 4
        p['bh'] += 4
    elif a == 'clap':
        o = abs(wave(t, 1.8))
        _to(p, e, fs=52 + 16 * o, fe=58., bs=50 - 16 * o, be=62., lean=2., tilt=-3.)
    elif a == 'salute':
        _to(p, e, fs=120., fe=76., lean=-3., tilt=-2., bs=-4., be=4.)
        p['arm_over'] = True
    elif a == 'scratch_head':
        _to(p, e, fs=150., fe=44 + 10 * wave(t, 4.), tilt=9., lean=2.)
        p['arm_over'] = True
    elif a == 'yawn':
        r = math.sin(min(1., t / max(1.2, min(length, 2.4))) * math.pi)
        p.update(fs=7 + 133 * r, fe=-6 + 26 * r, bs=-7 - 133 * r, be=6 - 26 * r, tilt=-16 * r, lean=-6 * r, mouth=.9 * r)
    elif a == 'stretch':
        w = wave(t, .3)
        _to(p, e, fs=140. + 8 * w, fe=18., bs=-140. + 8 * w, be=-18., lean=9 * w, tilt=-6 * w, lift=.012)
    elif a == 'hug':
        sq = max(0., wave(t, .6))
        _to(p, e, fs=86., fe=58 + 10 * sq, bs=80., be=62 + 10 * sq, lean=7., tilt=6.)
    elif a == 'punch':
        k, kb = max(0., wave(t, 1.6)), max(0., -wave(t, 1.6))
        p.update(fs=62 + 30 * k, fe=95 - 95 * k, bs=62 + 30 * kb, be=95 - 95 * kb, fh=16., fk=-8., bh=-16., bk=-6., lean=9 + 4 * (k + kb), tilt=-4.)
    elif a == 'guard':
        _to(p, e, fs=72., fe=108., bs=62., be=112., lean=-4., fh=12., bh=-14., fk=-10., bk=-8.)
        p['lift'] = abs(wave(t, 1.4)) * .01
    elif a == 'beckon':
        _to(p, e, fs=72., fe=55 + 55 * max(0., wave(t, 1.5)), tilt=5., lean=-2.)
    elif a == 'shoo':
        _to(p, e, fs=62 + 32 * wave(t, 1.8), fe=18., lean=-7., tilt=-6.)
    elif a == 'cover_ears':
        _to(p, e, fs=110., fe=125., bs=108., be=127., lean=7., tilt=wave(t, 2.5) * 5)
        p['arm_over'] = True
    elif a == 'cover_eyes':
        _to(p, e, fs=95., fe=96., bs=93., be=98., tilt=12., lean=5.)
        p['arm_over'] = True
        p['tilt'] += wave(t, 3.) * 1.5
    elif a == 'peek':
        _to(p, e, lean=28. + 4 * wave(t, .5), tilt=-20., fh=20., fk=-30., bh=-10., bk=-20., fs=40., fe=40., bs=20., be=30.)
        p['turn'] = .3 * wave(t, .4)
    elif a == 'flex':
        k = wave(t, 1.5)
        _to(p, e, fs=95., fe=85 + 12 * k, bs=-95., be=-85 - 12 * k, tilt=-4., lean=-3.)
    elif a == 'rub_hands':
        w = wave(t, 3.)
        _to(p, e, fs=50 + 6 * w, fe=82., bs=48 - 6 * w, be=84., lean=5., tilt=-4.)
    elif a == 'tap_foot':
        if 'arms_crossed' not in FIGURE_ANGLES:
            FIGURE_ANGLES['arms_crossed'] = figures_pose('arms_crossed')
        _to(p, e, **{k: v for k, v in FIGURE_ANGLES['arms_crossed'].items() if k in ('fs', 'fe', 'bs', 'be')})
        tap = max(0., wave(t, 2.2))
        p.update(fh=10 + 12 * tap, fk=-18 * tap, tilt=-5., lean=-3.)
    elif a == 'pray':
        _to(p, e, fs=35., fe=100., bs=33., be=102., tilt=13., lean=3.)
    elif a == 'meditate':
        # sitting back on the heels, hands on the thighs, slow breathing
        b = wave(t, .2)
        p.update(fh=76., fk=-150., bh=70., bk=-146., fs=26. + 4 * b, fe=42., bs=22. + 4 * b, be=46., lean=-1 + 3 * b, tilt=-2. + 4 * b)
    elif a == 'squat':
        r = (1 - math.cos(t * .7 * math.tau)) / 2
        p.update(fh=80 * r, fk=-120 * r, bh=75 * r, bk=-115 * r, lean=25 * r, fs=7 + 83 * r, fe=0., bs=-7 + 85 * r, be=0.)
    elif a == 'jumping_jack':
        j = (1 - math.cos(t * 1.2 * math.tau)) / 2
        p.update(fs=15 + 150 * j, fe=10., bs=-15 - 150 * j, be=-10., fh=4 + 14 * j, bh=-4 - 14 * j, lift=abs(math.sin(t * 1.2 * math.pi)) * .04)
    elif a in ('sneeze', 'cough'):
        q = (t % (2.2 if a == 'sneeze' else 1.1)) / (2.2 if a == 'sneeze' else 1.1)
        if a == 'sneeze':
            build = min(1., q / .4) if q < .45 else 0.
            snap = math.sin(min(1., (q - .45) / .2) * math.pi) if q >= .45 else 0.
            p.update(lean=-12 * build + 22 * snap, tilt=-16 * build + 14 * snap, fs=80., fe=119., mouth=.6 * build, arm_over=True)
        else:
            jolt = math.sin(min(1., q / .25) * math.pi) if q < .25 else 0.
            p.update(lean=4 + 12 * jolt, tilt=4 + 10 * jolt, fs=80., fe=119., arm_over=True)
    elif a == 'blow':
        puff = max(0., wave(t, .7))
        _to(p, e, fs=50., fe=62., bs=44., be=66., lean=10. + 4 * puff, tilt=6.)
        p['mouth'] = .3 + .3 * puff
    elif a == 'listen':
        _to(p, e, fs=110., fe=118., tilt=-12., lean=3.)
        p['arm_over'] = True
        p['turn'] = .35
    elif a == 'shush':
        _to(p, e, fs=80., fe=119., tilt=4. + 2 * wave(t, .8), lean=4.)
        p['arm_over'] = True
    elif a == 'wipe_brow':
        _to(p, e, fs=120. + 8 * wave(t, 1.), fe=76., tilt=-6., lean=-4.)
        p['arm_over'] = True
    elif a == 'check_watch':
        _to(p, e, fs=75., fe=70., bs=60., be=62., tilt=-14., lean=3.)
    elif a == 'high_five':
        hit = math.sin(min(1., t / .45) * math.pi / 2)
        p.update(fs=7 + 143 * hit, fe=10., lean=6 * hit, tilt=-4.)
    elif a == 'fist_pump':
        k = max(0., wave(t, 1.6))
        p.update(fs=110 + 45 * k, fe=60 - 45 * k, bs=20., be=40., lift=k * .015, tilt=-4.)
    elif a == 'shake_fist':
        _to(p, e, fs=132., fe=40 + 18 * wave(t, 5.), lean=6., tilt=-3., bs=-20., be=-40.)
    elif a == 'gasp':
        _to(p, e, fs=80., fe=119., bs=78., be=121., lean=-10., tilt=-8.)
        p['arm_over'] = True
        p['lift'] = .012 * math.sin(min(1., t / .3) * math.pi)
        p['mouth'] = .7
    elif a == 'fan_self':
        _to(p, e, fs=100., fe=62 + 22 * wave(t, 3.), tilt=-6., lean=-3.)
        p['arm_over'] = True
    elif a == 'balance':
        w = wave(t, .6)
        _to(p, e, fs=95. + 12 * w, fe=0., bs=-95. + 12 * w, be=0., bh=-42., bk=-34., fh=0., fk=0.)
        p.update(lean=6 * w, tilt=-4 * w)
    elif a == 'dangle':
        # hanging from a bar or a ledge by both hands, the legs swinging under
        sw = wave(t, .45)
        p.update(fs=160., fe=-14., bs=-160., be=14., lift=.3, fh=12 * sw + 4, bh=12 * sw - 6, fk=-14., bk=-10., tilt=-4., lean=sw * 3, bar=True)
    elif a == 'twirl':
        p.update(fs=100. + 10 * wave(t, 1.2), fe=-20., bs=-100., be=20., lift=abs(wave(t, 1.2)) * .02, tilt=wave(t, 1.2) * 6)
        p['turn'] = wave(t, 1.2)
    elif a == 'sway':
        w = wave(t, .6)
        p.update(lean=10 * w, tilt=-6 * w, fs=20 * w + 10, fe=30., bs=-20 * w - 10, be=30., fh=6 * w, bh=-6 * w)
    elif a == 'tantrum':
        w = wave(t, 3.)
        p.update(fh=26 * max(0., w), fk=-52 * max(0., w), bh=26 * max(0., -w), bk=-52 * max(0., -w), fs=-22 + 12 * w, fe=-30., bs=22 - 12 * w, be=30.,
                 lean=8., tilt=6 * w)
    elif a == 'sweep':
        w = wave(t, 1.1)
        p.update(fs=52 + 18 * w, fe=10., bs=44 + 18 * w, be=22., lean=14., fh=15., fk=-10., bh=-15., tilt=-8.)
    elif a == 'dig':
        r = wave(t, .7)
        p.update(lean=22 + 14 * r, fs=48 + 38 * max(0., -r) + 10, fe=22., bs=40 + 38 * max(0., -r), be=32., fh=24., fk=-22 * max(0., r) - 6,
                 bh=-16., bk=-8., tilt=-10.)
    elif a == 'saw':
        w = .5 + .5 * wave(t, 1.6)
        p.update(fs=72., fe=18 + 48 * w, bs=42., be=30., lean=18., fh=12., bh=-20., tilt=-12.)
    elif a == 'stir':
        ang = t * .9 * math.tau
        p.update(fs=56 + 9 * math.sin(ang), fe=40 + 12 * math.cos(ang), bs=50., be=36., lean=8., tilt=-12.)
    elif a == 'pour':
        r = _settle(t, .8)
        p.update(fs=78., fe=40 * r, bs=66., be=24., lean=6., tilt=-10.)
    elif a == 'paint':
        w = wave(t, 1.2)
        p.update(fs=98 + 32 * w, fe=14., bs=12., be=18., lean=4., tilt=-4 - 6 * w)
    elif a == 'slice':
        chop = max(0., wave(t, 2.5))
        p.update(fs=55., fe=42 + 28 * chop, bs=46., be=52., lean=10., tilt=-14.)
    elif a == 'fish':
        q = (t % 3.5) / 3.5
        if q < .15:
            r = q / .15
            fs, fe = 60 + 90 * r, 60 - 20 * r
        elif q < .28:
            r = (q - .15) / .13
            fs, fe = 150 - 85 * r, 40 - 10 * r
        else:
            fs, fe = 65 + 3 * wave(t, .5), 30 + 4 * wave(t, .5, .2)
        p.update(fs=fs, fe=fe, bs=52., be=50., lean=4., tilt=-4.)
    elif a == 'row':
        w = wave(t, .7)
        p.update(seated=True, fh=88., fk=-88., bh=84., bk=-84., fs=72 + 20 * w, fe=34 - 30 * w, bs=70 + 20 * w, be=36 - 30 * w, lean=8 * w)
    elif a == 'drive':
        w = wave(t, .3)
        p.update(seated=True, fh=88., fk=-88., bh=84., bk=-84., fs=70 + 8 * w, fe=50., bs=66 - 8 * w, be=54., lean=4., tilt=2 * w, wheel=True)
    elif a == 'cycle':
        # 28 Nov: "a boy on a bicycle rides over the tube" sat on a box; the feet go round the pedals (two-bone reach to
        # the crank), the hands on the bars, the bicycle is drawn under him (draw_figure, p['bike'])
        lift = .2
        H = SHIN + .02 + lift
        phase = t * 2 * math.pi * 1.1
        legs = {}
        for side, off in (('f', 0.), ('b', math.pi)):
            fx, fy = .06 + .075 * math.sin(phase + off), H - .17 + .075 * math.cos(phase + off)
            L = max(.05, min(THIGH + SHIN - 1e-3, math.hypot(fx, fy)))
            base = math.degrees(math.atan2(fx, fy))
            a1 = math.degrees(math.acos(max(-1., min(1., (THIGH ** 2 + L ** 2 - SHIN ** 2) / (2 * THIGH * L)))))
            a2 = math.degrees(math.acos(max(-1., min(1., (SHIN ** 2 + L ** 2 - THIGH ** 2) / (2 * SHIN * L)))))
            legs[side + 'h'], legs[side + 'k'] = base + a1, -(a1 + a2)
        p.update(seated=True, lift=lift, fs=62., fe=18., bs=58., be=22., lean=14., tilt=-6., bike=True, **legs)
    elif a == 'photo':
        if 'telescope' not in FIGURE_ANGLES:
            FIGURE_ANGLES['telescope'] = figures_pose('telescope')
        _to(p, e, **{k: v for k, v in FIGURE_ANGLES['telescope'].items() if k in ('fs', 'fe', 'bs', 'be', 'lean')})
        p['tilt'] = -3. + 2 * max(0., wave(t, .6))
    elif a == 'strum':
        p.update(bs=70., be=50., fs=42 + 12 * wave(t, 3.), fe=62., tilt=-8., lean=4 * wave(t, .5))
    elif a == 'drum':
        k = wave(t, 2.2)
        p.update(fs=58 + 28 * max(0., k), fe=40., bs=58 + 28 * max(0., -k), be=40., lean=6., tilt=-6.)
    elif a == 'sing':
        _to(p, e, fs=72. + 18 * wave(t, .4), fe=-10., bs=22., be=20., tilt=-12., lean=-6.)
        p['mouth'] = .45 + .35 * abs(wave(t, 1.3))
    return p


MORE_POSES = frozenset(('march', 'limp', 'tiptoe', 'skip', 'crawl', 'jog', 'clap', 'salute', 'scratch_head', 'yawn', 'stretch', 'hug',
                        'punch', 'guard', 'beckon', 'shoo', 'cover_ears', 'cover_eyes', 'peek', 'flex', 'rub_hands', 'tap_foot', 'pray',
                        'meditate', 'squat', 'jumping_jack', 'sneeze', 'cough', 'blow', 'listen', 'shush', 'wipe_brow', 'check_watch',
                        'high_five', 'fist_pump', 'shake_fist', 'gasp', 'fan_self', 'balance', 'dangle', 'twirl', 'sway', 'tantrum',
                        'sweep', 'dig', 'saw', 'stir', 'pour', 'paint', 'slice', 'fish', 'row', 'drive', 'photo', 'strum', 'drum', 'sing', 'cycle'))


def blinking(t, seed):
    """Eyes close for 0.12 s every 2.5-4.5 s."""
    r = random.Random(seed)
    at = r.uniform(.4, 2.)
    while at < t + .2:
        if at <= t < at + .12:
            return True
        at += r.uniform(2.5, 4.5)
    return False


# ------------------------------------------------------------------ drawing (OpenCV)

INK = (30, 30, 30)


def bgr(hex_colour):
    h = hex_colour.lstrip('#')
    return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))


def shade(colour, k):
    return tuple(max(0, min(255, int(c * k))) for c in colour)


class Canvas:
    """Integer-safe anti-aliased drawing on a BGR frame (sub-pixel coordinates through cv2's shift)."""
    SHIFT = 3

    def __init__(self, cv2, frame):
        self.cv2, self.frame = cv2, frame
        self.k = 1 << self.SHIFT

    def p(self, pt):
        return (int(round(pt[0] * self.k)), int(round(pt[1] * self.k)))

    def line(self, a, b, colour, width):
        self.cv2.line(self.frame, self.p(a), self.p(b), colour, max(1, int(round(width))), self.cv2.LINE_AA, self.SHIFT)

    def circle(self, c, r, colour, width=-1):
        self.cv2.circle(self.frame, self.p(c), max(1, int(round(r * self.k))), colour, -1 if width < 0 else max(1, int(round(width))), self.cv2.LINE_AA, self.SHIFT)

    def ellipse(self, c, axes, angle, colour, width=-1, start=0, end=360):
        self.cv2.ellipse(self.frame, self.p(c), (max(1, int(round(axes[0] * self.k))), max(1, int(round(axes[1] * self.k)))), angle, start, end,
                         colour, -1 if width < 0 else max(1, int(round(width))), self.cv2.LINE_AA, self.SHIFT)

    def poly(self, pts, colour, outline=None, width=2):
        import numpy as np
        arr = np.array([self.p(q) for q in pts], dtype=np.int32)
        self.cv2.fillPoly(self.frame, [arr], colour, self.cv2.LINE_AA, self.SHIFT)
        if outline is not None:
            self.cv2.polylines(self.frame, [arr], True, outline, max(1, int(round(width))), self.cv2.LINE_AA, self.SHIFT)

    def polyline(self, pts, colour, width, closed=False):
        import numpy as np
        arr = np.array([self.p(q) for q in pts], dtype=np.int32)
        self.cv2.polylines(self.frame, [arr], closed, colour, max(1, int(round(width))), self.cv2.LINE_AA, self.SHIFT)


def limb(origin, angle, length, facing, size):
    rad = math.radians(angle)
    return (origin[0] + math.sin(rad) * length * size * facing, origin[1] + math.cos(rad) * length * size)


def rotate_about(pt, centre, degrees):
    r = math.radians(degrees)
    x, y = pt[0] - centre[0], pt[1] - centre[1]
    return (centre[0] + x * math.cos(r) - y * math.sin(r), centre[1] + x * math.sin(r) + y * math.cos(r))


HEAD_R, TORSO, SHOULDER, UPPER, FORE, THIGH, SHIN = .135, .27, .03, .16, .15, .19, .19


def skeleton(p, foot_x, ground, size, facing):
    """Joint positions for a pose: the standing leg keeps the feet on the ground, a jump lifts the whole body."""
    def reach(h, k):
        return THIGH * math.cos(math.radians(h)) + SHIN * math.cos(math.radians(h + k))
    seated = p.get('seated')
    hip_height = (SHIN + .02) if seated else max(reach(p['fh'], p['fk']), reach(p['bh'], p['bk']))
    hip = (foot_x, ground - (hip_height + p['lift'] + .015) * size)
    up = math.radians(p['lean'])
    neck = (hip[0] + math.sin(up) * TORSO * size * facing, hip[1] - math.cos(up) * TORSO * size)
    shoulder = (neck[0] - math.sin(up) * SHOULDER * size * facing, neck[1] + math.cos(up) * SHOULDER * size)
    j = dict(hip=hip, neck=neck, shoulder=shoulder)
    for side, s, e in (('f', 'fs', 'fe'), ('b', 'bs', 'be')):
        elbow = limb(shoulder, p[s], UPPER, facing, size)
        j[side + 'elbow'], j[side + 'hand'] = elbow, limb(elbow, p[s] + p[e], FORE, facing, size)
    for side, h, k in (('f', 'fh', 'fk'), ('b', 'bh', 'bk')):
        knee = limb(hip, p[h], THIGH, facing, size)
        j[side + 'knee'], j[side + 'foot'] = knee, limb(knee, p[h] + p[k], SHIN, facing, size)
    head_angle = p['lean'] + p['tilt']
    hr = math.radians(head_angle)
    j['head'] = (neck[0] + math.sin(hr) * (HEAD_R * .92) * size * facing, neck[1] - math.cos(hr) * (HEAD_R * .92) * size)
    j['head_angle'] = head_angle * facing
    if p['spin']:
        pivot = hip if abs(p['spin']) < 20 else (foot_x, ground - .03 * size)
        for key, value in list(j.items()):
            if isinstance(value, tuple):
                j[key] = rotate_about(value, pivot, p['spin'] * facing)
        j['head_angle'] += p['spin'] * facing
        if abs(p['spin']) > 45:
            # lying down: the body rests on the floor, not on the pivot point
            low = max(v[1] for v in j.values() if isinstance(v, tuple))
            shift = ground - low - .01 * size
            for key, value in list(j.items()):
                if isinstance(value, tuple):
                    j[key] = (value[0], value[1] + shift)
    return j


def draw_face(cv, centre, r, angle, facing, d, expression, p, t, seed, talking):
    """Eyes, brows and mouth of one of the 17 expressions, turned a little towards where the character looks."""
    look = facing * (.32 + .3 * p['turn'])
    def at(dx, dy):
        return rotate_about((centre[0] + dx * r, centre[1] + dy * r), centre, angle)
    e = expression
    eye_y = -.02
    spread = .3
    eyes = d.get('eyes', 'dot')
    closed = blinking(t, seed) and e not in ('sleeping', 'laughing', 'wink', 'dizzy', 'love')
    lw = max(1.5, r * .085)
    talking = max(talking or 0., float(p.get('mouth') or 0.))      # a yawn, a gasp or a song opens the mouth
    if e == 'embarrassed' or (e == 'love' and eyes not in ('zombie', 'glow')):
        for side in (-1, 1):
            cv.ellipse(at(look + side * .42, .2), (r * .13, r * .07), angle, (170, 160, 245))      # pink cheeks
    if e == 'sick':
        cv.ellipse(at(look * .9, .3), (r * .42, r * .22), angle, (150, 215, 170))                   # a green look round the mouth
    for side in (-1, 1):
        c = at(look + side * spread, eye_y)
        if e in MORE_EYES and eyes not in ('zombie', 'glow') and not (e == 'wink' and side == -1):
            more_eye(cv, e, c, r, angle, lw, t, side, facing)
            continue
        if e == 'sleeping' or closed:
            cv.line(at(look + side * spread - .11, eye_y), at(look + side * spread + .11, eye_y), INK, lw)
        elif e in ('laughing', 'happy') and e == 'laughing':
            cv.ellipse(c, (r * .12, r * .1), angle, INK, lw, 180, 360)
        elif e == 'surprised' or eyes == 'round':
            cv.circle(c, r * .15, (255, 255, 255))
            cv.circle(c, r * .15, INK, lw * .8)
            cv.circle((c[0] + facing * r * .03, c[1]), r * .07, INK)
        elif eyes == 'zombie':
            cv.circle(c, r * .13, (70, 80, 70))
            cv.circle(c, r * .05, (225, 230, 225))
        elif eyes == 'glow':
            cv.circle(c, r * .1, (80, 240, 250))
        else:
            ry = r * (.085 if e != 'tired' and eyes != 'sleepy' else .05)
            cv.ellipse(c, (r * .075, ry * 1.2), angle, INK)
            if e in ('tired', 'smug') or eyes == 'sleepy':
                cv.line(at(look + side * spread - .12, eye_y - .07), at(look + side * spread + .12, eye_y - .07), INK, lw)
    # brows: inner end height, outer end height (negative is up)
    brows = dict(neutral=(-.27, -.27), happy=(-.31, -.3), sad=(-.34, -.24), scared=(-.38, -.27), angry=(-.18, -.32),
                 surprised=(-.42, -.4), worried=(-.33, -.25), determined=(-.22, -.29), tired=(-.24, -.24), smug=(-.24, -.33),
                 disgusted=(-.2, -.27), crying=(-.36, -.24), laughing=(-.33, -.3), thinking=(-.27, -.36), sleeping=(-.25, -.25),
                 confused=(-.36, -.22), relieved=(-.3, -.27), excited=(-.4, -.36), bored=(-.22, -.24), embarrassed=(-.35, -.26),
                 sick=(-.32, -.24), dizzy=(-.3, -.36), love=(-.33, -.3), suspicious=(-.2, -.24), wink=(-.26, -.33)).get(e, (-.27, -.27))
    if eyes not in ('zombie', 'glow'):
        for side in (-1, 1):
            inner, outer = brows
            if e in ('thinking', 'confused', 'smug', 'suspicious', 'wink') and side == 1:
                inner, outer = inner - .07, outer - .06
            x0 = look + side * spread
            cv.line(at(x0 - side * .08, inner), at(x0 + side * .14, outer), INK, lw * 1.05)
    m = at(look * .9, .36)
    mw = r * .2
    if talking and e not in ('sleeping',):
        cv.ellipse(m, (mw * .55, r * (.06 + .09 * talking)), angle, (60, 40, 50))
        cv.ellipse(m, (mw * .55, r * (.06 + .09 * talking)), angle, INK, lw * .8)
    elif e in ('happy', 'relieved', 'love'):
        cv.ellipse(at(look * .9, .26), (mw * .9, r * .14), angle, INK, lw, 20, 160)
    elif e == 'excited':
        cv.ellipse(at(look * .9, .3), (mw * 1.05, r * .18), angle, (60, 40, 50), -1, 0, 180)
        cv.ellipse(at(look * .9, .3), (mw * 1.05, r * .18), angle, INK, lw, 0, 180)
        cv.line(at(look * .9 - .21, .3), at(look * .9 + .21, .3), INK, lw)
    elif e == 'wink':
        cv.ellipse(at(look * .9 + .03, .27), (mw * .85, r * .12), angle, INK, lw, 15, 150)
    elif e in ('bored', 'suspicious'):
        cv.line(at(look * .9 - .1, .38 + (.03 if e == 'suspicious' else 0)), at(look * .9 + .12, .38 - (.02 if e == 'suspicious' else 0)), INK, lw)
    elif e in ('sick', 'dizzy', 'embarrassed'):
        amp = .045 if e != 'embarrassed' else .025
        pts = [at(look * .9 + dx, .38 + amp * math.sin(dx * 40 + (t * 6 if e == 'dizzy' else 0))) for dx in (-.16, -.08, 0, .08, .16)]
        cv.polyline(pts, INK, lw)
    elif e == 'laughing':
        cv.ellipse(at(look * .9, .3), (mw, r * .16), angle, (60, 40, 50), -1, 0, 180)
        cv.ellipse(at(look * .9, .3), (mw, r * .16), angle, INK, lw, 0, 180)
        cv.line(at(look * .9 - .2, .3), at(look * .9 + .2, .3), INK, lw)
    elif e in ('sad', 'crying', 'disgusted'):
        cv.ellipse(at(look * .9, .45), (mw * .8, r * .1), angle, INK, lw, 200, 340)
    elif e in ('surprised', 'scared') or eyes == 'zombie':
        cv.ellipse(m, (mw * .45, r * (.12 if e == 'surprised' or eyes == 'zombie' else .08)), angle, (60, 40, 50))
        cv.ellipse(m, (mw * .45, r * (.12 if e == 'surprised' or eyes == 'zombie' else .08)), angle, INK, lw * .8)
    elif e == 'angry':
        cv.ellipse(at(look * .9, .44), (mw * .7, r * .08), angle, INK, lw, 200, 340)
    elif e == 'smug':
        cv.ellipse(at(look * .9 + .05, .3), (mw * .7, r * .09), angle, INK, lw, 10, 120)
    elif e in ('worried', 'confused'):
        pts = [at(look * .9 + dx, .37 + .03 * math.sin(dx * 30)) for dx in (-.14, -.07, 0, .07, .14)]
        cv.polyline(pts, INK, lw)
    elif e == 'sleeping':
        cv.line(at(look * .9 - .06, .37), at(look * .9 + .06, .37), INK, lw)
    elif eyes == 'glow':
        pass
    else:
        cv.line(at(look * .9 - .1, .36), at(look * .9 + .1, .36), INK, lw)
    if e in ('scared', 'worried') and eyes != 'zombie':
        drop = at(-facing * .75, -.25)
        cv.ellipse(drop, (r * .07, r * .11), angle, (230, 200, 120))
    if e == 'crying':
        for side in (-1, 1):
            c = at(look + side * spread, .12 + (t * .9 % .5))
            cv.ellipse(c, (r * .045, r * .08), angle, (235, 190, 120))
    if e == 'embarrassed':
        cv.ellipse(at(facing * .78, -.32), (r * .07, r * .11), angle, (230, 200, 120))


MORE_EYES = ('excited', 'bored', 'embarrassed', 'sick', 'dizzy', 'love', 'suspicious', 'wink')


def more_eye(cv, e, c, r, angle, lw, t, side, facing):
    """One eye of the 25 Nov expressions."""
    if e == 'excited':
        cv.circle(c, r * .14, (255, 255, 255))
        cv.circle(c, r * .14, INK, lw * .8)
        cv.circle((c[0] + facing * r * .02, c[1] + r * .01), r * .09, INK)
        cv.circle((c[0] + facing * r * .045, c[1] - r * .035), r * .03, (255, 255, 255))
    elif e in ('bored', 'suspicious', 'sick'):
        ry = r * (.05 if e != 'suspicious' else .04)
        cv.ellipse((c[0], c[1] + r * .02), (r * .075, ry * 1.2), angle, INK)
        lid = -.03 if e != 'suspicious' else -.01
        cv.line((c[0] - r * .12, c[1] + lid * r), (c[0] + r * .12, c[1] + lid * r), INK, lw)
    elif e == 'embarrassed':
        cv.ellipse((c[0] - facing * r * .03, c[1] + r * .05), (r * .07, r * .08), angle, INK)     # looking down and away
    elif e == 'dizzy':
        # spiral eyes that turn
        pts = []
        for k in range(16):
            a_ = k * .55 + t * 8 * side
            rr = r * .02 + r * .009 * k
            pts.append((c[0] + math.cos(a_) * rr, c[1] + math.sin(a_) * rr))
        cv.polyline(pts, INK, lw * .8)
    elif e == 'love':
        beat = 1 + .12 * max(0., math.sin(t * 7))
        h = r * .12 * beat
        cv.circle((c[0] - h * .5, c[1] - h * .2), h * .55, (70, 60, 220))
        cv.circle((c[0] + h * .5, c[1] - h * .2), h * .55, (70, 60, 220))
        cv.poly([(c[0] - h * 1.02, c[1]), (c[0] + h * 1.02, c[1]), (c[0], c[1] + h * 1.1)], (70, 60, 220))
    elif e == 'wink':
        cv.ellipse((c[0], c[1] + r * .02), (r * .11, r * .08), angle, INK, lw, 200, 340)


def draw_hair(cv, centre, r, angle, facing, d, behind):
    hair, colour = d.get('hair', 'none'), bgr(d.get('hair_colour', '#1E1E1E'))
    def at(dx, dy):
        return rotate_about((centre[0] + dx * r, centre[1] + dy * r), centre, angle)
    lw = max(2., r * .1)
    if behind:
        if hair == 'long':
            cv.poly([at(-1.05, -.2), at(1.05, -.2), at(1.12, 1.15), at(-1.12, 1.15)], colour, INK, lw * .8)
        elif hair == 'ponytail':
            cv.ellipse(at(-facing * 1.05, .15), (r * .32, r * .6), angle - facing * 25, colour)
            cv.ellipse(at(-facing * 1.05, .15), (r * .32, r * .6), angle - facing * 25, INK, lw * .8)
        elif hair == 'bun':
            cv.circle(at(0, -1.18), r * .42, colour)
            cv.circle(at(0, -1.18), r * .42, INK, lw * .8)
        elif hair == 'hood':
            cv.circle(at(0, .05), r * 1.22, colour)
            cv.circle(at(0, .05), r * 1.22, INK, lw * .8)
        return
    if hair == 'tuft':
        for dx, bend in ((-.18, -.45), (0., .1), (.2, .5)):
            base = at(dx, -.95)
            mid = at(dx + bend * .25, -1.25)
            tip = at(dx + bend * .45, -1.38)
            cv.polyline([base, mid, tip], colour, lw * 1.05)
    elif hair == 'spiky':
        pts = []
        for k in range(7):
            a = math.radians(-160 + k * 23.3)
            pts.append(at(math.cos(a) * 1.02, math.sin(a) * 1.02))
            b = math.radians(-160 + k * 23.3 + 11.6)
            pts.append(at(math.cos(b) * 1.4, math.sin(b) * 1.4))
        pts.append(at(math.cos(math.radians(3)) * 1.02, math.sin(math.radians(3)) * 1.02))
        cv.poly(pts + [at(.6, -.2), at(-.6, -.2)], colour, INK, lw * .7)
    elif hair in ('bun', 'long', 'ponytail', 'curly', 'beanie', 'cap', 'helmet', 'signature'):
        if hair == 'curly':
            for k in range(9):
                a = math.radians(-175 + k * 21)
                cv.circle(at(math.cos(a) * .98, math.sin(a) * .98), r * .3, colour)
            cv.ellipse(centre, (r * 1.0, r * 1.0), angle, colour, -1, 185, 355)
        elif hair == 'signature':
            # three strands at the temple under the beanie, the beanie, its cream fold, the pompom, the pencil; the fold
            # sits above the brows so the face keeps all its expressions
            for dx in (.5, .64, .78):
                cv.polyline([at(facing * dx, -.5), at(facing * (dx + .1), -.36), at(facing * (dx + .04), -.27)], INK, lw * .9)
            cv.ellipse(at(0, -.5), (r * 1.02, r * .95), angle, colour, -1, 180, 360)
            cv.ellipse(at(0, -.5), (r * 1.02, r * .95), angle, INK, lw * .8, 180, 360)
            for k in (-.55, -.2, .15, .5):
                cv.line(at(k, -1.15 + abs(k) * .4), at(k, -.7), shade(colour, .8), lw * .5)
            band = bgr(d.get('hat_band', '#F1E6CF'))
            cv.poly([at(-1.06, -.68), at(1.06, -.68), at(1.0, -.42), at(-1.0, -.42)], band, INK, lw * .8)
            cv.circle(at(-facing * .25, -1.5), r * .2, band)
            cv.circle(at(-facing * .25, -1.5), r * .2, INK, lw * .7)
            if 'pencil' in (d.get('marks') or []):
                a0, a1 = at(-facing * .55, -.56), at(-facing * 1.45, -.9)
                cv.line(a0, a1, (60, 190, 240), lw * 1.5)
                cv.line(a1, at(-facing * 1.6, -.96), INK, lw * 1.1)
                cv.line(a0, at(-facing * .45, -.52), (170, 170, 230), lw * 1.5)
        elif hair == 'beanie':
            cv.ellipse(at(0, -.25), (r * 1.06, r * 1.0), angle, colour, -1, 180, 360)
            cv.ellipse(at(0, -.25), (r * 1.06, r * 1.0), angle, INK, lw * .8, 180, 360)
            cv.poly([at(-1.1, -.38), at(1.1, -.38), at(1.1, -.12), at(-1.1, -.12)], shade(colour, .85), INK, lw * .8)
        elif hair == 'cap':
            cv.ellipse(at(0, -.3), (r * 1.03, r * .85), angle, colour, -1, 180, 360)
            cv.ellipse(at(0, -.3), (r * 1.03, r * .85), angle, INK, lw * .8, 180, 360)
            cv.poly([at(facing * .2, -.36), at(facing * 1.55, -.3), at(facing * 1.5, -.18), at(facing * .2, -.24)], colour, INK, lw * .8)
        elif hair == 'helmet':
            cv.ellipse(at(0, -.18), (r * 1.12, r * 1.05), angle, colour, -1, 180, 360)
            cv.ellipse(at(0, -.18), (r * 1.12, r * 1.05), angle, INK, lw * .8, 180, 360)
            cv.line(at(-1.2, -.18), at(1.2, -.18), INK, lw)
        else:
            # a hair cap over the top third of the head, with a fringe that dips towards where the character faces
            arc = [at(math.cos(math.radians(a)) * 1.04, math.sin(math.radians(a)) * 1.04) for a in range(192, 349, 6)]
            fringe = [at(.92, -.36), at(.45 * facing, -.5), at(-.1 * facing, -.42), at(-.6 * facing, -.5), at(-.92, -.36)]
            if facing < 0:
                fringe = [at(.92, -.36), at(.6, -.5), at(.1, -.42), at(-.45, -.5), at(-.92, -.36)]
            cv.poly(arc + fringe, colour)
            cv.polyline(arc, INK, lw * .8)


def draw_torso(cv, j, size, facing, d):
    colour, second = bgr(d.get('top_colour', '#E3A42B')), bgr(d.get('second_colour', '#FFFFFF'))
    top = d.get('top', 'tshirt')
    hip, neck = j['hip'], j['neck']
    ax, ay = neck[0] - hip[0], neck[1] - hip[1]
    length = math.hypot(ax, ay) or 1.
    nx, ny = -ay / length, ax / length
    def at(along, across):
        return (hip[0] + ax * along + nx * across * size, hip[1] + ay * along + ny * across * size)
    w_top, w_bot = .088, .098
    bottom = -.08 if top in ('tshirt', 'vest', 'uniform', 'jacket', 'sweater', 'hoodie') else -.35 if top in ('dress', 'coat') else -.12
    flare = .13 if top == 'dress' else .095 if top == 'coat' else w_bot
    outline = max(2., size * .012)
    shape = [at(.98, -w_top), at(.98, w_top), at(bottom, flare), at(bottom, -flare)]
    if top == 'hoodie':
        cv.ellipse(at(1.02, 0), (size * .085, size * .045), 0, shade(colour, .82))
        cv.ellipse(at(1.02, 0), (size * .085, size * .045), 0, INK, outline)
    cv.poly(shape, colour, INK, outline)
    lw = max(1.5, size * .008)
    if top in ('jacket', 'coat', 'vest', 'uniform'):
        cv.line(at(.95, 0), at(bottom + .02, 0), shade(colour, .6) if top != 'jacket' else INK, lw)
    if top == 'jacket':
        cv.poly([at(.97, -.025), at(.97, .025), at(.6, 0)], second)
    if top == 'hoodie':
        cv.poly([at(.25, -.045), at(.25, .045), at(.05, .055), at(.05, -.055)], shade(colour, .85), INK, lw)
        cv.line(at(.95, -.02), at(.72, -.025), INK, lw)
        cv.line(at(.95, .02), at(.72, .025), INK, lw)
    if top == 'apron':
        cv.poly([at(.75, -.05), at(.75, .05), at(-.1, .065), at(-.1, -.065)], second, INK, lw)
    if top == 'uniform':
        for k in (.75, .5, .25):
            cv.circle(at(k, 0), size * .006, (210, 200, 120))
    if top == 'sweater':
        for k in (.1, .9):
            cv.line(at(k, -w_bot), at(k, w_bot), shade(colour, .78), lw)
    acc = d.get('accessory', 'none')
    if acc in ('badge', 'lanyard'):
        if acc == 'lanyard':
            cv.line(at(.97, -.03), at(.62, 0), (200, 120, 40), lw)
            cv.line(at(.97, .03), at(.62, 0), (200, 120, 40), lw)
        b = at(.55 if acc == 'lanyard' else .72, .035 * facing)
        cv.poly([(b[0] - size * .02, b[1] - size * .014), (b[0] + size * .02, b[1] - size * .014),
                 (b[0] + size * .02, b[1] + size * .014), (b[0] - size * .02, b[1] + size * .014)], (245, 245, 245), INK, lw * .7)
    if acc == 'scarf':
        cv.poly([at(1.0, -.08), at(1.0, .08), at(.88, .08), at(.88, -.08)], second, INK, lw)
        cv.poly([at(.9, .02 * facing), at(.9, .06 * facing), at(.6, .07 * facing), at(.6, .03 * facing)], second, INK, lw)
    if acc == 'bowtie':
        c = at(.95, 0)
        cv.poly([c, (c[0] - size * .03, c[1] - size * .015), (c[0] - size * .03, c[1] + size * .015)], (60, 60, 200))
        cv.poly([c, (c[0] + size * .03, c[1] - size * .015), (c[0] + size * .03, c[1] + size * .015)], (60, 60, 200))


def draw_figure(cv, d, p, foot_x, ground, size, facing, expression='neutral', t=0., seed=0, talking=0., prop='none', shadow=True, tool=None, variant=None):
    """One character: shadow, back limbs, torso, front limbs, head with hair and face, and a held prop."""
    j = skeleton(p, foot_x, ground, size, facing)
    if p.get('lift_two'):
        j['lift_two'] = True
    lw = max(2.5, size * .02)
    legs = bgr(d.get('legs', '#1E1E1E'))
    if shadow and abs(p.get('spin', 0)) < 45:
        soft_shadow(cv, (foot_x, ground + size * .006), size * .15 * (1 - min(.5, p['lift'] * 3)), size * .022)
    if p.get('seated') and not p.get('on_furniture') and not p.get('bike'):
        seat = (j['hip'][0] - facing * size * .03, j['hip'][1] + size * .03)
        cv.poly([(seat[0] - size * .12, seat[1]), (seat[0] + size * .12, seat[1]), (seat[0] + size * .12, ground), (seat[0] - size * .12, ground)],
                (64, 84, 110), INK, max(2., size * .01))
    if d.get('accessory') == 'backpack':
        c = j['hip'][0] * .45 + j['neck'][0] * .55 - facing * size * .09, j['hip'][1] * .45 + j['neck'][1] * .55
        cv.poly([(c[0] - size * .05, c[1] - size * .1), (c[0] + size * .05, c[1] - size * .1), (c[0] + size * .05, c[1] + size * .09),
                 (c[0] - size * .05, c[1] + size * .09)], shade(bgr(d.get('second_colour', '#888888')), .7), INK, max(2., size * .01))
    head_r = HEAD_R * size
    draw_hair(cv, j['head'], head_r, j['head_angle'], facing, d, behind=True)
    for side in ('b',):
        cv.line(j['hip'], j[side + 'knee'], legs, lw)
        cv.line(j[side + 'knee'], j[side + 'foot'], legs, lw)
        foot(cv, j, side, size, facing, legs, lw, p)
        cv.line(j['shoulder'], j[side + 'elbow'], INK, lw)
        cv.line(j[side + 'elbow'], j[side + 'hand'], INK, lw)
    cv.line(j['hip'], j['neck'], INK, lw)
    draw_torso(cv, j, size, facing, d)
    cv.line(j['hip'], j['fknee'], legs, lw)
    cv.line(j['fknee'], j['ffoot'], legs, lw)
    foot(cv, j, 'f', size, facing, legs, lw, p)
    if tool is not None:
        draw_tool(cv, tool, j, size, facing)
    elif prop != 'none':
        draw_prop(cv, prop, j, size, facing, t, variant)
    cv.line(j['shoulder'], j['felbow'], INK, lw)
    cv.line(j['felbow'], j['fhand'], INK, lw)
    for side in ('f', 'b'):
        cv.circle(j[side + 'hand'], lw * .62, INK)
    cv.circle(j['head'], head_r, bgr(d.get('skin', '#FFFFFF')))
    cv.circle(j['head'], head_r, INK, max(2.5, size * .016))
    draw_hair(cv, j['head'], head_r, j['head_angle'], facing, d, behind=False)
    draw_face(cv, j['head'], head_r, j['head_angle'], facing, d, expression, p, t, seed, talking)
    marks = d.get('marks') or []
    if 'bandaid' in marks and expression != 'sleeping':
        c = rotate_about((j['head'][0] - facing * .48 * head_r, j['head'][1] + .2 * head_r), j['head'], j['head_angle'])
        cv.ellipse(c, (head_r * .2, head_r * .085), j['head_angle'] - facing * 20, (150, 200, 238))
        cv.ellipse(c, (head_r * .2, head_r * .085), j['head_angle'] - facing * 20, INK, max(1., head_r * .035))
        cv.line((c[0] - head_r * .03, c[1] - head_r * .04), (c[0] + head_r * .03, c[1] + head_r * .04), (110, 160, 210), max(1., head_r * .03))
    if 'freckles' in marks:
        for dx, dy in ((-.1, .14), (.02, .18), (.14, .14)):
            for side in (-1, 1):
                cv.circle(rotate_about((j['head'][0] + (facing * .3 + side * .32 + dx) * head_r, j['head'][1] + dy * head_r), j['head'], j['head_angle']), head_r * .025, (120, 150, 190))
    if 'scar' in marks:
        a = rotate_about((j['head'][0] + facing * .5 * head_r, j['head'][1] - .45 * head_r), j['head'], j['head_angle'])
        cv.line(a, (a[0] + facing * head_r * .12, a[1] + head_r * .2), INK, max(1., head_r * .04))
    acc = d.get('accessory')
    if acc == 'glasses':
        look = facing * .32
        for side in (-1, 1):
            c = rotate_about((j['head'][0] + (look + side * .3) * head_r, j['head'][1] - .02 * head_r), j['head'], j['head_angle'])
            cv.circle(c, head_r * .2, INK, max(1.5, head_r * .07))
    elif acc == 'headphones':
        cv.ellipse(j['head'], (head_r * 1.1, head_r * 1.1), j['head_angle'], INK, max(2., head_r * .12), 190, 350)
        for side in (-1, 1):
            c = rotate_about((j['head'][0] + side * head_r * 1.02, j['head'][1]), j['head'], j['head_angle'])
            cv.ellipse(c, (head_r * .16, head_r * .3), j['head_angle'], (60, 60, 200))
    elif acc == 'mustache':
        c = rotate_about((j['head'][0] + facing * .3 * head_r, j['head'][1] + .26 * head_r), j['head'], j['head_angle'])
        cv.ellipse(c, (head_r * .26, head_r * .09), j['head_angle'], bgr(d.get('hair_colour', '#1E1E1E')))
    if p.get('arm_over'):
        # a hand at the mouth, the eyes, the ear or the brow is seen in front of the big head, not hidden behind it
        cv.line(j['shoulder'], j['felbow'], INK, lw)
        cv.line(j['felbow'], j['fhand'], INK, lw)
        cv.circle(j['fhand'], lw * .62, INK)
    if p.get('bar'):
        y = min(j['fhand'][1], j['bhand'][1]) - lw * .3
        xs = (j['fhand'][0], j['bhand'][0])
        cv.line((min(xs) - size * .18, y), (max(xs) + size * .18, y), (90, 90, 95), lw * 1.6)
        for hand in ('fhand', 'bhand'):
            cv.circle(j[hand], lw * .7, INK)
    if p.get('bike'):
        # a bicycle under the rider: two spoked wheels, the frame from the seat to the cranks, the bars at the hands
        wr = size * .17
        gy = ground - wr
        hip = j['hip']
        rear, front = (hip[0] - facing * size * .24, gy), (hip[0] + facing * size * .44, gy)
        crank = (hip[0] + facing * size * .06, gy)
        steel = (40, 60, 170)
        for c in (rear, front):
            cv.circle(c, wr, INK, lw * .9)
            for k in range(4):
                a = math.radians(k * 45 + t * 400 * facing)
                cv.line((c[0] - math.cos(a) * wr, c[1] - math.sin(a) * wr), (c[0] + math.cos(a) * wr, c[1] + math.sin(a) * wr), (150, 150, 150), lw * .25)
        bars = ((j['fhand'][0] + j['bhand'][0]) / 2, (j['fhand'][1] + j['bhand'][1]) / 2)
        head = (front[0] - facing * size * .06, bars[1] + size * .06)
        for a, b in ((rear, crank), (crank, hip), (hip, rear), (hip, head), (crank, head), (head, front), (head, bars)):
            cv.line(a, b, steel, lw * .9)
        cv.line((hip[0] - facing * size * .05, hip[1]), (hip[0] + facing * size * .04, hip[1]), INK, lw * 1.3)      # the saddle
        cv.circle(crank, size * .02, INK)
        if p.get('cargo'):
            # 29 Nov cake: a front basket at the bars with the box in it
            bx = bars[0] + facing * size * .12
            by = bars[1] + size * .06
            cv.poly([(bx - size * .1, by), (bx + size * .1, by), (bx + size * .08, by + size * .12), (bx - size * .08, by + size * .12)], (60, 90, 140), INK, lw * .6)
            cv.poly([(bx - size * .08, by - size * .14), (bx + size * .08, by - size * .14), (bx + size * .08, by), (bx - size * .08, by)], (120, 170, 210), INK, lw * .6)
    if p.get('vehicle'):
        draw_driven(cv, p['vehicle'], j, size, facing, ground, head_r, lw, t)
    if p.get('wheel'):
        c = ((j['fhand'][0] + j['bhand'][0]) / 2 + facing * size * .02, (j['fhand'][1] + j['bhand'][1]) / 2)
        cv.line(c, (c[0] + facing * size * .08, c[1] + size * .16), (70, 70, 70), lw * 1.2)
        cv.ellipse(c, (size * .025, size * .075), 0, INK, lw * 1.3)
        cv.circle(j['fhand'], lw * .62, INK)
    if expression == 'sleeping':
        draw_zzz(cv, j['head'], head_r, t)
    return j


def draw_driven(cv, kind, j, size, facing, ground, head_r, lw, t):
    """The vehicle around a driver, cut away at the window: the body below the waist hides the legs, the roof and the
    pillars frame him, the wheels turn (29 Nov snow bus)."""
    hip, head = j['hip'], j['head']
    if kind == 'rowboat':
        # a small wooden rowing boat at the waterline, the oars from the hands into the water
        wood, dark = (60, 110, 160), (40, 75, 110)
        top = hip[1] - size * .12
        stern, bow = hip[0] - facing * size * .9, hip[0] + facing * size * .8
        water = ground - size * .02
        cv.poly([(stern, top), (bow + facing * size * .15, top - size * .08), (bow - facing * size * .1, water), (stern + facing * size * .15, water)], wood, INK, lw * .8)
        cv.line((stern, top + size * .06), (bow + facing * size * .1, top - size * .02), dark, lw * .7)
        dip = math.sin(t * 2 * math.pi * .7)
        for hand in ('fhand', 'bhand'):
            hx, hy = j[hand]
            tip = (hx - facing * size * (.55 + .2 * dip), water + size * .05)
            cv.line((hx, hy), tip, (70, 120, 160), lw * .9)
            cv.ellipse(tip, (size * .08, size * .025), 0, (70, 120, 160))
        return
    bus = kind == 'bus'
    length = size * (2.9 if bus else 1.6 if kind == 'car' else 2.2)
    front = hip[0] + facing * size * .62
    back = front - facing * length
    belt = hip[1] - size * .2           # the body comes up to his chest: the legs and the seat are inside
    roof = min(head[1] - head_r * 1.9, belt - size * (.78 if bus else .5))
    bottom = ground - size * .04
    body = {'bus': (39, 181, 233), 'truck': (60, 90, 170), 'car': (50, 60, 178)}.get(kind, (50, 60, 178))
    nose = front + facing * size * (.08 if bus else .25)
    cv.poly([(back, belt), (front, belt), (nose, belt + (bottom - belt) * .35), (nose, bottom), (back, bottom)], body, INK, lw * .8)
    cv.line((back, roof), (front - facing * size * (.0 if bus else .12), roof), body, lw * 2.6)
    cv.line((back, roof), (front - facing * size * (.0 if bus else .12), roof), INK, lw * .5)
    cv.line((front - facing * size * (.0 if bus else .12), roof), (nose, belt + (bottom - belt) * .2), body, lw * 2.2)
    cv.line((back, roof), (back, belt), body, lw * 2.2)
    if bus:
        for k in range(1, 5):
            xx = back + (front - back) * k / 5
            cv.line((xx, roof), (xx, belt), body, lw * 1.6)
        cv.line((back, belt + (bottom - belt) * .45), (nose, belt + (bottom - belt) * .45), INK, lw * .6)
    wr = size * (.2 if bus else .15)
    for cx in (back + (front - back) * .18, back + (front - back) * .86):
        cv.circle((cx, ground - wr), wr, (40, 42, 46))
        cv.circle((cx, ground - wr), wr * .45, (160, 163, 170))
        a = t * 9
        cv.line((cx - math.cos(a) * wr * .4, ground - wr - math.sin(a) * wr * .4), (cx + math.cos(a) * wr * .4, ground - wr + math.sin(a) * wr * .4), INK, lw * .4)
    cv.circle((nose - facing * size * .02, belt + (bottom - belt) * .55), size * .035, (170, 235, 250))


def soft_shadow(cv, centre, rx, ry, alpha=.28):
    """A see-through contact shadow: only the small box around it is blended."""
    import numpy as np
    h, w = cv.frame.shape[:2]
    x0, x1 = int(max(0, centre[0] - rx - 2)), int(min(w, centre[0] + rx + 3))
    y0, y1 = int(max(0, centre[1] - ry - 2)), int(min(h, centre[1] + ry + 3))
    if x1 <= x0 or y1 <= y0:
        return
    roi = cv.frame[y0:y1, x0:x1]
    mask = np.zeros(roi.shape[:2], np.uint8)
    cv.cv2.ellipse(mask, (int(centre[0] - x0), int(centre[1] - y0)), (max(1, int(rx)), max(1, int(ry))), 0, 0, 360, 255, -1, cv.cv2.LINE_AA)
    k = (mask.astype(np.float32) / 255. * alpha)[..., None]
    roi[:] = (roi * (1 - k)).astype(np.uint8)


def foot(cv, j, side, size, facing, colour, lw, p):
    f = j[side + 'foot']
    if abs(p.get('spin', 0)) > 45:
        return
    cv.line(f, (f[0] + facing * size * .045, f[1]), colour, lw * 1.15)


def draw_zzz(cv, centre, r, t):
    for k in range(3):
        u = (t * .5 + k / 3) % 1.
        pos = (centre[0] + r * (1.0 + u * 1.2), centre[1] - r * (1.0 + u * 1.6))
        s = r * (.18 + .12 * u)
        cv.polyline([(pos[0] - s, pos[1] - s), (pos[0] + s, pos[1] - s), (pos[0] - s, pos[1] + s), (pos[0] + s, pos[1] + s)], INK, max(1.5, r * .07))


BIG = dict(toy_boat=(.3, .2), box=(.22, .17), bucket=(.15, .15), blanket=(.27, .13), pillow=(.21, .1), bottles=(.19, .15), jug=(.12, .17), tray=(.28, .035),
           plank=(.58, .04), chair=(.2, .3), basket=(.21, .12), ladder=(.56, .13), pot=(.17, .12), ice=(.16, .13))
LONG = ('plank', 'ladder')
HANG = ('bucket', 'jug', 'bag', 'lantern', 'extinguisher')
TWO = ('toy_boat', 'box', 'blanket', 'pillow', 'bottles', 'tray', 'chair', 'basket', 'laptop', 'pot', 'ice')


def grip(p, prop, action):
    """Arms that really hold the object (24 Nov mall video: a curtain was a speck beside a swinging arm): a box or a
    folded curtain in both arms against the belly, a bucket hanging from a straight arm, a plank level in both hands."""
    if prop in TWO or prop in LONG:
        if action in ('walk', 'carry', 'idle', 'stare', 'hold', 'look_around', 'sneak', 'run', 'shamble', 'talk'):
            low = prop in LONG
            p.update(fs=48. if low else 58., fe=30. if low else 40., bs=44. if low else 54., be=34. if low else 44.)
            if action in ('idle', 'stare', 'hold', 'look_around', 'talk'):
                p['lean'] = -3.
    elif prop in HANG and action == 'lift':
        p['lift_two'] = True              # lifted up in both hands, not hanging onto the head
    elif prop in HANG and action in ('walk', 'carry', 'idle', 'stare', 'hold', 'look_around', 'sneak', 'shamble'):
        p.update(fs=10. + p.get('fs', 0.) * .15, fe=-2.)
    return p


def draw_big(cv, prop, c, s, facing, t=0., variant=None):
    """One of the big carried objects centred on c (the hands' middle, or its place on the floor)."""
    lw = max(1.5, s * .009)
    if prop == 'bucket' and variant == 'popcorn':
        # a cinema popcorn bucket: red and white stripes, popcorn heaped over the rim (24 Nov: the mall's buckets came out as a grey pail)
        w, h = BIG[prop][0] * s, BIG[prop][1] * s * 1.15
        x0, x1, y0, y1 = c[0] - w / 2, c[0] + w / 2, c[1] - h / 2, c[1] + h / 2
        for k in range(4):
            cv.circle((x0 + w * (.18 + k * .21), y0 + h * .02 - (k % 2) * h * .06), w * .17, (175, 228, 248))
            cv.circle((x0 + w * (.18 + k * .21), y0 + h * .02 - (k % 2) * h * .06), w * .17, INK, lw * .7)
        cv.poly([(x0, y0 + h * .08), (x1, y0 + h * .08), (x1 - w * .12, y1), (x0 + w * .12, y1)], (245, 245, 245), INK, lw)
        for k in range(3):
            a0 = x0 + w * (.12 + k * .3)
            cv.poly([(a0, y0 + h * .1), (a0 + w * .15, y0 + h * .1), (a0 + w * .15 - w * .03, y1 - lw), (a0 + w * .03, y1 - lw)], (50, 50, 205))
        cv.polyline([(x0, y0 + h * .08), (x1, y0 + h * .08), (x1 - w * .12, y1), (x0 + w * .12, y1)], INK, lw, closed=True)
        return
    w, h = BIG[prop][0] * s, BIG[prop][1] * s
    x0, x1, y0, y1 = c[0] - w / 2, c[0] + w / 2, c[1] - h / 2, c[1] + h / 2
    rect = lambda a, b, cc, dd: [(a, b), (cc, b), (cc, dd), (a, dd)]
    if prop in MORE_BIG:
        draw_more_big(cv, prop, c, s, facing, t, x0, x1, y0, y1, w, h, lw, rect)
        return
    if prop == 'box':
        cv.poly(rect(x0, y0, x1, y1), (95, 150, 196), INK, lw)
        cv.poly([(x0, y0), (x1, y0), (x1 - w * .1, y0 - h * .16), (x0 + w * .1, y0 - h * .16)], (120, 175, 215), INK, lw)
        cv.line((c[0], y0 - h * .16), (c[0], y0 + h * .45), (200, 215, 225), lw * 1.6)
        cv.line((x0 + w * .12, y1 - h * .3), (x0 + w * .38, y1 - h * .3), (60, 100, 140), lw * .8)
    elif prop == 'bucket':
        cv.ellipse((c[0], y0 - h * .02), (w * .7, h * .55), 0, INK, lw, 180, 360)          # the handle
        cv.poly([(x0, y0), (x1, y0), (x1 - w * .14, y1), (x0 + w * .14, y1)], (170, 175, 180), INK, lw)
        cv.ellipse((c[0], y0), (w / 2, h * .1), 0, (120, 125, 130), lw)
        cv.line((x0 + w * .04, y0 + h * .35), (x1 - w * .04, y0 + h * .35), (130, 135, 140), lw * .8)
    elif prop == 'blanket':
        col = (60, 45, 150)
        cv.poly([(x0 + w * .06, y0), (x1 - w * .06, y0), (x1, y0 + h * .3), (x1, y1 - h * .1), (x1 - w * .06, y1), (x0 + w * .06, y1), (x0, y1 - h * .1), (x0, y0 + h * .3)],
                col, INK, lw)
        for k in (1, 2):
            yy = y0 + h * k / 3
            cv.line((x0 + w * .04, yy), (x1 - w * .04, yy), shade(col, .65), lw * .9)
        # a corner hangs down past the arms
        sway = math.sin((t or 0) * 2.2) * w * .03
        if t is not None:
            cv.poly([(x1 - w * .25, y1 - h * .1), (x1 - w * .05, y1 - h * .1), (x1 - w * .08 + sway, y1 + h * 1.1), (x1 - w * .2 + sway, y1 + h * .95)], shade(col, .85), INK, lw)
    elif prop == 'pillow':
        cv.ellipse(c, (w / 2, h / 2), 0, (225, 225, 235))
        cv.ellipse(c, (w / 2, h / 2), 0, INK, lw)
        cv.line((c[0] - w * .3, c[1]), (c[0] + w * .3, c[1]), (190, 190, 200), lw * .8)
    elif prop == 'bottles':
        bw = w / 3.4
        for k in range(3):
            bx = x0 + w * .08 + k * bw * 1.08
            cv.poly(rect(bx, y0 + h * .25, bx + bw, y1), (215, 185, 130), INK, lw)
            cv.poly(rect(bx + bw * .3, y0, bx + bw * .7, y0 + h * .25), (215, 185, 130), INK, lw)
            cv.poly(rect(bx + bw * .25, y0 - h * .06, bx + bw * .75, y0 + h * .02), (190, 80, 40), INK, lw * .7)
            cv.line((bx + bw * .2, y0 + h * .4), (bx + bw * .2, y1 - h * .1), (245, 235, 220), lw)
        cv.poly(rect(x0, y0 + h * .55, x1, y0 + h * .8), (230, 230, 230), INK, lw * .8)
    elif prop == 'jug':
        cv.poly([(x0, y0 + h * .3), (x1, y0 + h * .3), (x1, y1), (x0, y1)], (225, 200, 150), INK, lw)
        cv.poly([(x0 + w * .15, y0 + h * .3), (x0 + w * .35, y0 + h * .05), (x1 - w * .35, y0 + h * .05), (x1 - w * .15, y0 + h * .3)], (225, 200, 150), INK, lw)
        cv.poly(rect(c[0] - w * .14, y0 - h * .06, c[0] + w * .14, y0 + h * .06), (60, 120, 200), INK, lw * .7)
        cv.line((x0 + w * .15, y0 + h * .5), (x0 + w * .15, y1 - h * .12), (250, 240, 225), lw)
    elif prop == 'toy_boat':
        # a wooden hull with a mast and a white sail, carried in both hands
        hull = [(x0, y0 + h * .55), (x1, y0 + h * .55), (x1 - w * .14, y1), (x0 + w * .12, y1)]
        cv.poly(hull, (60, 105, 160), INK, lw)
        cv.line((x0 + w * .06, y0 + h * .66), (x1 - w * .06, y0 + h * .66), (45, 80, 125), lw * .7)
        cv.line((c[0], y0 + h * .55), (c[0], y0), INK, lw * 1.1)
        cv.poly([(c[0] + w * .03, y0 + h * .05), (c[0] + w * .03, y0 + h * .5), (x1 - w * .12, y0 + h * .5)], (245, 245, 240), INK, lw * .8)
        cv.poly([(c[0], y0), (c[0], y0 + h * .14), (c[0] - w * .14, y0 + h * .07)], (50, 50, 210), INK, lw * .6)
    elif prop == 'tray':
        cv.poly([(x0, y0), (x1, y0), (x1 - w * .04, y1), (x0 + w * .04, y1)], (190, 195, 200), INK, lw)
    elif prop == 'plank':
        cv.poly(rect(x0, y0, x1, y1), (70, 125, 175), INK, lw)
        cv.line((x0 + w * .08, c[1]), (x0 + w * .45, c[1] - h * .1), (50, 95, 140), lw * .7)
        cv.line((x0 + w * .55, c[1] + h * .1), (x1 - w * .1, c[1]), (50, 95, 140), lw * .7)
    elif prop == 'ladder':
        # two rails and rungs, carried level like a plank
        for yy in (y0, y1):
            cv.line((x0, yy), (x1, yy), (60, 150, 200), lw * 2)
        for k in range(1, 8):
            xx = x0 + w * k / 8
            cv.line((xx, y0), (xx, y1), (50, 120, 170), lw * 1.3)
        cv.polyline(rect(x0, y0, x1, y1), INK, lw * .8, closed=True)
    elif prop == 'pot':
        # a big steel cooking pot with two side handles and a lid knob
        cv.poly([(x0 + w * .06, y0 + h * .15), (x1 - w * .06, y0 + h * .15), (x1 - w * .1, y1), (x0 + w * .1, y1)], (175, 180, 185), INK, lw)
        cv.ellipse((c[0], y0 + h * .15), (w * .45, h * .14), 0, (205, 210, 215), lw)
        cv.ellipse((c[0], y0 + h * .15), (w * .45, h * .14), 0, INK, lw)
        for side in (-1, 1):
            cv.line((c[0] + side * w * .44, y0 + h * .35), (c[0] + side * w * .58, y0 + h * .32), INK, lw * 1.6)
        cv.line((x0 + w * .2, y0 + h * .55), (x0 + w * .45, y0 + h * .55), (225, 228, 230), lw * .9)
    elif prop == 'ice':
        # a block of ice: pale blue, a lighter top face, a shine line and a cold drip
        cv.poly(rect(x0, y0, x1, y1), (240, 215, 175), INK, lw)
        cv.poly([(x0, y0), (x1, y0), (x1 - w * .12, y0 - h * .18), (x0 + w * .12, y0 - h * .18)], (252, 238, 215), INK, lw)
        cv.line((x0 + w * .15, y0 + h * .2), (x0 + w * .35, y0 + h * .6), (255, 255, 255), lw * 1.2)
        drip = ((t or 0) * .7) % 1
        cv.circle((x1 - w * .2, y1 + h * .1 + drip * h * .6), max(1.5, w * .03), (235, 195, 140))
    elif prop == 'chair':
        back = x0 if facing > 0 else x1
        front = x1 if facing > 0 else x0
        seat = y0 + h * .55
        cv.line((back, y0), (back, y1), (60, 90, 120), lw * 2.2)
        cv.line((back, seat), (front, seat), (60, 90, 120), lw * 2.6)
        cv.line((front, seat), (front, y1), (60, 90, 120), lw * 2.2)
        cv.line((back, y0 + h * .12), (back + (front - back) * .1, y0 + h * .12), (60, 90, 120), lw * 2)
    elif prop == 'basket':
        cv.poly([(x0, y0), (x1, y0), (x1 - w * .1, y1), (x0 + w * .1, y1)], (60, 130, 180), INK, lw)
        for k in range(1, 5):
            xx = x0 + w * k / 5
            cv.line((xx, y0), (xx - (xx - c[0]) * .2, y1), (40, 95, 140), lw * .7)
        cv.ellipse((c[0], y0), (w * .35, h * .8), 0, INK, lw, 180, 360)


FURNITURE = dict(lift_chair=(.62, .9), table=(.72, .36), sofa=(.82, .38), shelf=(.5, .78), machine=(.42, .88), cart=(.48, .42), box=(.32, .26), chair=(.24, .46), bag=(.34, .2))


def draw_furniture(cv, kind, x, ground, size, facing):
    """A piece of furniture drawn in the characters' own ink style, standing on the floor with its middle at x, for a
    push or a pull when the painting has no measured one to move."""
    w, h = FURNITURE.get(kind, (.4, .4))
    w, h = w * size, h * size
    lw = max(2., size * .011)
    x0, x1, y1 = x - w / 2, x + w / 2, ground
    y0 = y1 - h
    rect = lambda a, b, c, d: [(a, b), (c, b), (c, d), (a, d)]
    if kind == 'lift_chair':
        # a chairlift seat hanging from the cable above the frame: rod up out of the picture, back rest, seat at the middle
        # (where the hip lands), safety bar, footrest at the bottom; no floor shadow, it hangs
        steel, red = (90, 90, 96), (46, 58, 178)
        back = x0 if facing > 0 else x1 - w * .14
        rod = x0 + w * .07 if facing > 0 else x1 - w * .07
        cv.line((rod, -size * 2), (rod, y0), steel, lw * 2.4)
        cv.poly(rect(back, y0, back + w * .14, y0 + h * .5), red, INK, lw)
        cv.poly(rect(x0, y0 + h * .47, x1, y0 + h * .57), red, INK, lw)
        tip = x1 - w * .04 if facing > 0 else x0 + w * .04
        cv.line((rod, y0 + h * .12), (tip, y0 + h * .12), steel, lw * 1.6)
        cv.line((tip, y0 + h * .12), (tip, y1 - h * .04), steel, lw * 1.6)
        cv.line((x0 + w * .45, y1 - h * .04), (x1 + w * .08, y1 - h * .04), steel, lw * 2)
        return (x0, y0, x1, y1)
    soft_shadow(cv, (x, ground + size * .004), w * .55, size * .02)
    if kind == 'table':
        cv.poly(rect(x0, y0, x1, y0 + h * .14), (70, 120, 165), INK, lw)
        for lx in (x0 + w * .06, x1 - w * .1):
            cv.poly(rect(lx, y0 + h * .14, lx + w * .04, y1), (55, 95, 135), INK, lw)
    elif kind == 'sofa':
        cv.poly(rect(x0, y0 + h * .3, x1, y1 - h * .12), (110, 90, 150), INK, lw)
        cv.poly(rect(x0 + w * .05, y0, x1 - w * .05, y0 + h * .4), (125, 105, 165), INK, lw)
        cv.poly(rect(x0 - w * .02, y0 + h * .25, x0 + w * .1, y1 - h * .1), (100, 80, 140), INK, lw)
        cv.poly(rect(x1 - w * .1, y0 + h * .25, x1 + w * .02, y1 - h * .1), (100, 80, 140), INK, lw)
        for lx in (x0 + w * .05, x1 - w * .08):
            cv.line((lx, y1 - h * .12), (lx, y1), INK, lw * 1.6)
    elif kind == 'shelf':
        cv.poly(rect(x0, y0, x1, y1), (80, 115, 150), INK, lw)
        for k in range(1, 4):
            yy = y0 + h * k / 4
            cv.line((x0, yy), (x1, yy), INK, lw)
            for b in range(4):
                bx = x0 + w * (.1 + b * .2)
                cv.poly(rect(bx, yy - h * .14, bx + w * .13, yy), ((60, 60, 190), (190, 140, 60), (70, 170, 90), (60, 170, 220))[(b + k) % 4], INK, lw * .6)
    elif kind == 'machine':
        cv.poly(rect(x0, y0, x1, y1), (175, 120, 60), INK, lw)
        cv.poly(rect(x0 + w * .1, y0 + h * .08, x1 - w * .32, y0 + h * .7), (225, 225, 210), INK, lw * .8)
        for k in range(4):
            yy = y0 + h * (.18 + k * .14)
            cv.line((x0 + w * .12, yy), (x1 - w * .34, yy), (150, 150, 150), lw * .6)
        cv.poly(rect(x1 - w * .26, y0 + h * .2, x1 - w * .08, y0 + h * .4), (60, 60, 60), INK, lw * .6)
        cv.poly(rect(x0 + w * .1, y0 + h * .78, x1 - w * .1, y0 + h * .9), (40, 40, 40), INK, lw * .6)
    elif kind == 'cart':
        top = y0
        cv.poly([(x0, top), (x1, top), (x1 - w * .08, top + h * .62), (x0 + w * .08, top + h * .62)], (225, 225, 225), INK, lw)
        for k in range(1, 5):
            xx = x0 + w * k / 5
            cv.line((xx, top), (xx - (xx - x) * .1, top + h * .62), (150, 150, 150), lw * .7)
        hx = x0 if facing > 0 else x1
        cv.line((hx, top), (hx - facing * w * .12, top - h * .2), INK, lw * 1.4)
        for xx in (x0 + w * .15, x1 - w * .15):
            cv.line((xx, top + h * .62), (xx, y1 - h * .1), INK, lw)
            cv.circle((xx, y1 - h * .07), h * .07, INK)
    elif kind == 'box':
        cv.poly(rect(x0, y0, x1, y1), (95, 150, 196), INK, lw)
        cv.line((x0, y0 + h * .3), (x1, y0 + h * .3), (60, 100, 140), lw)
        cv.line((x, y0), (x, y0 + h * .3), (200, 215, 225), lw * 1.6)
    elif kind == 'bag':
        # a bag, sack or bundle pushed or dragged along the floor (27 Nov: the pizza bags were never there to move)
        cv.poly([(x0 + w * .04, y1), (x0, y0 + h * .2), (x0 + w * .08, y0), (x1 - w * .08, y0), (x1, y0 + h * .2), (x1 - w * .04, y1)], (60, 60, 185), INK, lw)
        cv.line((x0 + w * .3, y0), (x0 + w * .36, y0 - h * .3), INK, lw * 1.3)
        cv.line((x1 - w * .3, y0), (x1 - w * .36, y0 - h * .3), INK, lw * 1.3)
        cv.line((x0 + w * .36, y0 - h * .3), (x1 - w * .36, y0 - h * .3), INK, lw * 1.3)
        cv.line((x0 + w * .1, y0 + h * .45), (x1 - w * .1, y0 + h * .45), (40, 40, 140), lw * .8)
    elif kind == 'chair':
        back = x0 if facing > 0 else x1
        front = x1 if facing > 0 else x0
        seat = y0 + h * .55
        cv.line((back, y0), (back, y1), (60, 90, 120), lw * 2.2)
        cv.line((back, seat), (front, seat), (60, 90, 120), lw * 2.6)
        cv.line((front, seat), (front, y1), (60, 90, 120), lw * 2.2)
    return (x0, y0, x1, y1)


def held_centre(prop, j, size):
    """Where a big object sits when it is held: on the forearms against the belly, or hanging from the hand."""
    h, b = j['fhand'], j['bhand']
    w, ht = BIG[prop][0] * size, BIG[prop][1] * size
    if prop in HANG and not j.get('lift_two'):
        return (h[0], h[1] + ht * .62)
    if j.get('lift_two'):
        return ((h[0] + b[0]) / 2, min(h[1], b[1]) - ht * .55)
    if prop in LONG:
        return ((h[0] + b[0]) / 2, (h[1] + b[1]) / 2)
    # hugged: the far edge at the front hand, the near one against the belly
    side = 1 if h[0] >= j['hip'][0] else -1
    return (h[0] - side * w * .42, (h[1] + b[1]) / 2 - ht * .3)


def floor_centre(prop, x, ground, size):
    """Where an object stands on the floor (its bottom on the ground line)."""
    return (x, ground - BIG.get(prop, (.1, .08))[1] * size / 2 - size * .004)


def draw_floor_prop(cv, prop, x, ground, size, facing, t=0., variant=None):
    """An object on the floor before it is picked up or after it is put down."""
    if prop in BIG:
        soft_shadow(cv, (x, ground + size * .004), BIG[prop][0] * size * .55, size * .018)
        draw_big(cv, prop, floor_centre(prop, x, ground, size), size, facing, None, variant)
        return
    # a small one stands on the floor as the same drawing the hand would hold
    j = dict(fhand=(x, ground - size * .01), bhand=(x, ground - size * .01), felbow=(x - facing * size * .1, ground - size * .01))
    draw_prop(cv, prop, j, size, facing, t, variant)


def draw_prop(cv, prop, j, size, facing, t, variant=None):
    """A small held object, drawn at the front hand (two-handed things between both hands)."""
    if prop in BIG:
        draw_big(cv, prop, held_centre(prop, j, size), size, facing, t, variant)
        return
    if prop in MORE_SMALL:
        draw_more_prop(cv, prop, j, size, facing, t)
        return
    h = j['fhand']
    b = j['bhand']
    # the small things in one hand are drawn a size larger than life so they read at video size (24 Nov: the radio and
    # the bottle were a few pixels)
    s = size * (1.6 if prop in ('radio', 'bottle', 'can', 'cup', 'phone', 'key', 'food', 'money', 'clock', 'tape', 'mirror', 'flashlight', 'card') else 1.)
    lw = max(1.5, size * .009)
    if prop == 'laptop':
        c = ((h[0] + b[0]) / 2, (h[1] + b[1]) / 2)
        cv.poly([(c[0] - s * .07, c[1]), (c[0] + s * .07, c[1]), (c[0] + s * .06, c[1] - s * .09), (c[0] - s * .06, c[1] - s * .09)], (80, 80, 80), INK, lw)
        cv.poly([(c[0] - s * .05, c[1] - s * .015), (c[0] + s * .05, c[1] - s * .015), (c[0] + s * .045, c[1] - s * .08), (c[0] - s * .045, c[1] - s * .08)], (200, 170, 110))
        return
    if prop in ('paper', 'map', 'book', 'sign'):
        c = (h[0] * .6 + b[0] * .4, h[1] * .6 + b[1] * .4 - s * .03)
        w, ht = (s * .09, s * .11) if prop != 'sign' else (s * .16, s * .1)
        colour = {'paper': (245, 245, 240), 'map': (170, 215, 225), 'book': (60, 60, 170), 'sign': (235, 240, 245)}[prop]
        cv.poly([(c[0] - w / 2, c[1] - ht / 2), (c[0] + w / 2, c[1] - ht / 2), (c[0] + w / 2, c[1] + ht / 2), (c[0] - w / 2, c[1] + ht / 2)], colour, INK, lw)
        if prop in ('paper', 'sign'):
            for k in range(3):
                y = c[1] - ht * .25 + k * ht * .22
                cv.line((c[0] - w * .35, y), (c[0] + w * .3, y), (150, 150, 150), lw * .8)
        return
    dx, dy = h[0] - j['felbow'][0], h[1] - j['felbow'][1]
    n = math.hypot(dx, dy) or 1.
    ux, uy = dx / n, dy / n
    if variant == 'lit' and prop in ('flashlight', 'torch', 'phone'):
        # switched on: a long bright cone where it points and a hot spot at the lens (25 Nov: "you turn on your flashlight" lit nothing)
        tip = (h[0] + ux * s * (.07 if prop != 'phone' else .02), h[1] + uy * s * (.07 if prop != 'phone' else .02) - (s * .04 if prop == 'phone' else 0))
        flick = 1 + .03 * math.sin((t or 0) * 9)
        for reach, half, alpha in ((2.4, .45, .2), (1.8, .26, .28), (1.1, .11, .38)):
            r_, w_ = reach * s * flick, half * s
            overlay_poly(cv, [tip, (tip[0] + ux * r_ - uy * w_, tip[1] + uy * r_ + ux * w_), (tip[0] + ux * r_ + uy * w_, tip[1] + uy * r_ - ux * w_)], (190, 245, 255), alpha)
        cv.ellipse(tip, (s * .022, s * .022), 0, (215, 252, 255))
    if prop == 'phone':
        cv.poly([(h[0] - s * .018, h[1] - s * .04), (h[0] + s * .018, h[1] - s * .04), (h[0] + s * .018, h[1] + s * .02), (h[0] - s * .018, h[1] + s * .02)], (40, 40, 40), INK, lw)
        cv.poly([(h[0] - s * .012, h[1] - s * .033), (h[0] + s * .012, h[1] - s * .033), (h[0] + s * .012, h[1] + s * .01), (h[0] - s * .012, h[1] + s * .01)], (230, 200, 140))
    elif prop in ('flashlight', 'torch'):
        tip = (h[0] + ux * s * .07, h[1] + uy * s * .07)
        if prop == 'flashlight':
            cv.line(h, tip, (60, 60, 60), lw * 3)
            beam = [tip, (tip[0] + (ux * .6 - uy * .18) * s, tip[1] + (uy * .6 + ux * .18) * s), (tip[0] + (ux * .6 + uy * .18) * s, tip[1] + (uy * .6 - ux * .18) * s)]
            overlay_poly(cv, beam, (170, 235, 250), .28)
        else:
            cv.line(h, (h[0], h[1] - s * .09), (40, 70, 110), lw * 2.4)
            flick = 1 + .15 * math.sin(t * 17)
            cv.ellipse((h[0], h[1] - s * .12), (s * .025 * flick, s * .045 * flick), 0, (40, 140, 250))
            cv.ellipse((h[0], h[1] - s * .115), (s * .012, s * .025), 0, (120, 230, 255))
    elif prop in ('bat', 'crowbar', 'umbrella', 'wrench'):
        tip = (h[0] + ux * s * .3, h[1] + uy * s * .3)
        colour = {'bat': (60, 120, 170), 'crowbar': (70, 70, 200), 'umbrella': (40, 40, 40), 'wrench': (150, 150, 150)}[prop]
        cv.line((h[0] - ux * s * .03, h[1] - uy * s * .03), tip, colour, lw * (3 if prop == 'bat' else 2))
        if prop == 'wrench':
            cv.circle(tip, s * .022, colour, lw * 1.5)
    elif prop in ('cup', 'can', 'bottle'):
        w, ht = (s * .03, s * .045) if prop != 'bottle' else (s * .025, s * .08)
        colour = {'cup': (245, 245, 245), 'can': (60, 60, 190), 'bottle': (190, 160, 90)}[prop]
        cv.poly([(h[0] - w / 2, h[1] - ht), (h[0] + w / 2, h[1] - ht), (h[0] + w / 2, h[1] + s * .005), (h[0] - w / 2, h[1] + s * .005)], colour, INK, lw)
    elif prop == 'key':
        cv.circle((h[0], h[1] - s * .015), s * .012, (60, 190, 230), lw * 1.4)
        cv.line((h[0], h[1] - s * .003), (h[0] + ux * s * .04, h[1] + uy * s * .04), (60, 190, 230), lw * 1.4)
    elif prop == 'money':
        cv.poly([(h[0] - s * .04, h[1] - s * .02), (h[0] + s * .04, h[1] - s * .02), (h[0] + s * .04, h[1] + s * .015), (h[0] - s * .04, h[1] + s * .015)], (110, 190, 120), INK, lw)
    elif prop == 'food':
        cv.circle((h[0], h[1] - s * .015), s * .028, (70, 80, 210))
        cv.circle((h[0], h[1] - s * .015), s * .028, INK, lw)
    elif prop == 'bag':
        cv.poly([(h[0] - s * .05, h[1] + s * .02), (h[0] + s * .05, h[1] + s * .02), (h[0] + s * .06, h[1] + s * .13), (h[0] - s * .06, h[1] + s * .13)], (80, 130, 160), INK, lw)
    elif prop == 'radio':
        cv.poly([(h[0] - s * .02, h[1] - s * .05), (h[0] + s * .02, h[1] - s * .05), (h[0] + s * .02, h[1] + s * .02), (h[0] - s * .02, h[1] + s * .02)], (50, 50, 50), INK, lw)
        cv.line((h[0] + s * .012, h[1] - s * .05), (h[0] + s * .012, h[1] - s * .09), INK, lw)
    elif prop == 'clock':
        cv.circle(h, s * .035, (240, 240, 240))
        cv.circle(h, s * .035, INK, lw)
        cv.line(h, (h[0], h[1] - s * .025), INK, lw)
        cv.line(h, (h[0] + s * .018, h[1]), INK, lw)
    elif prop == 'rope':
        pts = [(h[0] + k * s * .02, h[1] + math.sin(k * 1.2 + t * 3) * s * .015 + k * s * .02) for k in range(8)]
        cv.polyline(pts, (60, 140, 190), lw * 1.6)
    elif prop == 'hammer':
        tip = (h[0] + ux * s * .22, h[1] + uy * s * .22)
        cv.line((h[0] - ux * s * .03, h[1] - uy * s * .03), tip, (60, 110, 160), lw * 2.2)
        px, py = -uy, ux
        cv.poly([(tip[0] - px * s * .05 - ux * s * .02, tip[1] - py * s * .05 - uy * s * .02), (tip[0] + px * s * .05 - ux * s * .02, tip[1] + py * s * .05 - uy * s * .02),
                 (tip[0] + px * s * .05 + ux * s * .03, tip[1] + py * s * .05 + uy * s * .03), (tip[0] - px * s * .05 + ux * s * .03, tip[1] - py * s * .05 + uy * s * .03)],
                (110, 110, 110), INK, lw)
    elif prop == 'extinguisher':
        cv.poly([(h[0] - s * .03, h[1] - s * .02), (h[0] + s * .03, h[1] - s * .02), (h[0] + s * .03, h[1] + s * .13), (h[0] - s * .03, h[1] + s * .13)], (50, 50, 210), INK, lw)
        cv.line((h[0], h[1] - s * .02), (h[0] + ux * s * .08, h[1] - s * .05), INK, lw * 1.6)
    elif prop == 'hose':
        pts = [(h[0] - ux * s * (.02 + k * .05) + math.sin(k * .9) * s * .02, h[1] + k * s * .05) for k in range(10)]
        cv.polyline(pts, (40, 170, 220), lw * 3)
        cv.line(h, (h[0] + ux * s * .06, h[1] + uy * s * .06), (150, 150, 150), lw * 3)
    elif prop == 'lantern':
        c = (h[0], h[1] + s * .06)
        overlay_poly(cv, [(c[0] - s * .12, c[1] - s * .12), (c[0] + s * .12, c[1] - s * .12), (c[0] + s * .12, c[1] + s * .12), (c[0] - s * .12, c[1] + s * .12)], (170, 235, 250), .18)
        cv.poly([(c[0] - s * .025, c[1] - s * .04), (c[0] + s * .025, c[1] - s * .04), (c[0] + s * .025, c[1] + s * .04), (c[0] - s * .025, c[1] + s * .04)], (200, 245, 255), INK, lw)
        cv.line((c[0] - s * .03, c[1] - s * .04), (c[0] + s * .03, c[1] - s * .04), (150, 150, 60), lw * 2.5)
        cv.line((c[0] - s * .03, c[1] + s * .04), (c[0] + s * .03, c[1] + s * .04), (150, 150, 60), lw * 2.5)
        cv.line(h, (c[0], c[1] - s * .04), INK, lw)
    elif prop == 'mirror':
        cv.circle(h, s * .03, (235, 215, 190))
        cv.circle(h, s * .03, INK, lw)
        cv.line((h[0] - s * .012, h[1] - s * .012), (h[0] + s * .004, h[1] - s * .02), (255, 255, 255), lw)
    elif prop == 'tape':
        cv.circle(h, s * .022, (170, 170, 170), lw * 2.2)
    elif prop == 'broom':
        # a broom or mop: a long handle along the arm, bristles (or a mop head) at the far end
        tip = (h[0] + ux * s * .34, h[1] + uy * s * .34)
        back_end = (h[0] - ux * s * .12, h[1] - uy * s * .12)
        cv.line(back_end, tip, (70, 130, 190), lw * 2)
        px, py = -uy, ux
        cv.poly([(tip[0] - px * s * .045, tip[1] - py * s * .045), (tip[0] + px * s * .045, tip[1] + py * s * .045),
                 (tip[0] + px * s * .06 + ux * s * .07, tip[1] + py * s * .06 + uy * s * .07), (tip[0] - px * s * .06 + ux * s * .07, tip[1] - py * s * .06 + uy * s * .07)],
                (90, 190, 225), INK, lw)
    elif prop == 'cutters':
        # bolt cutters / shears: two long red handles meeting at short steel jaws
        jaw = (h[0] + ux * s * .2, h[1] + uy * s * .2)
        px, py = -uy, ux
        for side in (-1, 1):
            cv.line((h[0] + px * side * s * .025, h[1] + py * side * s * .025), jaw, (50, 50, 200), lw * 2.2)
        cv.poly([jaw, (jaw[0] + ux * s * .06 + px * s * .02, jaw[1] + uy * s * .06 + py * s * .02), (jaw[0] + ux * s * .06 - px * s * .02, jaw[1] + uy * s * .06 - py * s * .02)],
                (170, 170, 170), INK, lw)
    elif prop == 'card':
        # a key card or badge: a small white card with a coloured stripe
        cv.poly([(h[0] - s * .028, h[1] - s * .04), (h[0] + s * .028, h[1] - s * .04), (h[0] + s * .028, h[1] - s * .002), (h[0] - s * .028, h[1] - s * .002)], (245, 245, 245), INK, lw)
        cv.line((h[0] - s * .028, h[1] - s * .03), (h[0] + s * .028, h[1] - s * .03), (200, 120, 40), lw * 1.6)
    elif prop == 'cart':
        # a shopping cart pushed in front: handle at the hand, basket ahead, wheels on the floor
        # the floor is under the planted (lower) foot; the swinging front foot is off the ground half the time, and the
        # wheels rose and fell with it (28 Nov trolley audit)
        floor = max(j.get('ffoot', (h[0], h[1] + s * .45))[1], j.get('bfoot', (h[0], h[1] + s * .45))[1])
        ahead = facing
        x0 = h[0]
        x1 = x0 + ahead * s * .42
        top = h[1] + s * .02
        cv.line((x0, h[1]), (x0 + ahead * s * .04, top), INK, lw * 1.6)
        basket = [(x0 + ahead * s * .04, top), (x1, top), (x1 - ahead * s * .04, top + s * .2), (x0 + ahead * s * .08, top + s * .2)]
        cv.poly(basket, (225, 225, 225), INK, lw)
        for k in range(1, 4):
            xx = x0 + ahead * s * (.04 + k * .095)
            cv.line((xx, top), (xx - ahead * s * .01, top + s * .2), (150, 150, 150), lw * .7)
        cv.line((x0 + ahead * s * .08, top + s * .2), (x0 + ahead * s * .08, floor - s * .03), INK, lw)
        cv.line((x1 - ahead * s * .04, top + s * .2), (x1 - ahead * s * .06, floor - s * .03), INK, lw)
        for xx in (x0 + ahead * s * .08, x1 - ahead * s * .06):
            cv.circle((xx, floor - s * .02), s * .02, INK)


# ------------------------------------------------------------------ 25 Nov: the big stock of drawn props

MORE_SMALL = ('wedge', 'knife', 'spatula', 'spoon', 'frying_pan', 'pen', 'camera', 'binoculars', 'magnifier', 'compass', 'remote',
              'controller', 'microphone', 'megaphone', 'whistle', 'bell', 'drumsticks', 'fishing_rod', 'net', 'shovel', 'rake',
              'axe', 'saw', 'paintbrush', 'roller', 'screwdriver', 'sword', 'shield', 'wand', 'balloon', 'flower', 'ice_cream',
              'trophy', 'clipboard', 'syringe', 'teddy', 'ball', 'racket', 'candle', 'envelope', 'newspaper', 'spray_can',
              'plunger', 'toilet_paper', 'flag', 'match', 'pickaxe', 'paddle', 'wallet', 'tablet', 'banana')
# drawn a size larger than life so they read at video size, like the small ones before them
TINY = ('pen', 'camera', 'binoculars', 'magnifier', 'compass', 'remote', 'whistle', 'bell', 'microphone', 'trophy', 'syringe', 'ball',
        'candle', 'envelope', 'spray_can', 'toilet_paper', 'match', 'wallet', 'knife', 'spoon', 'screwdriver', 'ice_cream', 'banana', 'controller')
MORE_BIG = dict(cake=(.2, .13), suitcase=(.2, .16), toolbox=(.2, .11), first_aid=(.17, .12), watering_can=(.17, .13), gift=(.17, .15),
                tire=(.2, .2), barrel=(.18, .22), fishbowl=(.17, .16), plant=(.15, .24), tv=(.24, .17), log=(.5, .09),
                surfboard=(.62, .08), drum=(.19, .15), guitar=(.34, .13), cooler=(.24, .15), sandbag=(.22, .11))


def _pt(o, ux, uy, along, across=0.):
    """A point `along` the forearm's direction from o and `across` it (pixels)."""
    return (o[0] + ux * along - uy * across, o[1] + uy * along + ux * across)


def draw_more_prop(cv, prop, j, size, facing, t):
    """The 25 Nov small props, at the front hand (two-handed ones between both hands). Long tools lie along the forearm
    the way a broom does; things that stand up (a candle, a flag, a balloon) stay upright."""
    h, b = j['fhand'], j['bhand']
    s = size * (1.6 if prop in TINY else 1.)
    lw = max(1.5, size * .009)
    dx, dy = h[0] - j['felbow'][0], h[1] - j['felbow'][1]
    n = math.hypot(dx, dy) or 1.
    ux, uy = dx / n, dy / n
    P = lambda along, across=0., o=h: _pt(o, ux, uy, along * s, across * s)
    t = t or 0.
    wood, steel, red = (60, 110, 160), (175, 175, 180), (50, 50, 200)
    if prop == 'wedge':
        cv.poly([P(-.02, -.033), P(.15, .025), P(-.02, .025)], wood, INK, lw)
    elif prop == 'knife':
        cv.line(P(-.02), P(.035), (40, 40, 40), lw * 2.2)
        cv.poly([P(.035, -.01), P(.11, -.004), P(.035, .012)], (220, 220, 225), INK, lw * .7)
    elif prop == 'spatula':
        cv.line(P(-.02), P(.16), wood, lw * 1.8)
        cv.poly([P(.15, -.03), P(.22, -.035), P(.22, .035), P(.15, .03)], (60, 60, 60), INK, lw)
    elif prop == 'spoon':
        cv.line(P(-.01), P(.07), steel, lw * 1.6)
        cv.ellipse(P(.085), (s * .018, s * .011), math.degrees(math.atan2(uy, ux)), steel)
        cv.ellipse(P(.085), (s * .018, s * .011), math.degrees(math.atan2(uy, ux)), INK, lw * .6)
    elif prop == 'frying_pan':
        cv.line(P(-.02), P(.14), (40, 40, 40), lw * 2.4)
        c = P(.23)
        cv.ellipse(c, (s * .1, s * .05), math.degrees(math.atan2(uy, ux)), (55, 55, 60))
        cv.ellipse(c, (s * .1, s * .05), math.degrees(math.atan2(uy, ux)), INK, lw)
        cv.ellipse(c, (s * .07, s * .03), math.degrees(math.atan2(uy, ux)), (90, 90, 95))
    elif prop == 'pen':
        cv.line(P(-.02), P(.045), (200, 120, 40), lw * 1.6)
        cv.line(P(.045), P(.06), INK, lw)
    elif prop == 'camera':
        cv.poly([(h[0] - s * .035, h[1] - s * .035), (h[0] + s * .035, h[1] - s * .035), (h[0] + s * .035, h[1] + s * .01), (h[0] - s * .035, h[1] + s * .01)], (50, 50, 55), INK, lw)
        cv.circle((h[0] + facing * s * .004, h[1] - s * .012), s * .016, (200, 160, 120))
        cv.circle((h[0] + facing * s * .004, h[1] - s * .012), s * .016, INK, lw * .8)
        cv.poly([(h[0] - s * .025, h[1] - s * .045), (h[0] - s * .008, h[1] - s * .045), (h[0] - s * .008, h[1] - s * .035), (h[0] - s * .025, h[1] - s * .035)], (40, 40, 40))
        if (t * .6) % 1 < .06:
            overlay_poly(cv, [(h[0] - s * .1, h[1] - s * .1), (h[0] + s * .1, h[1] - s * .1), (h[0] + s * .1, h[1] + s * .06), (h[0] - s * .1, h[1] + s * .06)], (255, 255, 255), .5)
    elif prop == 'binoculars':
        for side in (-1, 1):
            c = (h[0] + side * s * .016, h[1] - s * .015)
            cv.poly([(c[0] - s * .012, c[1] - s * .03), (c[0] + s * .012, c[1] - s * .03), (c[0] + s * .012, c[1] + s * .02), (c[0] - s * .012, c[1] + s * .02)], (45, 45, 45), INK, lw)
            cv.circle((c[0], c[1] - s * .03), s * .01, (200, 170, 120))
    elif prop == 'magnifier':
        cv.line(P(-.01), P(.06), (40, 40, 40), lw * 2)
        c = P(.095)
        overlay_poly(cv, [(c[0] + math.cos(k * .5) * s * .035, c[1] + math.sin(k * .5) * s * .035) for k in range(13)], (250, 235, 200), .5)
        cv.circle(c, s * .035, INK, lw * 1.6)
        cv.line((c[0] - s * .015, c[1] - s * .012), (c[0] - s * .002, c[1] - s * .024), (255, 255, 255), lw)
    elif prop == 'compass':
        cv.circle(h, s * .028, (200, 210, 215))
        cv.circle(h, s * .028, INK, lw)
        a_ = math.sin(t * 1.3) * .5
        cv.poly([(h[0] + math.sin(a_) * s * .022, h[1] - math.cos(a_) * s * .022), (h[0] + math.cos(a_) * s * .006, h[1] + math.sin(a_) * s * .006),
                 (h[0] - math.cos(a_) * s * .006, h[1] - math.sin(a_) * s * .006)], red)
    elif prop == 'remote':
        cv.poly([P(-.01, -.012), P(.07, -.012), P(.07, .012), P(-.01, .012)], (40, 40, 40), INK, lw)
        cv.circle(P(.055), s * .006, red)
        cv.circle(P(.03), s * .005, (200, 200, 200))
    elif prop == 'controller':
        c = ((h[0] + b[0]) / 2, (h[1] + b[1]) / 2 - s * .01)
        cv.ellipse(c, (s * .045, s * .022), 0, (70, 70, 75))
        cv.ellipse(c, (s * .045, s * .022), 0, INK, lw)
        for side in (-1, 1):
            cv.circle((c[0] + side * s * .028, c[1] + s * .014), s * .014, (70, 70, 75))
        cv.circle((c[0] + s * .02, c[1] - s * .004), s * .005, (60, 190, 90))
        cv.circle((c[0] - s * .02, c[1] - s * .004), s * .005, red)
    elif prop == 'microphone':
        top = (h[0] + facing * s * .01, h[1] - s * .05)
        cv.line(h, top, (40, 40, 40), lw * 2)
        cv.circle(top, s * .016, (150, 150, 155))
        cv.circle(top, s * .016, INK, lw * .8)
    elif prop == 'megaphone':
        a, z = (h[0] + facing * s * .01, h[1] - s * .02), (h[0] + facing * s * .14, h[1] - s * .04)
        cv.poly([(a[0], a[1] - s * .018), (z[0], z[1] - s * .05), (z[0], z[1] + s * .05), (a[0], a[1] + s * .018)], (60, 160, 240), INK, lw)
        cv.ellipse(z, (s * .015, s * .05), 0, (230, 230, 230))
        cv.ellipse(z, (s * .015, s * .05), 0, INK, lw)
    elif prop == 'whistle':
        cv.poly([(h[0] - s * .015, h[1] - s * .012), (h[0] + facing * s * .025, h[1] - s * .012), (h[0] + facing * s * .025, h[1] + s * .002), (h[0] - s * .015, h[1] + s * .002)],
                (60, 200, 240), INK, lw * .8)
        cv.circle((h[0] - facing * s * .008, h[1] + s * .003), s * .012, (60, 200, 240))
    elif prop == 'bell':
        sw = math.sin(t * 9) * .3
        top = h
        cv.line(top, (h[0], h[1] + s * .02), wood, lw * 2)
        c = (h[0] + math.sin(sw) * s * .03, h[1] + s * .045)
        cv.poly([(c[0] - s * .012, c[1] - s * .02), (c[0] + s * .012, c[1] - s * .02), (c[0] + s * .028, c[1] + s * .02), (c[0] - s * .028, c[1] + s * .02)], (60, 190, 230), INK, lw)
        cv.circle((c[0], c[1] + s * .026), s * .007, INK)
    elif prop == 'drumsticks':
        for o, e_ in ((h, j['felbow']), (b, j.get('belbow', j['felbow']))):
            ddx, ddy = o[0] - e_[0], o[1] - e_[1]
            nn = math.hypot(ddx, ddy) or 1.
            cv.line(o, (o[0] + ddx / nn * s * .17, o[1] + ddy / nn * s * .17), (120, 180, 215), lw * 1.5)
    elif prop == 'fishing_rod':
        tip = (h[0] + facing * s * .38, h[1] - s * .42)
        cv.line((h[0] - facing * s * .05, h[1] + s * .05), tip, (40, 70, 110), lw * 1.4)
        cv.circle((h[0] - facing * s * .015, h[1] + s * .015), s * .016, (150, 150, 150))
        bob = (tip[0] + facing * s * .05, tip[1] + s * .45 + math.sin(t * 2) * s * .01)
        cv.line(tip, bob, (200, 200, 200), max(1., lw * .5))
        cv.circle(bob, s * .012, red)
    elif prop == 'net':
        cv.line(P(-.05), P(.28), wood, lw * 1.6)
        c = P(.35)
        cv.ellipse(c, (s * .07, s * .05), math.degrees(math.atan2(uy, ux)), (240, 240, 240), max(1., lw * .5))
        cv.ellipse(c, (s * .07, s * .05), math.degrees(math.atan2(uy, ux)), INK, lw)
        for k in (-1, 0, 1):
            cv.line(P(.32, k * .03), P(.4, k * .03), (170, 170, 170), max(1., lw * .5))
    elif prop in ('shovel', 'rake', 'axe', 'pickaxe', 'paddle', 'plunger'):
        tip = P(.3)
        cv.line(P(-.08), tip, wood if prop != 'plunger' else (60, 140, 200), lw * 2)
        if prop == 'shovel':
            cv.poly([P(.29, -.04), P(.29, .04), P(.4, .03), P(.42, 0), P(.4, -.03)], steel, INK, lw)
        elif prop == 'rake':
            cv.line(P(.3, -.07), P(.3, .07), (120, 120, 120), lw * 1.6)
            for k in range(-3, 4):
                cv.line(P(.3, k * .022), P(.34, k * .022), (120, 120, 120), lw)
        elif prop == 'axe':
            cv.poly([P(.24, 0), P(.22, .07), P(.31, .08), P(.3, 0)], steel, INK, lw)
        elif prop == 'pickaxe':
            pts = [P(.3 - .006 * abs(k) ** 2, k * .035) for k in (-3, -2, -1, 0, 1, 2, 3)]
            cv.polyline(pts, (110, 110, 115), lw * 2.2)
            cv.polyline(pts, INK, lw * .6)
        elif prop == 'paddle':
            cv.poly([P(.27, -.012), P(.3, -.04), P(.44, -.035), P(.46, 0), P(.44, .035), P(.3, .04), P(.27, .012)], (70, 150, 210), INK, lw)
        elif prop == 'plunger':
            cv.poly([P(.29, -.03), P(.29, .03), P(.36, .05), P(.36, -.05)], red, INK, lw)
    elif prop == 'saw':
        cv.poly([P(-.02, -.02), P(.03, -.02), P(.03, .02), P(-.02, .02)], (40, 90, 200), INK, lw)
        teeth = [P(.03, .02)]
        for k in range(1, 9):
            teeth.append(P(.03 + k * .025, .02 + (.015 if k % 2 else 0)))
        cv.poly([P(.03, -.02), P(.25, -.01), P(.25, .02), P(.03, .03)], steel, INK, lw)
        cv.polyline(teeth, INK, lw * .7)
    elif prop == 'paintbrush':
        cv.line(P(-.02), P(.1), (60, 150, 220), lw * 1.8)
        cv.line(P(.1), P(.12), steel, lw * 2.4)
        cv.poly([P(.12, -.012), P(.16, -.008), P(.17, 0), P(.16, .008), P(.12, .012)], (60, 60, 210), INK, lw * .6)
    elif prop == 'roller':
        cv.line(P(-.02), P(.18), (60, 150, 220), lw * 1.8)
        cv.line(P(.18, 0), P(.18, .05), steel, lw * 1.2)
        cv.poly([P(.16, .05), P(.21, .05), P(.21, .14), P(.16, .14)], (230, 230, 230), INK, lw)
    elif prop == 'screwdriver':
        cv.poly([P(-.01, -.01), P(.035, -.01), P(.035, .01), P(-.01, .01)], (40, 160, 230), INK, lw * .7)
        cv.line(P(.035), P(.09), steel, lw * 1.2)
    elif prop == 'sword':
        cv.line(P(-.04), P(.02), (40, 70, 110), lw * 2.2)
        cv.line(P(.02, -.04), P(.02, .04), (60, 180, 220), lw * 2)
        cv.poly([P(.025, -.012), P(.36, -.008), P(.4, 0), P(.36, .008), P(.025, .012)], (225, 225, 230), INK, lw)
    elif prop == 'shield':
        c = (h[0] + facing * s * .02, h[1] - s * .02)
        cv.circle(c, s * .085, (60, 60, 190))
        cv.circle(c, s * .085, INK, lw * 1.2)
        cv.circle(c, s * .055, (200, 200, 205))
        cv.circle(c, s * .022, (60, 180, 220))
    elif prop == 'wand':
        tip = P(.13)
        cv.line(P(-.01), tip, (40, 40, 40), lw * 1.5)
        tw = 1 + .3 * math.sin(t * 10)
        cv.poly([(tip[0] + math.cos(k * math.pi / 5 - math.pi / 2) * s * (.03 if k % 2 == 0 else .013) * tw,
                  tip[1] + math.sin(k * math.pi / 5 - math.pi / 2) * s * (.03 if k % 2 == 0 else .013) * tw) for k in range(10)], (80, 220, 255), INK, lw * .6)
    elif prop == 'balloon':
        c = (h[0] + math.sin(t * 1.1) * s * .03, h[1] - s * .32 + math.sin(t * 1.7) * s * .01)
        cv.polyline([h, ((h[0] + c[0]) / 2 + s * .015, (h[1] + c[1]) / 2), (c[0], c[1] + s * .07)], (90, 90, 90), max(1., lw * .5))
        cv.ellipse(c, (s * .055, s * .07), 0, (70, 70, 220))
        cv.ellipse(c, (s * .055, s * .07), 0, INK, lw)
        cv.ellipse((c[0] - s * .018, c[1] - s * .025), (s * .01, s * .018), 20, (200, 200, 255))
    elif prop == 'flower':
        top = (h[0] + facing * s * .02, h[1] - s * .13)
        cv.line(h, top, (60, 150, 60), lw * 1.3)
        cv.ellipse(((h[0] + top[0]) / 2 + facing * s * .015, (h[1] + top[1]) / 2), (s * .018, s * .008), 30 * facing, (60, 150, 60))
        for k in range(5):
            a_ = k * math.tau / 5 + t * .2
            cv.circle((top[0] + math.cos(a_) * s * .018, top[1] + math.sin(a_) * s * .018), s * .015, (150, 100, 240))
        cv.circle(top, s * .011, (60, 200, 245))
    elif prop == 'ice_cream':
        cv.poly([(h[0] - s * .016, h[1] - s * .03), (h[0] + s * .016, h[1] - s * .03), (h[0], h[1] + s * .015)], (110, 170, 220), INK, lw * .8)
        cv.circle((h[0], h[1] - s * .042), s * .02, (200, 180, 250))
        cv.circle((h[0], h[1] - s * .042), s * .02, INK, lw * .7)
        cv.circle((h[0] + s * .005, h[1] - s * .066), s * .006, red)
    elif prop == 'trophy':
        cv.poly([(h[0] - s * .025, h[1] - s * .06), (h[0] + s * .025, h[1] - s * .06), (h[0] + s * .012, h[1] - s * .02), (h[0] - s * .012, h[1] - s * .02)], (40, 190, 235), INK, lw * .8)
        cv.line((h[0], h[1] - s * .02), (h[0], h[1]), (40, 190, 235), lw * 1.6)
        cv.poly([(h[0] - s * .018, h[1]), (h[0] + s * .018, h[1]), (h[0] + s * .018, h[1] + s * .01), (h[0] - s * .018, h[1] + s * .01)], (60, 90, 120), INK, lw * .6)
        for side in (-1, 1):
            cv.ellipse((h[0] + side * s * .027, h[1] - s * .048), (s * .01, s * .013), 0, INK, lw * .8)
    elif prop in ('clipboard', 'envelope', 'newspaper', 'tablet'):
        c = (h[0] * .6 + b[0] * .4, h[1] * .6 + b[1] * .4 - s * .03)
        w, ht = dict(clipboard=(.09, .12), envelope=(.1, .065), newspaper=(.14, .1), tablet=(.11, .08))[prop]
        w, ht = w * s * (1.4 if prop == 'envelope' else 1.), ht * s * (1.4 if prop == 'envelope' else 1.)
        box = [(c[0] - w / 2, c[1] - ht / 2), (c[0] + w / 2, c[1] - ht / 2), (c[0] + w / 2, c[1] + ht / 2), (c[0] - w / 2, c[1] + ht / 2)]
        if prop == 'clipboard':
            cv.poly(box, (80, 130, 170), INK, lw)
            cv.poly([(c[0] - w * .4, c[1] - ht * .38), (c[0] + w * .4, c[1] - ht * .38), (c[0] + w * .4, c[1] + ht * .45), (c[0] - w * .4, c[1] + ht * .45)], (245, 245, 240))
            cv.poly([(c[0] - w * .18, c[1] - ht * .55), (c[0] + w * .18, c[1] - ht * .55), (c[0] + w * .18, c[1] - ht * .38), (c[0] - w * .18, c[1] - ht * .38)], steel, INK, lw * .6)
            for k in range(3):
                y = c[1] - ht * .18 + k * ht * .2
                cv.line((c[0] - w * .3, y), (c[0] + w * .3, y), (150, 150, 150), lw * .7)
        elif prop == 'envelope':
            cv.poly(box, (225, 240, 245), INK, lw)
            cv.polyline([box[0], (c[0], c[1] + ht * .1), box[1]], INK, lw * .8)
            cv.circle((c[0], c[1] + ht * .1), s * .008, red)
        elif prop == 'newspaper':
            cv.poly(box, (225, 228, 230), INK, lw)
            cv.line((c[0], box[0][1]), (c[0], box[2][1]), (160, 160, 160), lw * .7)
            cv.poly([(c[0] - w * .45, c[1] - ht * .4), (c[0] - w * .05, c[1] - ht * .4), (c[0] - w * .05, c[1] - ht * .15), (c[0] - w * .45, c[1] - ht * .15)], (120, 120, 120))
            for k in range(4):
                y = c[1] - ht * .05 + k * ht * .14
                for x0, x1 in ((-.45, -.05), (.05, .45)):
                    cv.line((c[0] + w * x0, y), (c[0] + w * x1, y), (150, 150, 150), lw * .6)
        else:
            cv.poly(box, (40, 40, 40), INK, lw)
            cv.poly([(c[0] - w * .42, c[1] - ht * .38), (c[0] + w * .42, c[1] - ht * .38), (c[0] + w * .42, c[1] + ht * .38), (c[0] - w * .42, c[1] + ht * .38)], (230, 200, 140))
    elif prop == 'syringe':
        cv.poly([P(-.01, -.01), P(.05, -.01), P(.05, .01), P(-.01, .01)], (240, 240, 245), INK, lw * .7)
        cv.line(P(.01), P(.045), (220, 160, 120), lw * 1.2)
        cv.line(P(.05), P(.08), steel, max(1., lw * .5))
        cv.line(P(-.01, -.015), P(-.01, .015), INK, lw)
    elif prop == 'teddy':
        c = (h[0], h[1] + s * .06)
        cv.circle((c[0], c[1] + s * .02), s * .04, (70, 120, 170))
        cv.circle((c[0], c[1] - s * .035), s * .03, (70, 120, 170))
        for side in (-1, 1):
            cv.circle((c[0] + side * s * .022, c[1] - s * .06), s * .012, (70, 120, 170))
        cv.circle((c[0], c[1] - s * .03), s * .012, (150, 190, 220))
        cv.circle((c[0] + s * .01, c[1] - s * .04), s * .004, INK)
        cv.circle((c[0] - s * .01, c[1] - s * .04), s * .004, INK)
    elif prop == 'ball':
        c = (h[0] + facing * s * .01, h[1] - s * .02)
        cv.circle(c, s * .03, (60, 130, 240))
        cv.circle(c, s * .03, INK, lw)
        cv.ellipse(c, (s * .03, s * .012), t * 90, INK, max(1., lw * .6))
    elif prop == 'racket':
        cv.line(P(-.02), P(.1), (60, 60, 60), lw * 1.8)
        c = P(.17)
        ang = math.degrees(math.atan2(uy, ux))
        cv.ellipse(c, (s * .07, s * .05), ang, (190, 230, 240))
        cv.ellipse(c, (s * .07, s * .05), ang, (50, 50, 200), lw * 1.4)
        for k in (-1, 0, 1):
            cv.line(P(.12, k * .02), P(.22, k * .02), (150, 150, 150), max(1., lw * .4))
    elif prop in ('candle', 'match'):
        if prop == 'candle':
            cv.poly([(h[0] - s * .01, h[1] - s * .045), (h[0] + s * .01, h[1] - s * .045), (h[0] + s * .01, h[1] + s * .01), (h[0] - s * .01, h[1] + s * .01)], (230, 240, 245), INK, lw * .7)
            wick = (h[0], h[1] - s * .05)
        else:
            cv.line((h[0], h[1] + s * .005), (h[0] + facing * s * .01, h[1] - s * .04), (130, 190, 230), lw * 1.2)
            wick = (h[0] + facing * s * .012, h[1] - s * .045)
            cv.circle(wick, s * .006, (40, 40, 200))
        fl = 1 + .18 * math.sin(t * 17)
        cv.ellipse((wick[0], wick[1] - s * .014 * fl), (s * .009 * fl, s * .018 * fl), 0, (40, 150, 250))
        cv.ellipse((wick[0], wick[1] - s * .01), (s * .004, s * .009), 0, (150, 235, 255))
        overlay_poly(cv, [(wick[0] + math.cos(k * .5) * s * .06, wick[1] - s * .012 + math.sin(k * .5) * s * .06) for k in range(13)], (170, 235, 250), .15)
    elif prop == 'spray_can':
        cv.poly([(h[0] - s * .014, h[1] - s * .05), (h[0] + s * .014, h[1] - s * .05), (h[0] + s * .014, h[1] + s * .02), (h[0] - s * .014, h[1] + s * .02)], (60, 170, 90), INK, lw * .8)
        cv.poly([(h[0] - s * .006, h[1] - s * .06), (h[0] + s * .006, h[1] - s * .06), (h[0] + s * .006, h[1] - s * .05), (h[0] - s * .006, h[1] - s * .05)], (40, 40, 40))
        for k in range(5):
            q = (t * 3 + k / 5) % 1
            cv.circle((h[0] + facing * s * (.02 + q * .12), h[1] - s * .06 + math.sin(k * 2.1) * s * .03 * q), max(1., s * .006 * (1 + q * 2)), (120, 200, 140))
    elif prop == 'toilet_paper':
        cv.ellipse((h[0], h[1] - s * .01), (s * .024, s * .03), 0, (245, 245, 245))
        cv.ellipse((h[0], h[1] - s * .01), (s * .024, s * .03), 0, INK, lw * .8)
        cv.ellipse((h[0], h[1] - s * .01), (s * .007, s * .009), 0, (180, 180, 180))
        cv.polyline([(h[0], h[1] + s * .02), (h[0] + facing * s * .01, h[1] + s * .06), (h[0] - facing * s * .005, h[1] + s * .1 + math.sin(t * 3) * s * .01)], (240, 240, 240), lw * 2.4)
    elif prop == 'flag':
        top = (h[0], h[1] - s * .3)
        cv.line((h[0], h[1] + s * .03), top, (60, 60, 60), lw * 1.4)
        pts = [(top[0] + facing * k * s * .03, top[1] + s * .004 * k + math.sin(t * 6 + k * .9) * s * .01) for k in range(6)]
        low = [(x, y + s * .08) for x, y in pts]
        cv.poly(pts + low[::-1], (60, 60, 210), INK, lw)
    elif prop == 'wallet':
        cv.poly([(h[0] - s * .03, h[1] - s * .025), (h[0] + s * .03, h[1] - s * .025), (h[0] + s * .03, h[1] + s * .01), (h[0] - s * .03, h[1] + s * .01)], (40, 70, 110), INK, lw)
        cv.line((h[0] - s * .03, h[1] - s * .012), (h[0] + s * .03, h[1] - s * .012), (30, 50, 80), lw * .7)
        cv.poly([(h[0] - s * .02, h[1] - s * .035), (h[0] + s * .015, h[1] - s * .035), (h[0] + s * .015, h[1] - s * .025), (h[0] - s * .02, h[1] - s * .025)], (110, 190, 120))
    elif prop == 'banana':
        pts = [(h[0] + facing * s * (.04 * math.sin(k / 6 * math.pi) - .005), h[1] - s * .05 + k * s * .014) for k in range(7)]
        cv.polyline(pts, (60, 210, 240), lw * 3)
        cv.polyline(pts, INK, max(1., lw * .5))


def draw_more_big(cv, prop, c, s, facing, t, x0, x1, y0, y1, w, h, lw, rect):
    """The 25 Nov big props in their box (x0..x1, y0..y1) centred on c."""
    t = t or 0.
    if prop == 'cake':
        cv.poly(rect(x0, y0 + h * .45, x1, y1), (150, 190, 235), INK, lw)
        cv.poly(rect(x0 + w * .12, y0 + h * .1, x1 - w * .12, y0 + h * .45), (210, 185, 245), INK, lw)
        cv.polyline([(x0 + w * .12 + k * w * .076, y0 + h * (.12 if k % 2 else .22)) for k in range(11)], (250, 250, 250), lw * 1.4)
        for k in range(3):
            cx = x0 + w * (.3 + k * .2)
            cv.line((cx, y0 + h * .1), (cx, y0 - h * .15), (230, 160, 90), lw * 1.6)
            cv.ellipse((cx, y0 - h * .22), (w * .02, h * .07 * (1 + .15 * math.sin(t * 15 + k))), 0, (40, 160, 250))
    elif prop in ('suitcase', 'toolbox', 'first_aid', 'cooler'):
        col = dict(suitcase=(60, 90, 150), toolbox=(50, 50, 200), first_aid=(240, 240, 240), cooler=(190, 130, 60))[prop]
        cv.ellipse((c[0], y0), (w * .18, h * .25), 0, INK, lw * 1.6, 180, 360)      # handle
        cv.poly(rect(x0, y0, x1, y1), col, INK, lw)
        if prop == 'suitcase':
            for xx in (x0 + w * .25, x1 - w * .25):
                cv.line((xx, y0), (xx, y1), shade(col, .7), lw * 1.4)
        elif prop == 'toolbox':
            cv.line((x0, y0 + h * .3), (x1, y0 + h * .3), shade(col, .7), lw)
            cv.poly(rect(c[0] - w * .08, y0 + h * .22, c[0] + w * .08, y0 + h * .4), (170, 170, 170), INK, lw * .6)
        elif prop == 'first_aid':
            cv.poly(rect(c[0] - w * .07, y0 + h * .2, c[0] + w * .07, y1 - h * .2), (50, 50, 210))
            cv.poly(rect(c[0] - w * .2, c[1] - h * .1, c[0] + w * .2, c[1] + h * .1), (50, 50, 210))
        else:
            cv.poly(rect(x0, y0, x1, y0 + h * .3), (245, 245, 245), INK, lw)
    elif prop == 'watering_can':
        cv.poly([(x0 + w * .2, y0 + h * .2), (x1 - w * .25, y0 + h * .2), (x1 - w * .2, y1), (x0 + w * .15, y1)], (90, 170, 80), INK, lw)
        spout_end = (c[0] + facing * w * .6, y0 - h * .05)
        cv.line((c[0] + facing * w * .25, y1 - h * .3), spout_end, (90, 170, 80), lw * 2.4)
        cv.ellipse((c[0] - facing * w * .05, y0 + h * .2), (w * .22, h * .3), 0, INK, lw * 1.4, 180, 360)
        for k in range(4):
            q = (t * 2 + k / 4) % 1
            cv.circle((spout_end[0] + facing * w * .05, spout_end[1] + q * h * 1.2), max(1., w * .025), (230, 180, 120))
    elif prop == 'gift':
        cv.poly(rect(x0, y0 + h * .15, x1, y1), (180, 90, 200), INK, lw)
        cv.poly(rect(x0 - w * .04, y0, x1 + w * .04, y0 + h * .2), (200, 110, 220), INK, lw)
        cv.poly(rect(c[0] - w * .07, y0, c[0] + w * .07, y1), (60, 200, 245))
        for side in (-1, 1):
            cv.ellipse((c[0] + side * w * .12, y0 - h * .08), (w * .12, h * .1), side * 20, (60, 200, 245))
            cv.ellipse((c[0] + side * w * .12, y0 - h * .08), (w * .12, h * .1), side * 20, INK, lw * .7)
    elif prop == 'tire':
        cv.circle(c, w * .5, (40, 40, 40))
        cv.circle(c, w * .5, INK, lw)
        cv.circle(c, w * .26, (150, 150, 155))
        cv.circle(c, w * .26, INK, lw)
        for k in range(10):
            a_ = k * math.tau / 10 + t * .5
            cv.line((c[0] + math.cos(a_) * w * .4, c[1] + math.sin(a_) * w * .4), (c[0] + math.cos(a_) * w * .48, c[1] + math.sin(a_) * w * .48), (90, 90, 90), lw)
    elif prop == 'barrel':
        cv.poly([(x0 + w * .08, y0), (x1 - w * .08, y0), (x1, c[1]), (x1 - w * .08, y1), (x0 + w * .08, y1), (x0, c[1])], (50, 100, 150), INK, lw)
        for yy in (y0 + h * .2, y1 - h * .2):
            cv.line((x0 + w * .03, yy), (x1 - w * .03, yy), (90, 90, 90), lw * 1.6)
        cv.ellipse((c[0], y0), (w * .42, h * .06), 0, (40, 80, 120))
    elif prop == 'fishbowl':
        cv.circle(c, w * .5, (245, 230, 210))
        cv.ellipse((c[0], c[1] + h * .1), (w * .46, h * .35), 0, (230, 190, 120), -1, 0, 180)
        fx_ = c[0] + math.sin(t * 1.4) * w * .2
        cv.ellipse((fx_, c[1] + h * .15), (w * .1, h * .06), 0, (40, 140, 245))
        cv.poly([(fx_ - w * .09 * (1 if math.cos(t * 1.4) > 0 else -1), c[1] + h * .15), (fx_ - w * .16 * (1 if math.cos(t * 1.4) > 0 else -1), c[1] + h * .09),
                 (fx_ - w * .16 * (1 if math.cos(t * 1.4) > 0 else -1), c[1] + h * .21)], (40, 140, 245))
        cv.circle(c, w * .5, INK, lw)
        cv.line((c[0] - w * .3, c[1] - h * .25), (c[0] - w * .2, c[1] - h * .35), (255, 255, 255), lw * 1.4)
    elif prop == 'plant':
        cv.poly([(x0 + w * .15, c[1] + h * .1), (x1 - w * .15, c[1] + h * .1), (x1 - w * .25, y1), (x0 + w * .25, y1)], (60, 100, 190), INK, lw)
        for k in range(5):
            a_ = -math.pi / 2 + (k - 2) * .45 + math.sin(t * 1.5 + k) * .05
            tip = (c[0] + math.cos(a_) * h * .55, c[1] + h * .1 + math.sin(a_) * h * .55)
            mid = ((c[0] + tip[0]) / 2, (c[1] + h * .1 + tip[1]) / 2)
            cv.ellipse(mid, (h * .28, w * .1), math.degrees(a_), (70, 160, 70))
            cv.ellipse(mid, (h * .28, w * .1), math.degrees(a_), INK, lw * .6)
    elif prop == 'tv':
        cv.poly(rect(x0, y0, x1, y1 - h * .12), (40, 40, 40), INK, lw)
        glow = (200 + int(30 * math.sin(t * 5)), 170, 120)
        cv.poly(rect(x0 + w * .07, y0 + h * .1, x1 - w * .07, y1 - h * .22), glow)
        cv.line((c[0], y1 - h * .12), (c[0], y1), INK, lw * 1.6)
        cv.line((c[0] - w * .15, y1), (c[0] + w * .15, y1), INK, lw * 1.6)
    elif prop == 'log':
        cv.poly(rect(x0, y0, x1, y1), (50, 90, 140), INK, lw)
        end = x1 if facing > 0 else x0
        cv.ellipse((end, c[1]), (w * .04, h * .5), 0, (140, 190, 225))
        cv.ellipse((end, c[1]), (w * .04, h * .5), 0, INK, lw)
        cv.ellipse((end, c[1]), (w * .015, h * .22), 0, (80, 130, 180), lw * .7)
        for k in range(3):
            xx = x0 + w * (.2 + k * .25)
            cv.line((xx, y0 + h * .3), (xx + w * .1, y0 + h * .35), (40, 70, 110), lw * .7)
    elif prop == 'surfboard':
        cv.ellipse(c, (w / 2, h / 2), 0, (230, 220, 120))
        cv.ellipse(c, (w / 2, h / 2), 0, INK, lw)
        cv.line((x0 + w * .1, c[1]), (x1 - w * .1, c[1]), (60, 60, 210), lw * 1.6)
    elif prop == 'drum':
        cv.poly(rect(x0, y0, x1, y1), (60, 60, 200), INK, lw)
        cv.ellipse((c[0], y0), (w / 2, h * .16), 0, (235, 235, 235))
        cv.ellipse((c[0], y0), (w / 2, h * .16), 0, INK, lw)
        for k in range(5):
            xx = x0 + w * k / 4
            cv.line((xx, y0 + h * .1), (x0 + w * ((k + .5) % 4.5) / 4, y1), (60, 200, 245), lw * .8)
    elif prop == 'guitar':
        body = (c[0] - facing * w * .2, c[1])
        cv.circle((body[0] - facing * w * .07, body[1]), h * .55, (60, 130, 200))
        cv.circle((body[0] + facing * w * .05, body[1]), h * .42, (60, 130, 200))
        cv.circle((body[0] - facing * w * .07, body[1]), h * .55, INK, lw)
        cv.circle(body, h * .16, (30, 50, 80))
        neck_end = (c[0] + facing * w * .5, c[1] - h * .25)
        cv.line((body[0] + facing * w * .1, body[1]), neck_end, (40, 70, 110), lw * 2.6)
        cv.poly([neck_end, (neck_end[0] + facing * w * .08, neck_end[1] - h * .08), (neck_end[0] + facing * w * .1, neck_end[1] + h * .02)], (40, 70, 110), INK, lw * .6)
    elif prop == 'sandbag':
        cv.poly([(x0 + w * .05, y0 + h * .2), (x1 - w * .05, y0 + h * .1), (x1, y1 - h * .2), (x1 - w * .08, y1), (x0 + w * .08, y1), (x0, y1 - h * .25)],
                (140, 185, 210), INK, lw)
        cv.line((x0 + w * .15, y0 + h * .5), (x1 - w * .2, y0 + h * .45), (100, 140, 170), lw * .8)


BIG.update(MORE_BIG)
LONG = LONG + ('log', 'surfboard')
HANG = HANG + ('suitcase', 'toolbox', 'first_aid', 'watering_can', 'cooler')
TWO = TWO + ('cake', 'gift', 'tire', 'barrel', 'fishbowl', 'plant', 'tv', 'drum', 'guitar', 'sandbag', 'controller', 'tablet', 'newspaper')


def draw_tool(cv, sprite, j, size, facing):
    """A painted tool from the library (a snow shovel, a flare, a fire axe) held in the front hand, turned along the
    forearm and sized to the figure (owner, 16 Nov: the characters hold and use whatever object the story needs)."""
    import numpy as np
    cv2 = cv.cv2
    frame = cv.frame
    h, w = sprite.shape[:2]
    target = max(8., size * .3)
    scale = target / max(h, w)
    small = cv2.resize(sprite, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    if facing < 0:
        small = small[:, ::-1]
    hx, hy = j['fhand']
    ex, ey = j['felbow']
    angle = math.degrees(math.atan2(hy - ey, hx - ex))
    turn = -(angle - (0 if facing > 0 else 180)) * .5        # half way between upright and along the arm
    sh, sw = small.shape[:2]
    side = int(math.hypot(sh, sw)) + 2
    pad = np.zeros((side, side, 4), np.uint8)
    pad[(side - sh) // 2:(side - sh) // 2 + sh, (side - sw) // 2:(side - sw) // 2 + sw] = small
    m = cv2.getRotationMatrix2D((side / 2, side / 2), turn, 1.)
    pad = cv2.warpAffine(pad, m, (side, side), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    x0, y0 = int(hx - side / 2), int(hy - side / 2)
    H, W = frame.shape[:2]
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + side), min(H, y0 + side)
    if xa >= xb or ya >= yb:
        return
    part = pad[ya - y0:yb - y0, xa - x0:xb - x0]
    alpha = part[..., 3:4].astype(np.float32) / 255
    frame[ya:yb, xa:xb] = (frame[ya:yb, xa:xb] * (1 - alpha) + part[..., :3] * alpha).astype(np.uint8)


ANIMAL_SIZE = dict(cat=.34, dog=.45, bird=.14, mouse=.12, goat=.34, sheep=.33, cow=.5, pig=.3, horse=.56, rabbit=.14, chicken=.14, duck=.14)


def draw_animal(cv, kind, x, ground, size, facing, t, moving=False, colour='#2B2B2B'):
    """A small animal in the same ink style (after the stix animal library, MIT: a body line, a round head, ears that
    tell the kind, four legs with a walk cycle, a tail). size is the human figure's size; the animal scales from it."""
    s = size * ANIMAL_SIZE.get(kind, .3)
    lw = max(2., size * .014)
    ink = bgr(colour) if colour.startswith('#') else INK
    f = facing
    step = math.sin(t * 9) if moving else 0.
    if kind in FARM:
        draw_farm_animal(cv, kind, x, ground, s, lw, f, t, moving)
        return
    if kind == 'bird':
        # a pigeon in the series' ink style: grey body, a green-purple neck, a pecking head and a flapping wing (24 Nov:
        # the flock read as dark dots on a phone)
        hop = abs(math.sin(t * 6)) * s * .25 if moving else 0.
        peck = max(0., math.sin(t * 3.1)) ** 4 * s * .18 if not moving else 0.
        body = (x, ground - s * .45 - hop)
        olw = max(1.2, lw * .8)
        cv.ellipse((body[0] - f * s * .32, body[1] + s * .02), (s * .28, s * .1), -f * 12, (70, 70, 80))            # tail
        cv.ellipse(body, (s * .46, s * .31), 0, (150, 145, 150))
        cv.ellipse(body, (s * .46, s * .31), 0, INK, olw)
        neck = (body[0] + f * s * .3, body[1] - s * .16 + peck * .5)
        cv.circle(neck, s * .17, (120, 140, 110))
        head = (body[0] + f * s * .44, body[1] - s * .3 + peck)
        cv.circle(head, s * .17, (150, 145, 150))
        cv.circle(head, s * .17, INK, olw)
        cv.poly([(head[0] + f * s * .14, head[1] - s * .03), (head[0] + f * s * .3, head[1] + s * .02), (head[0] + f * s * .14, head[1] + s * .06)], (60, 150, 230))
        cv.circle((head[0] + f * s * .05, head[1] - s * .04), max(1., s * .04), INK)
        flap = math.sin(t * 14) if moving else math.sin(t * .8) * .1
        tip = (body[0] - f * s * .3, body[1] - s * .15 - flap * s * .45)
        cv.poly([(body[0] + f * s * .1, body[1] - s * .12), tip, (body[0] - f * s * .2, body[1] + s * .05)], (120, 115, 125), INK, olw)
        for k in (-1, 1):
            cv.line((body[0] + k * s * .08, body[1] + s * .28), (body[0] + k * s * .1, ground - hop), (60, 110, 220), max(1.2, lw * .7))
        return
    tall = s * (.32 if kind != 'mouse' else .2)
    hip = (x - f * s * .42, ground - tall)
    chest = (x + f * s * .38, ground - tall * 1.05)
    cv.line(hip, chest, ink, lw * 1.6)
    for k, base in enumerate((hip, hip, chest, chest)):
        swing = (step if k % 2 == 0 else -step) * s * .12 * (1 if k < 2 else -1)
        off = (k % 2) * s * .06 * f
        cv.line((base[0] + off, base[1]), (base[0] + off + swing, ground), ink, lw)
    head = (chest[0] + f * s * .16, chest[1] - s * .16)
    r = s * (.17 if kind != 'mouse' else .14)
    cv.circle(head, r, (245, 245, 245))
    cv.circle(head, r, ink, lw)
    if kind == 'cat':
        for k in (-.5, .45):
            cv.poly([(head[0] + k * r - r * .3, head[1] - r * .7), (head[0] + k * r, head[1] - r * 1.6), (head[0] + k * r + r * .3, head[1] - r * .7)], (245, 245, 245), ink, lw * .8)
        for k in (-1, 0, 1):
            cv.line((head[0] + f * r * .9, head[1] + r * .2), (head[0] + f * r * 1.8, head[1] + r * (.2 + .25 * k)), ink, lw * .5)
        tail = [(hip[0] - f * s * (.05 + .07 * q), hip[1] - s * .09 * q * q - math.sin(t * 2 + q) * s * .03) for q in range(6)]
    elif kind == 'dog':
        cv.ellipse((head[0] - f * r * .55, head[1] - r * .1), (r * .3, r * .7), 15 * f, (90, 130, 170))
        cv.ellipse((head[0] + f * r * 1.05, head[1] + r * .25), (r * .45, r * .3), 0, (245, 245, 245))
        cv.circle((head[0] + f * r * 1.45, head[1] + r * .2), lw * .7, INK)
        wag = math.sin(t * 12) * s * .08
        tail = [(hip[0] - f * s * .05 * q, hip[1] - s * .05 * q + wag * q / 5) for q in range(6)]
    else:
        for k in (-.3, .3):
            cv.circle((head[0] + k * r, head[1] - r * .9), r * .45, (200, 180, 230))
            cv.circle((head[0] + k * r, head[1] - r * .9), r * .45, ink, lw * .7)
        tail = [(hip[0] - f * s * .08 * q, hip[1] + s * .02 * q + math.sin(t * 4 + q) * s * .02) for q in range(8)]
    cv.polyline(tail, ink, lw)
    cv.circle((head[0] + f * r * .45, head[1] - r * .15), lw * .55, INK)


FARM_LOOK = dict(goat=((235, 238, 240), (60, 60, 60)), sheep=((240, 240, 240), (50, 50, 50)), cow=((245, 245, 245), (40, 40, 40)),
                 pig=((185, 175, 245), (150, 140, 225)), horse=((60, 105, 150), (30, 55, 85)), rabbit=((200, 205, 210), (170, 175, 180)),
                 chicken=((245, 245, 245), (50, 50, 210)), duck=((240, 240, 240), (60, 170, 240)))


def draw_farm_animal(cv, kind, x, ground, s, lw, f, t, moving):
    """The 25 Nov farm animals in the series' ink style: a filled body, four legs with a walk cycle (two for the birds),
    and what tells the kind: a goat's horns and beard, a sheep's wool, a cow's patches, a pig's snout, a horse's mane,
    long rabbit ears, a hen's comb, a duck's flat bill."""
    body_c, mark_c = FARM_LOOK[kind]
    olw = max(1.2, lw * .8)
    step = math.sin(t * 9) if moving else 0.
    bob = abs(step) * s * .02
    if kind in ('chicken', 'duck'):
        peck = max(0., math.sin(t * 2.7)) ** 4 * s * .2 if not moving else 0.
        body = (x, ground - s * .5 - bob)
        for k in (-1, 1):
            cv.line((body[0] + k * s * .08, body[1] + s * .25), (body[0] + k * s * .1 + step * k * s * .08, ground), (60, 150, 230), olw)
        cv.ellipse(body, (s * .42, s * .3), -f * 10, body_c)
        cv.ellipse(body, (s * .42, s * .3), -f * 10, INK, olw)
        cv.poly([(body[0] - f * s * .32, body[1] - s * .05), (body[0] - f * s * .55, body[1] - s * .3), (body[0] - f * s * .45, body[1] + s * .05)], body_c, INK, olw)
        head = (body[0] + f * s * .35, body[1] - s * .38 + peck)
        cv.circle(head, s * .16, body_c)
        cv.circle(head, s * .16, INK, olw)
        if kind == 'chicken':
            for k in range(3):
                cv.circle((head[0] - f * s * .06 + f * k * s * .06, head[1] - s * .17), s * .05, mark_c)
            cv.poly([(head[0] + f * s * .13, head[1] - s * .03), (head[0] + f * s * .3, head[1] + s * .02), (head[0] + f * s * .13, head[1] + s * .06)], (60, 190, 240))
            cv.ellipse((head[0] + f * s * .1, head[1] + s * .12), (s * .04, s * .06), 0, mark_c)
        else:
            cv.ellipse((head[0] + f * s * .2, head[1] + s * .03), (s * .13, s * .05), 0, mark_c)
            cv.ellipse((head[0] + f * s * .2, head[1] + s * .03), (s * .13, s * .05), 0, INK, olw * .7)
        cv.circle((head[0] + f * s * .05, head[1] - s * .04), max(1., s * .035), INK)
        return
    tall = s * dict(goat=.42, sheep=.36, cow=.45, pig=.26, horse=.55, rabbit=.18)[kind]
    long_ = s * dict(goat=.42, sheep=.42, cow=.5, pig=.42, horse=.48, rabbit=.32)[kind]
    thick = s * dict(goat=.17, sheep=.24, cow=.24, pig=.22, horse=.2, rabbit=.16)[kind]
    cy = ground - tall - thick * .5 - bob
    hip, chest = (x - f * long_ * .7, cy), (x + f * long_ * .7, cy)
    legs = (hip, hip, chest, chest) if kind != 'rabbit' else (hip, chest)
    for k, base in enumerate(legs):
        swing = (step if k % 2 == 0 else -step) * s * .1 * (1 if k < 2 else -1)
        off = (k % 2) * s * .05 * f
        cv.line((base[0] + off, base[1] + thick * .3), (base[0] + off + swing, ground), INK, lw * (1.2 if kind in ('cow', 'horse') else 1.))
    if kind == 'sheep':
        for k in range(7):
            cx = x - f * long_ * .8 + f * long_ * 1.6 * k / 6
            cv.circle((cx, cy - thick * .25 * math.sin(k * 1.7)), thick * .62, body_c)
            cv.circle((cx, cy - thick * .25 * math.sin(k * 1.7)), thick * .62, INK, olw * .8)
        for k in range(7):
            cx = x - f * long_ * .8 + f * long_ * 1.6 * k / 6
            cv.circle((cx, cy - thick * .25 * math.sin(k * 1.7)), thick * .5, body_c)
    else:
        cv.ellipse((x, cy), (long_ * .95, thick), 0, body_c)
        cv.ellipse((x, cy), (long_ * .95, thick), 0, INK, olw)
    if kind == 'cow':
        for dx, dy, r in ((-.3, -.2, .45), (.25, .15, .35), (-.55, .3, .25)):
            cv.ellipse((x + f * long_ * dx, cy + thick * dy), (thick * r * 1.4, thick * r), 15, mark_c)
    if kind == 'pig':
        tail = [(hip[0] - f * thick * (.8 + .12 * q), cy - thick * .3 + math.sin(q * 1.8) * thick * .15) for q in range(6)]
        cv.polyline(tail, INK, olw)
    elif kind in ('goat', 'horse', 'cow'):
        cv.line((hip[0] - f * long_ * .25, cy - thick * .4), (hip[0] - f * long_ * .4, cy + thick * (1.4 if kind == 'horse' else .6) + math.sin(t * 3) * thick * .2),
                mark_c, lw * (1.6 if kind == 'horse' else 1.))
    elif kind == 'rabbit':
        cv.circle((hip[0] - f * thick * .9, cy - thick * .2), thick * .45, (250, 250, 250))
    graze = max(0., math.sin(t * .9 + x * .01)) ** 6 if not moving else 0.
    neck_up = dict(goat=.9, sheep=.4, cow=.5, pig=.1, horse=1.4, rabbit=.6)[kind] * thick * (1 - graze * 1.6)
    head = (chest[0] + f * thick * (.9 if kind != 'horse' else 1.1), cy - neck_up)
    r = thick * dict(goat=.72, sheep=.7, cow=.85, pig=.85, horse=.75, rabbit=.75)[kind]
    if kind in ('goat', 'horse', 'cow'):
        cv.line(chest, head, body_c, thick * 1.1)
        cv.line(chest, head, INK, olw) if kind == 'horse' else None
    if kind == 'horse':
        cv.polyline([(chest[0] - f * thick * .2, cy - thick * .6), (head[0] - f * r * .5, head[1] - r * .6)], mark_c, lw * 2.2)
    face_c = (55, 55, 55) if kind == 'sheep' else body_c
    cv.ellipse((head[0] + f * r * .25, head[1]), (r * 1.15, r * .85), 15 * f, face_c)
    cv.ellipse((head[0] + f * r * .25, head[1]), (r * 1.15, r * .85), 15 * f, INK, olw)
    if kind == 'goat':
        for k in (-.15, .15):
            cv.polyline([(head[0] + f * r * k, head[1] - r * .6), (head[0] - f * r * (.4 - k), head[1] - r * 1.5), (head[0] - f * r * (.9 - k), head[1] - r * 1.3)], (120, 130, 140), lw)
        cv.poly([(head[0] + f * r * .9, head[1] + r * .6), (head[0] + f * r * 1.1, head[1] + r * 1.4), (head[0] + f * r * .6, head[1] + r * .7)], mark_c)
    elif kind == 'cow':
        for k in (-.3, .3):
            cv.line((head[0] + f * r * k, head[1] - r * .7), (head[0] + f * r * (k - .2), head[1] - r * 1.3), (200, 220, 230), lw)
        cv.ellipse((head[0] + f * r * 1.05, head[1] + r * .3), (r * .45, r * .35), 0, (185, 175, 245))
    elif kind == 'pig':
        cv.ellipse((head[0] + f * r * 1.25, head[1] + r * .1), (r * .25, r * .32), 0, mark_c)
        cv.ellipse((head[0] + f * r * 1.25, head[1] + r * .1), (r * .25, r * .32), 0, INK, olw * .7)
        cv.poly([(head[0] - f * r * .1, head[1] - r * .6), (head[0] + f * r * .2, head[1] - r * 1.2), (head[0] + f * r * .45, head[1] - r * .6)], body_c, INK, olw * .7)
    elif kind == 'rabbit':
        for k in (-.15, .2):
            cv.ellipse((head[0] - f * r * (.1 - k), head[1] - r * 1.5), (r * .22, r * .8), 10 * f, body_c)
            cv.ellipse((head[0] - f * r * (.1 - k), head[1] - r * 1.5), (r * .22, r * .8), 10 * f, INK, olw * .7)
    elif kind == 'sheep':
        cv.ellipse((head[0] - f * r * .4, head[1] - r * .2), (r * .45, r * .2), -20 * f, (55, 55, 55))
    elif kind == 'horse':
        cv.poly([(head[0] - f * r * .2, head[1] - r * .7), (head[0] - f * r * .05, head[1] - r * 1.3), (head[0] + f * r * .15, head[1] - r * .7)], body_c, INK, olw * .7)
    eye_c = (255, 255, 255) if kind in ('sheep', 'horse') else INK
    cv.circle((head[0] + f * r * .35, head[1] - r * .2), max(1., lw * .55), eye_c)


def overlay_poly(cv, pts, colour, alpha):
    import numpy as np
    layer = cv.frame.copy()
    arr = np.array([cv.p(q) for q in pts], dtype=np.int32)
    cv.cv2.fillPoly(layer, [arr], colour, cv.cv2.LINE_AA, cv.SHIFT)
    cv.cv2.addWeighted(layer, alpha, cv.frame, 1 - alpha, 0, cv.frame)


def sheet(path, designs, width=1600, height=900):
    """A character sheet for the settings page: each character in a row of expressions and poses."""
    import numpy as np
    import cv2
    frame = np.full((height, width, 3), (208, 232, 244), np.uint8)
    cv = Canvas(cv2, frame)
    rows = len(designs)
    looks = (('idle', 'neutral'), ('talk', 'happy'), ('point', 'determined'), ('shrug', 'confused'), ('panic', 'scared'), ('think', 'thinking'))
    for r, d in enumerate(designs):
        ground = height * (r + 1) / rows - 40
        size = (height / rows - 70) * d.get('height', 1.)
        for k, (action, face) in enumerate(looks):
            x = width * (k + .5) / len(looks)
            draw_figure(cv, d, pose(action, .9 + k * .37, 3., seed=k), x, ground, size, 1 if k % 2 == 0 else -1, face, t=.9, seed=k + 1)
        cv2.putText(frame, d.get('name', ''), (24, int(ground - size + 30)), cv2.FONT_HERSHEY_DUPLEX, 1.1, (40, 40, 40), 2, cv2.LINE_AA)
    cv2.imwrite(str(path), frame)
    return str(path)
