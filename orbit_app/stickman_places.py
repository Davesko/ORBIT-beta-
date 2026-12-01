"""Place templates of the drawn sets and the layout of one place (pure Python, no OpenCV: the studio uses it too).

match(place) finds the template a story's place fits ("the back storeroom of a supermarket" -> storeroom), things() picks
the kit items the place's description and its sentences name ("the vending machine", "the fuse box") and the nouns the
kit has no drawing for (the studio lets the local model draw those, stickman_set.learn), and layout() writes the place as
a list of items with positions: the description the renderer draws, the same every time for the same seed.
A place no template fits returns None, and the studio paints it with FLUX as before.
"""
import random
import re

import stickman_kit as kit

T = lambda **k: k

TEMPLATES = dict(
    storeroom=T(words='cleaning cupboard|cleaner\'s cupboard|cleaners cupboard|janitor\'s closet|janitor closet|caretaker\'s room|broom cupboard|storeroom|stockroom|store room|stock room|back room|backroom|storage|warehouse|depot|stores|closet|supply room|supply closet|gear room|equipment room|kit room|',
                wall='brick', wall_colour=('#B9B3AA', '#A9A59C', '#BDB0A0'), floor='concrete', ambient=.5, ceil=('tube', 'pipe'),
                pool=(('rack', 4), ('crate_stack', 2), ('pallet_boxes', 2), ('shelving', 2), ('cardboard_box', 2), ('oil_drum', 1), ('cart', 1), ('ladder', 1),
                      ('sack', 1), ('crate_wood', 1), ('mop_bucket', 1), ('wet_floor', 1), ('generator', .5), ('lantern', .5)),
                walls=(('exit_sign', 1), ('extinguisher', 1), ('fuse_box', 1), ('notice_board', .5), ('wall_clock', .5), ('vent', .7), ('sign_plate', .6), ('keypad', .3)),
                must=('door',)),
    post_office=T(words='post office|postoffice|mail room|mailroom|sorting office|sorting room|sorting hall|sorting centre|sorting center|sorting|postal|parcel|parcels|mail centre|mail center|courier|letters|mail',
                  wall='panel', wall_colour=('#CFC6B2', '#C6CCC4', '#D3C8B4'), floor='lino', ambient=.8, ceil=('tube',),
                  pool=(('sorting_table', 3), ('pallet_boxes', 1.5), ('cardboard_box', 2), ('sack', 1.5), ('cart', 1), ('shelving', 1.2), ('filing_cabinet', .6), ('stamp_machine', .6),
                        ('trash_can', .4)),
                  walls=(('pigeonholes', 2), ('notice_board', .8), ('wall_clock', 1), ('label_sign', .8), ('exit_sign', .5), ('calendar', .4)), must=('door',),
                  signs=('SORTING', 'PARCELS', 'FIRST CLASS', 'STAFF ONLY', 'OUTGOING')),
    dock=T(words='loading dock|loading bay|loading area|dock door|bay door|goods in|goods yard|delivery bay|dispatch bay|shipping dock|dock',
           wall='concrete', wall_colour=('#A39D92', '#9C9A94'), floor='concrete', ambient=.55, ceil=('bulb',),
           pool=(('pallet_boxes', 2.5), ('crate_stack', 2), ('cardboard_box', 1.5), ('cart', 1), ('oil_drum', 1), ('sack', .8), ('crate_wood', 1), ('cone', .5)),
           walls=(('exit_sign', .6), ('sign_plate', 1), ('valve_pipe', .5), ('vent', .5), ('fuse_box', .5)), must=('shutter', 'shutter'), signs=('DOCK 1', 'DOCK 2', 'NO PARKING')),
    museum=T(words='museum|sarcophagus|mummy|egyptian|display cases|exhibits|gallery|art gallery|exhibit|exhibition|exhibition hall|display hall|ancient wing|sculpture hall|statue hall|wing of the museum|collection room|vault of the museum|antiquities',
             wall='plain', wall_colour=('#E6E1D6', '#DCD8CE', '#E9E2D2'), floor='tiles', ambient=.8, ceil=('bulb',),
             pool=(('museum_case', 2.5), ('statue', 1.5), ('bench_in', 1), ('plant', .6)),
             walls=(('picture', 3), ('label_sign', .8), ('exit_sign', .4), ('wall_clock', .3)), must=('door',), signs=('ANCIENT WING', 'EXHIBIT', 'NO FLASH', 'GALLERY 2')),
    supermarket=T(words='supermarket|grocery|groceries|aisle|minimarket|mini market|convenience store|corner shop|shop floor|store floor|hypermarket|market hall|food store|checkouts|checkout lanes|tills|self checkout',
                  wall='plain', wall_colour=('#D6CDBB', '#C9C0AE', '#D9D2C0'), floor='tiles', ambient=.85, ceil=('tube',),
                  pool=(('shelf_cans', 3), ('shelf_bottles', 2), ('shelf_boxes', 3), ('shelf_jars', 2), ('cooler_fridge', 2), ('freezer_chest', 1), ('fruit_crates', 1.5),
                        ('checkout', 1), ('cart', 1), ('basket', 1), ('wet_floor', .4), ('atm', .3)),
                  walls=(('label_sign', 1), ('poster', .6), ('wall_clock', .4), ('exit_sign', .5)), must=('double_door',), signs=('AISLE 7', 'DAIRY', 'BAKERY', 'DRINKS', 'FROZEN')),
    shop=T(words='shop|store|boutique|clothing store|shoe store|gift shop|pharmacy|bookshop|bookstore|hardware store|kiosk|newsagent|news agent|newsstand|paper shop',
           wall='plain', wall_colour=('#E3D8C6', '#D2DCE0', '#E5D0C8'), floor='wood', ambient=.85, ceil=('bulb', 'tube'),
           pool=(('clothes_rack', 2), ('shoe_shelf', 1.5), ('bookshelf', 1), ('checkout', 1), ('display_case', 1), ('shelf_boxes', 1.5), ('plant', 1), ('mirror', .5), ('basket', .5)),
           walls=(('poster', 1), ('picture', .6), ('label_sign', .6), ('wall_clock', .4)), must=('double_door',), signs=('SALE', 'OPEN', '50% OFF')),
    mall=T(words='mall|shopping mall|shopping centre|shopping center|atrium|galleria|arcade|food hall|concourse|plaza inside',
           wall='plain', wall_colour=('#E9E4DA', '#E2E6E8', '#ECE2D6'), floor='tiles', ambient=.95, ceil=('tube',),
           pool=(('mall_shop', 4), ('bench', 1.2), ('plant', 1.5), ('trash_can', .6), ('escalator', .5)),
           walls=(('exit_sign', .4), ('poster', .3)), must=('mall_shop', 'escalator', 'fountain', 'mall_shop'), fill=.8),
    toy_shop=T(words='toy shop|toy store|toyshop|toys r|toy department|toy aisle',
               wall='plain', wall_colour=('#F1D9D9', '#DDE9F2', '#F2E7C9'), floor='wood', ambient=.95, ceil=('bulb', 'tube'),
               pool=(('toy_shelf', 4), ('dinosaur', .8), ('display_case', .6), ('checkout', .6), ('basket', .4)),
               walls=(('poster', 1), ('label_sign', .5), ('curtain_window', .6)), must=('toy_shelf', 'dinosaur', 'dinosaur', 'checkout', 'double_door'),
               signs=('TOYS', 'SALE', 'NEW')),
    pet_shop=T(words='pet shop|pet store|aquarium shop|fish shop|aquarium|pet centre|pet center',
               wall='plain', wall_colour=('#DCE8E2', '#E6E2D6'), floor='tiles', ambient=.9, ceil=('tube',),
               pool=(('fish_tank', 3), ('shelf_boxes', 1), ('checkout', .5), ('plant', .5)),
               walls=(('poster', .6), ('label_sign', .4)), must=('fish_tank', 'fish_tank', 'checkout', 'double_door'), signs=('PETS', 'FISH', 'OPEN')),
    kitchen=T(words='kitchen|kitchenette|galley|pantry|staff kitchen|break room|breakroom|bakery|bake shop|patisserie|bread oven',
              wall='tiles', wall_colour=('#E6E2D6', '#D7E3DD', '#E8DCC8'), floor='lino', ambient=.85, ceil=('bulb',),
              pool=(('fridge_home', 2), ('stove', 2), ('sink_counter', 2), ('table', 1), ('chair', 1.5), ('trash_can', 1), ('microwave', 1), ('kettle', .6), ('toaster', .5),
                    ('dish_rack', .5), ('pot_pan', .5), ('stool', .5), ('water_cooler', .4)),
              walls=(('wall_cabinets', 2), ('range_hood', .6), ('wall_clock', .7), ('curtain_window', 1), ('calendar', .6), ('shelf_wall', .8)), must=('stove', 'door')),
    restaurant=T(words='restaurant|diner|cafe|café|coffee shop|canteen|cafeteria|food court|bar|pub|bistro|pizzeria|bakery counter|dining hall',
                 wall='wood', wall_colour=('#B88A62', '#C9A57E', '#9F7A58'), floor='tiles', ambient=.8, ceil=('bulb',),
                 pool=(('table', 2), ('chair', 3), ('stool', 1.5), ('display_case', 1), ('coffee_machine', 1), ('checkout', 1), ('plant', 1), ('trash_can', .5)),
                 walls=(('menu_board', 1.5), ('picture', 1), ('curtain_window', 1), ('wall_clock', .5), ('poster', .5)), must=('door',)),
    ballroom=T(words='ballroom|banquet hall|wedding hall|function room|reception hall|wedding reception|wedding party|gala|dinner dance',
               wall='plain', wall_colour=('#E9DCC6', '#E3D3D6', '#DCD6C8'), floor='wood', ambient=.85, ceil=('chandelier',),
               pool=(('banquet_table', 4), ('chair', 1.2), ('plant', .6)),
               walls=(('curtain_window', 2), ('picture', .8)), must=('banquet_table', 'banquet_table', 'mic_stand', 'door'), fill=.75),
    living=T(words='living room|lounge|sitting room|apartment|flat|home|house|den|family room|parlour|parlor|cabin inside|cottage|mansion|manor|villa|farmhouse|chalet',
             wall='wallpaper', wall_colour=('#D9C9A8', '#C8D3C0', '#D7C0B5', '#C0CCD6'), floor='wood', ambient=.8, ceil=('bulb',),
             pool=(('sofa', 2), ('armchair', 1.5), ('coffee_table', 1.5), ('tv_stand', 1), ('tv', 1), ('floor_lamp', 1), ('bookshelf', 1), ('plant', 1.5), ('rug', 1), ('fireplace', .6),
                   ('dresser', .5), ('radiator', .6)),
             walls=(('picture', 2), ('curtain_window', 1.5), ('wall_clock', .6), ('mirror', .6), ('shelf_wall', .6)), must=('door',)),
    greenhouse=T(words='greenhouse|glasshouse|hothouse|polytunnel|conservatory|potting shed',
                 wall='panel', wall_colour=('#CFE3D8', '#D6E6DE'), floor='concrete', ambient=.95, ceil=(),
                 pool=(('plant', 3), ('oil_drum', 1.5), ('bench_in', .6), ('cart', .3)), walls=(('window', 3),), must=('door',), fill=.9),
    barn_inside=T(words='inside the barn|barn|hayloft|hay loft|stable|stables|cowshed|cow shed|hen house|henhouse|chicken coop|coop|pigsty',
                  wall='panel', wall_colour=('#8A5A3A', '#7A5236', '#93603E'), floor='concrete', ambient=.6, ceil=('bulb',),
                  pool=(('hay', 3), ('crate_wood', 1.5), ('sack', 1.5), ('ladder', .8), ('oil_drum', .4), ('cart', .4)),
                  walls=(('vent', .5), ('wall_clock', .2), ('picture', .2)), must=('door',)),
    hotel_room=T(words='hotel room|guest room|suite|motel room|minibar|room service|hotel bed',
                 wall='wallpaper', wall_colour=('#D9CBB4', '#C9D2D6', '#D8C6C0'), floor='carpet', ambient=.7, ceil=('bulb',),
                 pool=(('nightstand', 2), ('desk', 1.2), ('chair', 1), ('wardrobe', 1.2), ('luggage', .8), ('plant', .6), ('rug', .6), ('dresser', .8)), fill=.8,
                 walls=(('curtain_window', 2), ('picture', 1.5), ('mirror', .8), ('wall_clock', .3)), must=('door',)),
    hotel_lobby=T(words='hotel lobby|hotel reception|hotel front desk|concierge|hotel foyer|hotel entrance|lobby',
                  wall='panel', wall_colour=('#D8C9A8', '#CBBFA6', '#D6CDB8'), floor='tiles', ambient=.8, ceil=('bulb',),
                  pool=(('checkout', 1.5), ('luggage', 1.5), ('cart', 1), ('bench_in', 1), ('plant', 1.5), ('sofa', .8), ('chair', .6)),
                  walls=(('picture', 1.5), ('label_sign', 1), ('wall_clock', 1), ('exit_sign', .4)), must=('double_door',), signs=('RECEPTION', 'LIFTS', 'WELCOME')),
    bedroom=T(words='bedroom|bed room|dorm|dormitory|kids room|nursery|hostel',
              wall='wallpaper', wall_colour=('#C8D3E0', '#E0D0C8', '#D6DCC4'), floor='carpet', ambient=.75, ceil=('bulb',),
              pool=(('bed', 2.5), ('nightstand', 1.5), ('wardrobe', 1.5), ('dresser', 1), ('desk', .8), ('chair', .6), ('plant', .6), ('rug', .8), ('bunk_bed', .4), ('luggage', .4)),
              walls=(('picture', 1.5), ('curtain_window', 1.5), ('poster', 1), ('mirror', .5), ('wall_clock', .4)), must=('door',)),
    bathroom=T(words='bathroom|toilet|restroom|washroom|shower room|lavatory|loo',
               wall='tiles', wall_colour=('#D8E6EA', '#E8E8E0', '#CFE0D8'), floor='tiles', ambient=.85, ceil=('bulb',),
               pool=(('toilet', 2), ('bathroom_sink', 2), ('bathtub', 1.2), ('shower', 1), ('washing_machine', .6), ('trash_can', .5)),
               walls=(('mirror', 2), ('towel_rail', 1.5), ('medicine_cabinet', 1)), must=('door',)),
    office=T(words='boardroom|board room|office|workplace|cubicle|meeting room|conference room|reception|headquarters|hq|newsroom|study|bank office|call centre|call center',
             wall='plain', wall_colour=('#DAD7CE', '#CFD6DA', '#E0D8C8'), floor='carpet', ambient=.85, ceil=('tube',),
             pool=(('desk', 3), ('computer', 2), ('office_chair', 2.5), ('filing_cabinet', 1.5), ('water_cooler', .8), ('printer', 1), ('plant', 1), ('trash_can', .8), ('bookshelf', .6)),
             walls=(('whiteboard', 1), ('wall_clock', .8), ('notice_board', .8), ('picture', .6), ('curtain_window', .8), ('calendar', .6)), must=('door',)),
    classroom=T(words='classroom|school|class room|lecture|lecture hall|lesson|teacher|kindergarten|detention|homeroom|chalkboard|blackboard|desks|school desks',
                wall='plain', wall_colour=('#E3D9B8', '#CFE0D0', '#E0D4C0'), floor='lino', ambient=.85, ceil=('tube',),
                pool=(('school_desk', 4), ('chair', 3), ('desk', 1), ('globe', .6), ('bookshelf', .8), ('trash_can', .5), ('lockers', .6)),
                walls=(('blackboard', 2), ('wall_clock', 1), ('map_wall', 1), ('poster', 1), ('notice_board', .8), ('curtain_window', 1)), must=('door',)),
    hospital=T(words='hospital|ward|clinic|infirmary|patient room|er|emergency room|surgery|doctor|medical|vet|veterinary|nursing home',
               wall='plain', wall_colour=('#DCE6E4', '#E4E4DC', '#D6E0E8'), floor='lino', ambient=.9, ceil=('tube',),
               pool=(('hospital_bed', 3), ('iv_stand', 2), ('curtain_divider', 1.5), ('wheelchair', 1), ('chair', .8), ('nightstand', 1), ('trash_can', .5), ('bathroom_sink', .4)),
               walls=(('monitor_med', 1.5), ('medicine_cabinet', 1), ('wall_clock', .6), ('curtain_window', .8), ('first_aid_box', .5), ('sign_plate', .4)), must=('door',)),
    lab=T(words='lab|laboratory|research|science room|chemistry',
          wall='tiles', wall_colour=('#E0E6E8', '#DCE2D6'), floor='lino', ambient=.9, ceil=('tube',),
          pool=(('lab_bench', 3), ('stool', 1.5), ('filing_cabinet', .8), ('server_rack', .5), ('computer', .8), ('fridge_home', .5), ('shelving', .6)),
          walls=(('whiteboard', 1), ('medicine_cabinet', .7), ('sign_plate', 1), ('wall_clock', .5), ('first_aid_box', .5)), must=('door',)),
    hallway_home=T(words='landing|upstairs hallway|house hallway|mansion hallway|grand hallway|entrance hall|front hall',
                   wall='wallpaper', wall_colour=('#C9B79A', '#BFC6B0', '#C7B0A4'), floor='wood', ambient=.72, ceil=('bulb',),
                   pool=(('dresser', 1.2), ('armchair', 1), ('plant', 1.2), ('bookshelf', 1), ('floor_lamp', 1), ('rug', 1), ('nightstand', .6), ('radiator', .6)),
                   walls=(('picture', 2.5), ('curtain_window', 1.5), ('mirror', 1), ('wall_clock', .6), ('shelf_wall', .5)), must=('door', 'door')),
    corridor=T(words='corridor|hallway|hall way|passage|passageway|hall|landing|stairwell|lobby|foyer|entrance hall|waiting room|reception area|tunnel',
               wall='panel', wall_colour=('#D2CBBB', '#C7CFD3', '#D8D0C0'), floor='lino', ambient=.75, ceil=('tube',),
               pool=(('bench_in', 1.5), ('water_fountain', 1), ('vending', 1.2), ('plant', 1), ('trash_can', .8), ('chair', .6), ('wet_floor', .4)),
               walls=(('notice_board', 1), ('fire_alarm', 1), ('extinguisher', 1), ('exit_sign', 1), ('picture', .6), ('label_sign', .6), ('wall_clock', .5), ('fire_hose', .5)),
               must=('door', 'door'), signs=('STAFF ONLY', 'ROOM 104', 'WC', 'STAIRS')),
    elevator=T(words='elevator|lift|lift lobby|elevator lobby',
               wall='panel', wall_colour=('#C9C9C2', '#BFC5C9'), floor='tiles', ambient=.8, ceil=('tube',),
               pool=(('plant', 1), ('bench_in', 1), ('trash_can', .6)), walls=(('elevator_buttons', 2), ('notice_board', .6), ('label_sign', .5)),
               must=('elevator', 'elevator')),
    basement=T(words='basement|cellar|boiler room|utility room|crawlspace|bunker|shelter|vault|sewer|underground',
               wall='concrete', wall_colour=('#9E9A92', '#A39D90'), floor='concrete', ambient=.35, ceil=('bulb', 'pipe'),
               pool=(('boiler', 1.5), ('shelving', 2), ('cardboard_box', 2), ('oil_drum', 1.2), ('washing_machine', .8), ('generator', 1), ('ladder', .8), ('sack', 1),
                     ('lantern', .8), ('tire_stack', .4)),
               walls=(('fuse_box', 1.5), ('valve_pipe', 1.5), ('big_switch', .8), ('vent', 1), ('sign_plate', .5)), must=('door',)),
    hut=T(words='tool shed|garden shed|potting shed|shed|hut|maintenance hut|mountain hut|ski hut|warming hut|lodge|ski lodge|log cabin|ranger station|ranger hut|cabin interior|bothy|refuge',
          wall='wood', wall_colour=('#A07A58', '#B08A62', '#8E6B4C'), floor='wood', ambient=.55, ceil=('bulb',),
          pool=(('workbench', 1.5), ('toolbox', 1.5), ('shelving', 1.5), ('stove', 1), ('crate_wood', 1), ('lantern', .8), ('chair', .8), ('table', .8), ('sack', .6),
                ('ladder', .5), ('gas_can', .5)),
          walls=(('pegboard', 1), ('window', 1.2), ('shelf_wall', .8), ('wall_clock', .4), ('picture', .3)), must=('door',)),
    garage=T(words='garage|workshop|repair shop|mechanic|shed|barn inside|hangar|car park inside|tool shed|factory|plant floor|engine room|machine room|engine bay|fire station|apparatus bay|truck bay|vehicle bay',
             wall='brick', wall_colour=('#A9A59C', '#B5A898', '#9FA5A9'), floor='concrete', ambient=.6, ceil=('tube', 'bulb'),
             pool=(('workbench', 2), ('toolbox', 1.5), ('tire_stack', 1.2), ('oil_drum', 1.5), ('ladder', 1), ('shelving', 1.2), ('generator', 1), ('car', 1), ('gas_can', 1),
                   ('cardboard_box', 1), ('crate_wood', .8)),
             walls=(('pegboard', 2), ('fuse_box', .8), ('valve_pipe', .6), ('sign_plate', .6), ('wall_clock', .4), ('window', .6)), must=('shutter',)),
    server=T(words='server room|data centre|data center|control room|security room|cctv room|monitoring|dispatch|mission control|ships bridge|command bridge|bridge of the ship|cockpit inside|control centre|control center',
             wall='panel', wall_colour=('#8F9AA3', '#9CA3A8', '#7F8B94'), floor='tiles', ambient=.5, ceil=('tube',),
             pool=(('server_rack', 3), ('control_desk', 2), ('office_chair', 1.5), ('computer', 1), ('filing_cabinet', .5), ('fan', .5)),
             walls=(('screen_wall', 2), ('wall_clock', .5), ('sign_plate', .6), ('keypad', .6), ('big_switch', .6), ('map_wall', .4)), must=('door',)),
    sports_hall=T(words='sports hall|school gym|gymnasium|basketball court|basketball hoops|bleachers|scoreboard|climbing rope|wall bars|school sports',
                  wall='brick', wall_colour=('#D6CBB8', '#C9C9C0'), floor='wood', ambient=.85, ceil=('tube',),
                  pool=(('bleachers', 1.5), ('bench_in', 1), ('cart', .5)), walls=(('basketball_hoop', 2), ('wall_clock', .5), ('exit_sign', .6)),
                  must=('door',), fill=.45, signs=('GYM', 'NO OUTDOOR SHOES')),
    gym=T(words='gym|fitness|sports hall|locker room|changing room|boxing|dojo',
          wall='brick', wall_colour=('#C9C2B5', '#B9C2C9'), floor='wood', ambient=.85, ceil=('tube',),
          pool=(('gym_treadmill', 2), ('dumbbells', 1.5), ('punching_bag', 1.2), ('bench_in', 1), ('lockers', 1), ('water_fountain', .5)),
          walls=(('mirror', 1.5), ('poster', 1), ('wall_clock', .8), ('window', .6)), must=('door',)),
    library=T(words='library|archive|records room|reading room|bookshop',
              wall='wood', wall_colour=('#B08A62', '#A07A58'), floor='wood', ambient=.7, ceil=('bulb',),
              pool=(('bookshelf', 4), ('table', 1), ('chair', 1.5), ('floor_lamp', .8), ('globe', .6), ('desk', .6), ('plant', .5), ('filing_cabinet', .5)),
              walls=(('picture', 1), ('wall_clock', .6), ('map_wall', .6), ('curtain_window', .8)), must=('door',)),
    cinema=T(words='cinema|movie theater|movie theatre|screening room',
             wall='panel', wall_colour=('#5A3D45', '#4A3B50'), floor='carpet', ambient=.42, ceil=('bulb',),
             pool=(('cinema_seats', 4), ('trash_can', .4)), walls=(('projector_screen', 1), ('exit_sign', 1)), must=('door',)),
    theatre_stage=T(words='stage|school stage|theatre stage|theater stage|on stage|school play|school hall|assembly hall|concert hall|theatre|theater|auditorium|show',
                    wall='panel', wall_colour=('#3A2E38', '#2E2A36'), floor='wood', ambient=.6, ceil=('bulb',),
                    pool=(('spotlight', 1.5), ('cinema_seats', .6), ('chair', .3)), walls=(('picture', .05),),
                    must=('stage_curtain', 'spotlight', 'spotlight'), fill=.5),
    backstage=T(words='backstage|back stage|wings|dressing room|green room|behind the stage',
                wall='brick', wall_colour=('#6F6460', '#5E5A58'), floor='concrete', ambient=.55, ceil=('bulb',),
                pool=(('clothes_rack', 2), ('crate_wood', 1.2), ('mirror', 1), ('ladder', .6), ('cardboard_box', 1), ('spotlight', .5)),
                walls=(('poster', .6), ('picture', .3)), must=('fuse_box', 'clothes_rack', 'door'), fill=.8),
    judges_tent=T(words="judges' tent|judges tent|judging tent|judges' table|judges table|marquee|festival tent|prize tent|show tent|prize giving|prize-giving",
                  out=True, ground='grass', sky='day', far='hills', ambient=1.,
                  pool=(('chair', .6), ('bush', .8), ('fence', .4)), must=('marquee', 'mic_stand'), fill=.5),
    fair_hall=T(words='science fair|school fair|fair hall|exhibition|expo|trade show|craft fair|project tables|exhibition hall|show hall|open day',
                wall='plain', wall_colour=('#E3E0D6', '#DCE3E6'), floor='wood', ambient=.95, ceil=('tube',),
                pool=(('project_table', 4), ('plant', .5), ('trash_can', .3), ('chair', .4)),
                walls=(('notice_board', 1), ('poster', .8), ('wall_clock', .3)), must=('project_table', 'project_table', 'project_table', 'door'), fill=.85),
    stairwell=T(words='stairwell|stair well|staircase|stairs|fire stairs|fire escape stairs|emergency stairs|the stairs',
                wall='concrete', wall_colour=('#BDB8AE', '#B5B9BC'), floor='concrete', ambient=.7, ceil=('tube',),
                pool=(('extinguisher', .5), ('trash_can', .2)), walls=(('exit_sign', .6),), must=('stairs_flight', 'door'), fill=.3),
    office_lobby=T(words='office lobby|building lobby|tower lobby|foyer|entrance hall|reception lobby|lobby of the building|lift lobby|ground floor lobby',
                   wall='plain', wall_colour=('#DCE3E6', '#E3E0D6'), floor='tiles', ambient=.95, ceil=('tube',),
                   pool=(('plant', 1.5), ('bench_in', .8), ('trash_can', .3)), walls=(('picture', .5),),
                   must=('elevator', 'elevator', 'service_counter', 'plant'), fill=.55),
    car_deck=T(words='car deck|vehicle deck|ferry deck|deck of the ferry|car hold|inside the ferry',
               wall='panel', wall_colour=('#B5B9BC', '#A9AEB2'), floor='concrete', ambient=.7, ceil=('tube',),
               pool=(('car', 3), ('cone', .4)), walls=(('exit_sign', .5),), must=('car', 'car', 'door'), fill=.8),
    ice_rink=T(words='ice rink|skating rink|ice arena|rink|skating|hockey rink|ice hockey',
               wall='panel', wall_colour=('#C9D3DC', '#D7DEE4'), floor='ice', ambient=.95, ceil=('tube',),
               pool=(('rink_boards', 4),), walls=(('scoreboard', .3),), must=('rink_boards', 'rink_boards', 'rink_boards', 'rink_boards'), fill=1.),
    changing_room=T(words='changing room|locker room|dressing room at the rink|changing rooms|cloakroom|locker',
                    wall='tiles', wall_colour=('#DCE3E6', '#E3E0D6'), floor='tiles', ambient=.9, ceil=('tube',),
                    pool=(('lockers', 3), ('bench_in', 2), ('trash_can', .3)), walls=(('notice_board', .4), ('mirror', .3)),
                    must=('lockers', 'bench_in', 'lockers', 'door'), fill=.9),
    laundromat=T(words='laundromat|laundry|launderette|laundry room|wash house',
                 wall='tiles', wall_colour=('#D8E2E4', '#E4E0D0'), floor='tiles', ambient=.85, ceil=('tube',),
                 pool=(('washing_machine', 5), ('bench_in', 1), ('basket', 1), ('trash_can', .5), ('vending', .5)), walls=(('notice_board', 1), ('wall_clock', .8), ('sign_plate', .5)),
                 must=('double_door',)),
    bus=T(words='bus interior|inside the bus|on the bus|bus|coach|tram|train carriage|train car|subway car|metro|train|carriage|back seat|back seats|bus seats|school bus|bus aisle',
          wall='panel', wall_colour=('#C9CDD0', '#D3CDC0'), floor='lino', ambient=.85, ceil=('tube',),
          pool=(('bus_seats', 4), ('grab_pole', 2)), walls=(('label_sign', .5),), must=(), signs=('NEXT STOP', 'EXIT'), window_band=True),
    plane=T(words='plane|airplane|aeroplane|cabin|flight|aircraft|jet',
            wall='panel', wall_colour=('#E4E2DC', '#DCDCD6'), floor='carpet', ambient=.85, ceil=(),
            pool=(('plane_seats', 5),), walls=(('porthole', 4), ('overhead_bin', 3)), must=()),
    attic=T(words='attic|loft|roof space|garret',
            wall='wood', wall_colour=('#A68A68', '#9C8264'), floor='wood', ambient=.45, ceil=('bulb',),
            pool=(('cardboard_box', 3), ('crate_wood', 1.5), ('luggage', 1), ('rug', .5), ('armchair', .5), ('lantern', .6), ('sack', .8), ('mirror', .5)),
            walls=(('window', 1), ('picture', .5)), must=('door',)),
    # outdoors
    street=T(words='street|road|sidewalk|pavement|city|town|downtown|avenue|crossing|intersection|alley|square|plaza|neighbourhood|neighborhood|outside the|motel|roadside motel',
             out=True, ground='road', sky='day', far='city', ambient=1.,
             pool=(('building', 3), ('shopfront', 2), ('street_lamp', 1.5), ('tree', 1), ('car', 1.5), ('bench', .8), ('bus_stop', .6), ('hydrant', .8), ('traffic_light', .6),
                   ('trash_can', .6), ('mailbox', .4), ('phone_booth', .3), ('cone', .4)), must=()),
    bridge=T(words='bridge|bridge deck|bridge entrance|overpass|viaduct|toll gate|toll booth|checkpoint|border crossing|barrier gate|level crossing',
             out=True, ground='road', sky='dusk', far='sea', ambient=1.,
             pool=(('street_lamp', 2.5), ('fence', 2), ('barrier', 1.5), ('cone', 1), ('signpost', 1), ('car', .8), ('truck', .5), ('trash_can', .3)), must=()),
    suburb=T(words='street of houses|row of houses|houses|front doors|suburban street|your street|our street|quiet street|front gardens|front garden|driveway|porch|front porch|front yard|front door|doorstep|suburban|suburb|cul-de-sac|customer house|house front|front of the house',
             out=True, ground='road', sky='night', far='city', ambient=1.,
             pool=(('house', 3), ('tree', 1.5), ('bush', 1.5), ('car', 1.2), ('mailbox', 1), ('street_lamp', 1), ('fence', 1), ('trash_can', .5)), must=()),
    parking=T(words='parking lot|car park|parking|garage forecourt|drive-?through',
              out=True, ground='road', sky='day', far='city', ambient=1.,
              pool=(('car', 3), ('street_lamp', 1.5), ('gas_pump', 1.2), ('shopfront', 1), ('cone', 1), ('barrier', 1), ('trash_can', .6), ('truck', .6)), must=()),
    park=T(words='kite hill|grassy hill|hill in a park|the hill|kite festival|park bank|pond bank|lake bank|bank of the pond|river bank|riverbank|lakeside|lake shore|pond side|snowy park|park|garden|playground|backyard|back yard|yard|lawn|courtyard|picnic',
           out=True, ground='grass', sky='day', far='hills', ambient=1.,
           pool=(('tree', 3), ('bush', 2), ('bench', 1.5), ('street_lamp', .35), ('fence', 1), ('trash_can', .5), ('rock', .5)), must=()),
    # 30 Nov (owner's reference frames): a fairground at night, its big wheel and carousel turning behind the people
    # (stickman_fx ferris_wheel / carousel / string_lights are added to its wide shots by the studio)
    funfair=T(words='county fair|fairground|funfair|fun fair|fair field|show ground|showground|carnival|amusement park|theme park|ferris wheel|carousel|merry-go-round|big wheel|midway|fair rides',
              out=True, ground='road', sky='dusk', far='city', ambient=1.,
              pool=(('marquee', 2), ('tent', 1.2), ('street_lamp', 1.2), ('bench', 1), ('fence', 1), ('trash_can', .6), ('signpost', .5)), must=(),
              signs=('CORN DOGS', 'TICKETS', 'RIDES', 'EXIT')),
    forest=T(words='forest|woods|woodland|jungle|trail|path through|clearing|wilderness|camp|campsite|camping|lake shore|riverbank|river',
             out=True, ground='dirt', sky='day', far='mountains', ambient=1.,
             pool=(('pine', 3), ('tree', 2), ('bush', 1.5), ('rock', 1.2), ('log', 1), ('tent', .7), ('campfire', .6), ('signpost', .5)), must=()),
    airport=T(words='airport|terminal|departure hall|departures|arrivals hall|check-in|check in desks|gate 1|gate 2|gate 3|gate 4|gate 5|gate 6|gate 7|gate 8|gate 9|boarding gate|departure gate|duty free|baggage claim',
              wall='panel', wall_colour=('#D9DDE0', '#CFD5D9'), floor='tiles', ambient=.85, ceil=('tube',),
              pool=(('cinema_seats', 2.5), ('luggage', 1.5), ('bench_in', .8), ('plant', .8), ('desk', .8), ('trash_can', .4)),
              walls=(('departure_board', 2), ('window', 1.5), ('label_sign', 1), ('wall_clock', .5)), must=('double_door',), signs=('GATE 12', 'DEPARTURES', 'BAGGAGE')),
    tarmac=T(words='runway|tarmac|apron|airfield|landing strip|airstrip',
             out=True, ground='road', sky='night', far=None, ambient=1., fill=.25,
             pool=(('street_lamp', 1), ('cart', .6)), must=('airliner',)),
    gas_station=T(words='gas station|petrol station|service station|filling station|forecourt|fuel pumps|gas pumps|truck stop',
                  out=True, ground='road', sky='night', far=None, ambient=1., fill=.75,
                  pool=(('car', 1.2), ('street_lamp', 1), ('signpost', .3), ('tire_stack', .4), ('trash_can', .4)), must=('gas_pump', 'gas_pump', 'gas_pump', 'shopfront')),
    lighthouse_room=T(words='lamp room|lantern room|inside the lighthouse|lighthouse room|keeper room|keeper\'s room|watch room',
                      wall='plain', wall_colour=('#E8E1D2', '#DED6C4'), floor='wood', ambient=.7, ceil=('bulb',),
                      pool=(('chair', 1), ('lantern', 1), ('crate_wood', .6), ('ladder', .8)), walls=(('window', 3), ('wall_clock', .6)), must=('lighthouse_lens', 'door'), fill=.55),
    rock_coast=T(words='lighthouse rock|rocky point|headland|cliff top lighthouse|lighthouse',
                 out=True, ground='sand', sky='night', far='sea', ambient=1., fill=.2,
                 pool=(('rock', 2), ('signpost', .2)), must=('lighthouse',)),
    harbour=T(words='harbour|harbor|quay|quayside|pier|marina|fishing port|wharf|jetty|boat yard|boatyard|moorings',
              out=True, ground='deck', sky='day', far='sea', ambient=1., fill=.55,
              pool=(('boat', 2.5), ('crate_wood', 1.5), ('oil_drum', 1), ('street_lamp', .8), ('cart', .3)), must=()),
    causeway=T(words='causeway|tidal road|tide road|sandbar|sand bar|mudflat|mudflats|tidal flats|tidal crossing',
               out=True, ground='road', below='sand', sky='day', far='sea', ambient=1., fill=.2,
               pool=(('rock', 2), ('signpost', .5)), must=('signpost',)),
    school_yard=T(words='school gate|school gates|schoolyard|school yard|playground|outside the school|school car park|school entrance|front of the school|school bus stop',
                  out=True, ground='road', sky='day', far='city', ambient=1., fill=.35,
                  pool=(('tree', 1), ('fence', 1.5), ('street_lamp', .8), ('bench', .6), ('car', .6), ('trash_can', .4)),
                  must=('school_building', 'school_bus')),
    lake=T(words='frozen pond|frozen lake|lake|pond|reservoir|loch|on the water|open water|middle of the lake|across the lake|river crossing|the river|lagoon',
           out=True, ground='water', sky='day', far='hills', ambient=1., fill=.05,
           pool=(('rock', .3),), must=()),
    # 30 Nov toy boat: the pond's launch steps and its footbridge were drawn as open water, the hero standing in a big
    # rowing boat in every shot; the edge of the water is stood on, and a footbridge is a wooden deck with rails
    pond_edge=T(words="launch steps|pond steps|stone steps|boat launch|launch ramp|slipway|far landing|stone landing|pond landing|pond edge|pond's edge|water's edge|edge of the pond|edge of the lake|pond side|lakeside steps|boating pond|model boat pond",
                out=True, ground='shore', sky='day', far='sea', ambient=1., fill=.3,
                pool=(('rock', 1), ('bench', .8), ('signpost', .6), ('fence', .6), ('tree', .8), ('bush', .6), ('trash_can', .3)), must=()),
    footbridge=T(words='footbridge|foot bridge|wooden bridge|little bridge|small bridge|plank bridge|boardwalk|rope bridge',
                 out=True, ground='deck', sky='day', far='sea', ambient=1., fill=.3,
                 pool=(('fence', 3), ('street_lamp', .6), ('bench', .5), ('signpost', .5), ('tree', .6)), must=('fence',)),
    station_platform=T(words='platform|train station|railway station|station platform|the station|underground station|metro station|subway platform|platform 1|platform 2|platform 3|platform 4|platform 5|platform 6',
                       out=True, ground='platform', sky='day', far='city', ambient=1., fill=.3,
                       pool=(('bench', 1), ('trash_can', .5), ('street_lamp', .8), ('signpost', .3)), must=('train_car', 'departure_board')),
    sports_field=T(words='running track|race track|athletics track|sports day|sports field|playing field|football pitch|stadium|the track|finish line|start line|relay race',
                   out=True, ground='track', sky='day', far='hills', ambient=1., fill=.35,
                   pool=(('bleachers', 2), ('cone', .8), ('signpost', .3), ('tree', .4)), must=('bleachers', 'bleachers')),
    first_aid=T(words='first aid tent|first aid|medical tent|first-aid',
                out=True, ground='grass', sky='day', far='hills', ambient=1., fill=.3,
                pool=(('bench', 1), ('tree', .5)), must=('tent', 'bench')),
    ferry_port=T(words='ferry port|ferry terminal|ferry dock|ferry queue|loading ramp|ferry ramp|the ferry|harbour ramp',
                 out=True, ground='road', below=None, sky='day', far='sea', ambient=1., fill=.3,
                 pool=(('car', 2), ('street_lamp', .8), ('barrier', .5), ('cone', .5)), must=('ferry', 'car', 'car')),
    coast_road=T(words='coast road|coastal road|cliff road|seaside road|road along the sea|clifftop road|sea road',
                 out=True, ground='road', sky='day', far='sea', ambient=1., fill=.25,
                 pool=(('rock', 1), ('signpost', .6), ('street_lamp', .6), ('fence', .6)), must=()),
    corn_maze=T(words='corn maze|maize maze|maze|cornfield|corn field|maize field|labyrinth',
                out=True, ground='dirt', sky='day', far=None, ambient=1., fill=1.,
                pool=(('corn_wall', 4),), must=('corn_wall', 'corn_wall', 'corn_wall')),
    beach=T(words='beach|seaside|coast|shore|island|sea front|seafront',
            out=True, ground='sand', sky='day', far='sea', ambient=1.,
            pool=(('palm', 2), ('umbrella', 1.5), ('rock', 1), ('boat', 1), ('lifeguard', .7), ('bench', .5), ('signpost', .4)), must=()),
    farm=T(words='cow field|cows|cattle|grazing|farmhouse|landing field|green field|farm|farmyard|farm yard|island field|grassy field|sheep field|sheep|flock|lambs|field|meadow|countryside|village|ranch|orchard|pasture|barnyard|vegetable patch|vegetable garden|vegetable plot|garden|allotment|crop field|crops|paddock|goat pen|chicken coop|pig pen|allotment|allotments|vegetable plots|plots',
           out=True, ground='grass', sky='day', far='hills', ambient=1.,
           pool=(('barn', 1.2), ('hay', 2), ('fence', 2), ('tree', 1.5), ('tractor', .8), ('well', .5), ('house', .8), ('bush', 1)), must=()),
    mountain=T(words='mountain road|mountain pass|the pass|hairpin|mountain|mountains|peak|summit|ski|snow|snowy|cliff|glacier|valley|hill top|hilltop|shelter outside',
               out=True, ground='snow', sky='day', far='mountains', ambient=1.,
               pool=(('pine', 3), ('rock', 2), ('signpost', .8), ('snowman', .3), ('log', .5), ('house', .5), ('tent', .5)), must=(), snow=True),
    chairlift=T(words='chairlift|chair lift|ski lift|lift chair|hanging chair|chair dangling|cable car|gondola|ropeway|aerial tram|suspended|dangling|lift cable',
                out=True, ground='air', sky='night', far='mountains', ambient=1., fill=.2,
                pool=(('lift_chair', 1),), must=('lift_pylon', 'lift_chair', 'lift_pylon'), snow=True),
    canyon=T(words='canyon|gorge|ravine|slot canyon|canyon walls|red walls|narrow canyon|canyon floor',
             out=True, ground='sand', sky='day', far='canyon', ambient=1., fill=.25,
             pool=(('rock', 2), ('dry_shrub', 1), ('cactus', .4)), must=('rock',)),
    desert=T(words='desert trail|red rocks|mesa|dry riverbed|sand dunes|desert|dunes|dune|sand dunes|sand sea|salt flat|salt flats|salt pan|wasteland|badlands|sahara|oasis|dry lake|lake bed|sandy plain',
             out=True, ground='sand', sky='day', far='dunes', ambient=1., fill=.35,
             pool=(('rock', 2), ('dry_shrub', 1.5), ('cactus', 1.2)), must=()),
    balloon=T(words='hot air balloon|hot-air balloon|balloon basket|balloon|wicker basket|balloon ride|basket of the balloon|silk canopy|canopy|envelope|burner|gondola basket',
              out=True, ground='air', below='sand', sky='day', far=None, ambient=1., fill=0.,
              pool=(), must=('balloon_basket',)),
    rooftop=T(words='roof|rooftop|roof top|terrace|balcony|deck|helipad',
              out=True, ground='deck', sky='dusk', far='city', ambient=1.,
              pool=(('oil_drum', 1), ('vent', 0), ('fence', 1.5), ('generator', 1), ('plant', 1), ('cardboard_box', .6), ('bench', .6), ('street_lamp', .4)), must=('door',)),
    # 29 Nov cat: "A steep tiled house roof with a chimney" was a flat city roof with a fireplace and generators
    house_roof=T(words='roof|house roof|tiled roof|roof tiles|steep roof|slate roof|on the roof|top of the house|chimney|gutter',
                 out=True, ground='roof_tiles', sky='day', far='hills', ambient=1.,
                 pool=(('aerial', .3), ('plant', .01)), must=('chimney_stack', 'aerial'), fill=.05),
)

ORDER = list(TEMPLATES)
PEOPLE = re.compile(r"\b(man|woman|men|women|guy|girl|boy|kid|child|children|people|person|crowd|zombies?|dog|cat|bird|you|he|she|they)\b", re.I)
WORD = re.compile(r"[a-z][a-z'-]+")


def _norm(text):
    return ' ' + ' '.join(WORD.findall(str(text or '').lower())) + ' '


# words that name many kinds of place: "Sorting Hall" is a sorting room, not a corridor; "Storage Room" is a storeroom
WEAK = {'hall', 'room', 'store', 'stores', 'home', 'house', 'flat', 'bar', 'study', 'deck', 'roof', 'field', 'cabin', 'bridge', 'square', 'ward', 'er',
        'lift', 'camp', 'trail', 'park', 'city', 'town', 'mail', 'letters', 'sorting', 'shop', 'lesson', 'teacher', 'doctor', 'river', 'snow', 'jet',
        'flight', 'train', 'dock', 'stock', 'school', 'research', 'monitoring', 'outside the', 'shelter', 'yard', 'village', 'path through'}
# what a place looks out on is not the place ("a glass counter looking out onto an empty street" is indoors)
# 28 Nov: "Rows of dark soil and leafy greens under the moonlight. A small wooden shed stands nearby." was drawn as a
# garage with a car: what stands nearby, in the distance or beyond is not the place itself
NEAR_CLAUSE = re.compile(r"[^.;]*\b(?:nearby|near by|in the distance|far off|far away|beyond|across the|on the horizon|next door|down the (?:road|hill|path))\b[^.;]*", re.I)
VIEW_CLAUSE = re.compile(r"\b(?:windows? (?:over|above|facing|toward|towards|to)|looking|looks|look|opens?|opening|view|views|faces|facing|overlooking|onto|on to|out to|out at|out over|through (?:a|the|its|big|large|tall|wide)?\s*"
                         r"(?:window|windows|glass|door|doors|bay door|gap|shutter))\b[^.;]*", re.I)


def _score(tpl, head, text, ctx=''):
    s = 0.
    for w in tpl['words'].split('|'):
        w = w.strip()
        if not w:
            continue
        pat = r'(?<![a-z])' + w.replace(' ', r'\s+') + r'(?![a-z])'
        weak = w in WEAK
        if re.search(pat, head):
            s += (1.2 if weak else 3.) + .5 * len(w.split())
        elif re.search(pat, text):
            s += (.5 if weak else 1.) + .3 * len(w.split())
        elif ctx and not weak and re.search(pat, ctx):
            s += .6 + .2 * len(w.split())
    return s


AMBIGUOUS_LAST = {'gym', 'lobby', 'flat', 'room', 'hall', 'home', 'house', 'field', 'road', 'gate', 'lane', 'path', 'track', 'trail', 'street', 'bar', 'deck', 'study', 'store', 'stores', 'park', 'square', 'yard', 'desk',
                  'office', 'wing', 'block', 'station', 'centre', 'center', 'point', 'side', 'end', 'zone', 'site', 'area'}
LANDING = re.compile(r"\blanding (?:site|zone|strip|spot|area|field|pad|place|point)\b")


HEAD_CUT = re.compile(r"\s(?:at|of|by|near|beside|behind|on|in|across|over|under|outside|inside|next to|off|above|below)\s")


def name_head(place):
    """The words of a place's name that say what it IS, before any "at/of/behind ...": "Footbridge at the end of the pond"
    is a footbridge (30 Nov: drawn as the pond), "Path behind the workshop" a path."""
    name = ' ' + ' '.join(WORD.findall(str(place.get('name') or place.get('id', '').replace('_', ' ')).lower())) + ' '
    return HEAD_CUT.split(name, 1)[0].split() or name.split()


def match(place, context=''):
    """(template key, score) for a story place {id, name, look}; (None, 0) when no template fits. `context` (the story's
    title and premise) breaks ties and names the world when the place itself says little ("The Front Counter" of a post
    office)."""
    look = NEAR_CLAUSE.sub(' ', VIEW_CLAUSE.sub(' ', str(place.get('look', ''))))
    # a landing site, zone or strip is where something comes down, not the landing of a staircase (28 Nov: "The Salt
    # Flat", id the_landing_site, became a house hallway)
    landing = lambda x: LANDING.sub(' ', x)
    text = landing(_norm(f"{place.get('name', '')} {place.get('id', '').replace('_', ' ')} {look}"))
    head = landing(_norm(f"{place.get('name', '')} {place.get('id', '').replace('_', ' ')}"))
    ctx = _norm(VIEW_CLAUSE.sub(' ', context)) if context else ''
    best, score = None, 0.
    # the last word of the name is what the place IS: "The Library Roof" is a roof, "Mrs. Ortiz's Bakery" a bakery
    # (28 Nov: both were drawn as the library)
    last = (name_head(place) or [''])[-1]
    for key, tpl in TEMPLATES.items():
        s = _score(tpl, head, text, ctx)
        if ctx and _score(tpl, head, text) == 0:
            s *= .5     # 29 Nov balloon: the story's world alone (a balloon ride) took "The Cow Field" up into the air
        if last and last not in AMBIGUOUS_LAST and last in [w.strip() for w in tpl['words'].split('|')]:
            s += 2.5
        if any(' ' in w and re.search(r'(?<![a-z])' + w.strip().replace(' ', r'\s+') + r'(?![a-z])', head) for w in tpl['words'].split('|')):
            s += 1.        # 29 Nov: "The Gas Station" tied with parking; the whole name said in two words wins
        if s > score:
            best, score = key, s
    return (best, score) if score >= 1 else (None, 0.)


def world_of(context):
    """The indoor template a whole story happens in ("inside a post office that is about to be sealed"), or None."""
    ctx = _norm(VIEW_CLAUSE.sub(' ', str(context or '')))
    best, score = None, 0.
    for key, tpl in TEMPLATES.items():
        if tpl.get('out'):
            continue
        s = _score(tpl, '', ctx)
        if s > score:
            best, score = key, s
    return best if score >= 1 else None


NAME_INDEX = None


def name_index():
    """'vending machine' -> 'vending', longest names first so 'fire extinguisher' wins over 'fire'."""
    global NAME_INDEX
    if NAME_INDEX is None:
        pairs = []
        for kind in kit.all_kinds():
            for n in kit.names_of(kind):
                pairs.append((n.lower().strip(), kind))
        pairs.sort(key=lambda p: -len(p[0]))
        NAME_INDEX = pairs
    return NAME_INDEX


def reset_index():
    global NAME_INDEX
    NAME_INDEX = None


def kinds_in(text, out=False):
    """The kit items a text names, in order, each once (an indoor place never gets a tree because a sentence says 'tree')."""
    # "Gate 12", "Platform 4", "Door 3": a numbered place, not a road gate (28 Nov: the tarmac got a steel barrier)
    t = re.sub(r'(?<![a-z])(gate|platform|door|exit|bay|dock|stand)s?\s+\d+[a-z]?(?![a-z0-9])', ' ', str(text or ''), flags=re.I)
    # a comparison names nothing that is there: "a greenhouse the size of a bus shelter" has no bus (28 Nov)
    t = _norm(re.sub(r"\b(?:the size of|as (?:big|small|tall|wide|long|heavy|loud) as|bigger than|smaller than|like) (?:an? |the )?(?:[a-z]+ ){0,2}[a-z]+\b", ' ', t, flags=re.I))
    found = []
    for name, kind in name_index():
        sp = kit.item(kind) or {}
        if sp.get('out') and not out:
            continue
        if out and sp.get('door') and kind != 'shutter':
            continue        # open air has no free-standing door (27 Nov, owner: [request]); a gate is a road_gate
        if name and re.search(r'(?<![a-z])' + re.escape(name) + r's?(?![a-z])', t):
            t = re.sub(r'(?<![a-z])' + re.escape(name) + r's?(?![a-z])', ' ', t)
            if kind not in found:
                found.append(kind)
    return found


GENERIC = {'path', 'route', 'darkness', 'room', 'place', 'area', 'space', 'floor', 'wall', 'walls', 'ceiling', 'corner', 'side', 'end', 'middle', 'front', 'back', 'top', 'bottom', 'way',
           'light', 'lights', 'darkness', 'dark', 'air', 'noise', 'sound', 'smell', 'water', 'time', 'thing', 'things', 'stuff', 'part', 'row', 'rows', 'line',
           'edge', 'inside', 'outside', 'view', 'building', 'store', 'shop', 'kitchen', 'office', 'house', 'home', 'hall', 'city', 'town', 'street', 'world',
           'night', 'day', 'morning', 'evening', 'minute', 'minutes', 'hour', 'hours', 'second', 'seconds', 'step', 'steps', 'plan', 'idea', 'problem', 'answer',
           'hand', 'hands', 'head', 'face', 'eyes', 'feet', 'legs', 'arm', 'arms', 'voice', 'breath', 'heart', 'shift', 'job', 'work', 'team', 'staff', 'manager',
           'customer', 'customers', 'people', 'person', 'crowd', 'everyone', 'nobody', 'someone', 'number', 'numbers', 'list', 'price', 'money', 'cash', 'coins'}


ADJ = {'dull', 'massive', 'loading', 'giant', 'tiny', 'soft', 'hard', 'grand', 'little', 'quiet', 'quieter', 'louder', 'closed', 'open', 'opened', 'locked', 'frozen', 'freezing', 'warmer', 'colder',
       'safe', 'scared', 'tired', 'happy', 'sad', 'calm', 'strong', 'weak', 'fresh', 'extra', 'enough', 'several', 'many', 'few', 'every', 'each', 'some',
       'heavy', 'light', 'long', 'short', 'big', 'small', 'large', 'huge', 'tiny', 'old', 'new', 'cold', 'hot', 'warm', 'wet', 'dry', 'dark', 'bright',
       'white', 'black', 'red', 'blue', 'green', 'yellow', 'grey', 'gray', 'orange', 'brown', 'silver', 'metal', 'steel', 'iron', 'plastic', 'wooden', 'wood',
       'glass', 'rubber', 'thick', 'thin', 'tall', 'low', 'high', 'narrow', 'wide', 'empty', 'full', 'broken', 'loose', 'tight', 'industrial', 'hydraulic',
       'electric', 'main', 'spare', 'last', 'first', 'next', 'other', 'same', 'only', 'whole', 'entire', 'single', 'double', 'side', 'front', 'back', 'top',
       'inner', 'outer', 'polished', 'rusty', 'dusty', 'dirty', 'clean', 'shiny', 'sticky', 'flat', 'round', 'square', 'emergency', 'automatic', 'manual'}
MATERIAL = {'metal', 'steel', 'iron', 'plastic', 'wood', 'glass', 'rubber', 'concrete', 'paper', 'cardboard', 'water', 'oil', 'dust', 'smoke', 'ice', 'snow',
            'mud', 'sand', 'cold', 'heat', 'shadows', 'shadow', 'lockdown', 'power', 'signal', 'bead', 'drop', 'drops', 'joint', 'track', 'system', 'supplies',
            'parts', 'cables', 'cable', 'cord', 'wire', 'wires'}


STOP = {'instead', 'closer', 'steady', 'more', 'less', 'enough', 'face', 'meters', 'metres', 'feet', 'inches', 'hunger', 'thirst', 'layer', 'weight',
        'station', 'beam', 'breeze', 'handle', 'button', 'shelf', 'compartment', 'drip', 'mat',
        # amounts and surfaces are not things (26 Nov: ORBIT drew "pile", "volume", "linoleum")
        'pile', 'piles', 'volume', 'stack', 'stacks', 'heap', 'heaps', 'load', 'loads', 'amount', 'bunch', 'lot', 'lots', 'mountain', 'mass', 'flood',
        'linoleum', 'lino', 'carpet', 'tiles', 'tile', 'brick', 'bricks', 'plaster', 'paint', 'glow', 'gap', 'crack', 'corner', 'countdown', 'deadline',
        'chance', 'shipment', 'delivery', 'order', 'orders', 'batch', 'rest', 'half', 'dozen', 'hundred', 'hundreds', 'thousand', 'thousands'}
VERBY = {'sparks', 'smokes', 'rattles', 'jams', 'sticks', 'hisses', 'whirs', 'groans', 'squeaks', 'wobbles', 'tilts', 'sways', 'crashes', 'topples',
         'flashes', 'shines', 'smells', 'stinks', 'vibrates', 'thumps', 'bangs', 'pings', 'whistles', 'roars', 'squeak', 'squeaks', 'disappear',
         'disappears', 'become', 'becomes', 'flickers', 'flicker', 'dies', 'fails', 'breaks', 'falls', 'drops', 'slides', 'moves', 'opens', 'closes', 'shakes', 'buzzes', 'hums',
         'starts', 'stops', 'turns', 'rolls', 'spins', 'leaks', 'drips', 'creaks', 'clicks', 'beeps', 'glows', 'goes', 'comes', 'stays', 'lands'}
TAIL = {'arrive', 'arrives', 'arrived', 'location', 'because', 'most', 'show', 'shows', 'retreat', 'retreats', 'call', 'calls', 'upstairs', 'downstairs', 'upstair', 'downstair', 'again', 'now',
        'then', 'too', 'very', 'still', 'already', 'away', 'down', 'up', 'out', 'off', 'over', 'back', 'here', 'there', 'inside', 'outside', 'nearby',
        'today', 'tonight', 'quietly', 'slowly', 'quickly', 'finally', 'just', 'even', 'only', 'also', 'while', 'when', 'until', 'so', 'and', 'but'}
# weather, forces and readings are events or numbers, not things on a shelf
WEATHER = {'dawn', 'dusk', 'sunrise', 'sunset', 'process', 'progress', 'mixture', 'location', 'position', 'amount', 'level', 'wind', 'storm', 'hurricane', 'rain', 'thunder', 'lightning', 'gust', 'gale', 'flood', 'temperature', 'pressure', 'heat', 'cold', 'draft',
           'draught', 'supply', 'voice', 'call', 'cover', 'thermo', 'darkness', 'silence', 'noise', 'echo', 'warmth', 'chill', 'weather', 'blackout', 'outage',
           'leak', 'damage', 'danger', 'safety', 'panic', 'fear', 'calm', 'comfort', 'sleep', 'dream', 'story', 'song', 'game', 'rule', 'rules'}
PARTS = {'tip', 'handle', 'edge', 'end', 'top', 'side', 'lid', 'leg', 'base', 'front', 'back', 'bottom', 'corner', 'rest', 'part', 'piece', 'half',
         'row', 'pile', 'stack', 'box', 'bag', 'set', 'pair', 'load', 'crate', 'heap', 'bunch', 'roll', 'sheet', 'strip', 'beam', 'light', 'sound', 'smell'}


def singular(w):
    """boxes -> box, batteries -> battery, shelves -> shelf, glasses -> glass (26 Nov: "boxes" became "boxe")."""
    if len(w) <= 3 or w.endswith('ss') or not w.endswith('s') or w in ('upstairs', 'downstairs', 'series', 'news', 'species', 'always'):
        return w
    if w.endswith('ies') and len(w) > 4:
        return w[:-3] + 'y'
    if w.endswith('ves') and w[:-3] + 'f' in ('shelf', 'leaf', 'half', 'wolf', 'loaf', 'calf'):
        return w[:-3] + 'f'
    if re.search(r'(x|ch|sh|ss|z)es$', w):
        return w[:-2]
    return w[:-1]


def is_place_word(text):
    """'loading dock', 'storeroom', 'beach' name places, not things to draw."""
    t = _norm(text).strip()
    for tpl in TEMPLATES.values():
        for w in tpl['words'].split('|'):
            if w.strip() and t == w.strip():
                return True
    return False


def unknown_nouns(texts, limit=6):
    """Concrete things a place's sentences name that the kit has no drawing for ("the popcorn machine", "a fish tank"):
    candidates for the local model to draw (it can still answer "not drawable"). Noun phrases come from
    stickman_views.phrases; adjectives and materials are not things."""
    import stickman_views as views
    seen, out = set(), []
    for text in texts:
        for phrase in views.phrases(text):
            bits = phrase.lower().split(' of ')
            first = re.findall(r"[a-z][a-z-]+", bits[0])
            if len(bits) > 1 and first and singular(first[-1]) in PARTS:
                bits = bits[1:]            # "the tip of the steel crowbar" is a crowbar; "a crate of heavy books" is books
            words = [w for w in re.findall(r"[a-z][a-z-]+", bits[0])]
            for i, w in enumerate(words[1:], 1):      # "the popcorn machine sparks": the verb is not part of the thing
                if w in VERBY or views.EVENT.fullmatch(w):
                    words = words[:i]
                    break
            while words and words[0] in ADJ:
                words = words[1:]
            # 26 Nov evening: "wind because", "thermometer show", "nursery upstair", "covers most" — the words around a thing
            words = [w for w in words if w not in TAIL and not is_place_word(w)]
            while words and (words[-1] in VERBY or words[-1] in TAIL):
                words = words[:-1]
            if not words or any(singular(w) in WEATHER or PEOPLE.fullmatch(w) for w in words):
                continue
            head = singular(words[-1])
            if any(w in STOP or singular(w) in STOP for w in words):
                continue
            if len(head) < 3 or head in GENERIC or head in ADJ or head in MATERIAL or head + 's' in MATERIAL or PEOPLE.search(head):
                continue
            key = ' '.join(words[-2:-1] + [head]) if len(words) > 1 else head
            if kinds_in(key, out=True) or kinds_in(head, out=True) or is_place_word(key) or is_place_word(head):
                continue
            if key in seen:
                continue
            seen.add(key)
            out.append(key)
    return out[:limit]


WALL_REPEAT = ('picture', 'window', 'curtain_window', 'poster', 'notice_board')
SHOP_SHELVES = ('shelf_cans', 'shelf_bottles', 'shelf_boxes', 'shelf_jars', 'cooler_fridge')
SHOP_PLACES = ('supermarket', 'shop', 'storeroom', 'basement', 'dock', 'restaurant')
NUMBERS = dict(two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10, eleven=11, twelve=12, several=3, many=4, dozen=4, rows=4, row=3)
# what else a kind of place may look like (26 Nov, owner: the same background at most once a month)
WALL_ALTS = dict(home=('wallpaper', 'plain', 'wood', 'panel'), work=('plain', 'panel', 'tiles', 'brick'), industry=('brick', 'concrete', 'panel', 'plain'),
                 shop=('plain', 'tiles', 'wood', 'panel'), wet=('tiles', 'plain', 'panel'))
FLOOR_ALTS = dict(home=('wood', 'carpet', 'tiles'), work=('carpet', 'lino', 'tiles', 'wood'), industry=('concrete', 'lino'), shop=('tiles', 'wood', 'lino'),
                  wet=('tiles', 'lino'))
FAMILY = dict(living='home', bedroom='home', attic='home', hallway_home='home', library='home', restaurant='shop', supermarket='shop', shop='shop',
              cinema='shop', kitchen='wet', bathroom='wet', laundromat='wet', hospital='wet', lab='wet', storeroom='industry', basement='industry',
              garage='industry', hut='industry', dock='industry', server='work', office='work', classroom='work', corridor='work', elevator='work', gym='work',
              post_office='work', bus='work', plane='work')
HOMES = ('living', 'bedroom', 'kitchen', 'attic', 'bathroom')
BLOCKER_KINDS = ('door', 'double_door', 'shutter', 'elevator')


def _pick(pool, r, counts, avoid=None):
    cap = max(4, int(12 / max(1, len(pool))))
    # a room repeats its main things (racks, beds, seats), not its odd ones (26 Nov: three stoves in a row)
    lim = lambda w: cap if w >= 2.5 or len(pool) <= 2 else (2 if w >= 1.5 else 1)
    items = [(k, w) for k, w in pool if w > 0 and kit.item(k) and counts.get(k, 0) < lim(w) and (k != avoid or len(pool) == 1)]
    if not items:       # every kind is in: now the room may repeat things (still not the same one twice in a row)
        items = [(k, w) for k, w in pool if w > 0 and kit.item(k) and counts.get(k, 0) < cap and (k != avoid or len(pool) == 1)]
    if not items:
        return None
    total = sum(w for _, w in items)
    x = r.uniform(0, total)
    for k, w in items:
        x -= w
        if x <= 0:
            return k
    return items[-1][0]


SIGN_SAID = re.compile(r"\b(room|gate|platform|aisle|ward|floor|dock|bay|cabin|car|carriage|cell|block|wing|level|hall|lab|office|suite|locker|stall|row|section|zone|exit)\s+(\d{1,4}[A-Z]?|[A-Z])\b", re.I)


def story_signs(texts, limit=2):
    """The numbered places a story names ("Room 214", "Gate 12", "Aisle 7"), as sign texts for the walls of the set
    (28 Nov: the reference's door says 214 and its board DETENTION 3:00-3:40; ours showed random signs)."""
    out = []
    for text in texts:
        for m in SIGN_SAID.finditer(str(text or '')):
            sign = (m.group(1) + ' ' + m.group(2)).upper()
            if sign not in out:
                out.append(sign)
    return out[:limit]


def layout(place, tpl_key, named=(), absent=(), seed=1, width=None, learned=(), variant=None, story_signs=()):
    """The place as items with positions, in F units: {template, out, wall, floor, sky, far, ambient, width, items:[{id, kind,
    x, at, y?, w?, text?}]}. Named things stand near the middle (where the place's own picture looks), the rest fills the
    room from the template's pool; doors are spread so a wall never ends up without one."""
    tpl = TEMPLATES[tpl_key]
    r = random.Random(seed)
    out = bool(tpl.get('out'))
    width = float(width or (18 if out else 16))
    absent_words = set(w.lower() for w in absent)
    banned = {k for k in kit.all_kinds() if any(a in ' '.join(kit.names_of(k)).lower().split() for a in absent_words)}
    variant = variant or {}
    banned |= set(variant.get('drop') or ()) - set(tpl.get('must') or ())     # 29 Nov bakery: a variant dropped the kitchen's must stove
    floor_named = []
    wall_named = []
    musts = list(tpl.get('must') or ())
    named_doors = []
    if tpl_key in ('house_roof', 'rooftop', 'balloon', 'chairlift'):
        # 29 Nov cat: "a steep tiled house roof" stood a whole house on the roof, the hero at its door
        named = [k for k in named if k not in ('house', 'barn', 'building', 'shopfront', 'school_building', 'garden_shed', 'mall_shop', 'door')]
    if tpl.get('ground') == 'water':
        named = [k for k in named if k in ('rock', 'buoy', 'island')]      # 29 Nov lake: a bus, a well and a tent on the water
    if tpl_key == 'judges_tent':
        # 29 Nov kite: "a white tent with a table, a microphone and trophies" stood a green camping tent beside the marquee;
        # the marquee is the tent and carries the judges' table and the trophies under it
        named = [k for k in named if k not in ('tent', 'table', 'trophy', 'floor_lamp', 'lamp')]
        banned |= {'tent', 'floor_lamp', 'lamp', 'street_lamp'}
    if tpl_key in ('bus', 'plane'):
        # 29 Nov snow bus: "makes thirty kids sit down" stood four kitchen chairs between the bus seats
        named = [k for k in named if k not in ('chair', 'stool', 'bench_in', 'office_chair')]
    if tpl_key == 'office' and re.search(r'\b(boardroom|board room|meeting room|conference room)\b', _norm(f"{place.get('name', '')} {place.get('look', '')}")):
        # 29 Nov laptop: the boardroom was rows of desks; one long table with its chairs
        named = ['conference_table' if k in ('desk', 'table') else k for k in named] or ['conference_table']
        if 'conference_table' not in named:
            named.insert(0, 'conference_table')
        banned |= {'desk', 'computer', 'printer', 'filing_cabinet', 'office_chair', 'bookshelf', 'calendar', 'notice_board'}
        tpl = dict(tpl, fill=.4, pool=(('plant', 1), ('water_cooler', .2)), walls=(('window', 2), ('picture', .6), ('whiteboard', .5)))
    if tpl_key == 'forest' and not re.search(r'\b(camp\w*|tents?|campfire|fire pit|scouts?)\b', _norm(f"{place.get('name', '')} {place.get('look', '')}")):
        banned |= {'tent', 'campfire'}     # 29 Nov chickens: the dark edge of a wood had a campsite in it
    if out:
        named = [k for k in named if k not in ('bed', 'pot_pan', 'sofa', 'desk')]
        named = ['shopfront' if k == 'mall_shop' else k for k in named]     # 29 Nov: "shops" on a high street are shop fronts     # 29 Nov frost: "vegetable beds" drew bedroom beds in the garden
    if tpl_key == 'museum':
        # 29 Nov museum: shop display cases with coloured goods and a toy dinosaur in the dinosaur hall
        swap = dict(display_case='museum_case', dinosaur='dino_skeleton', shelf_boxes='museum_case')
        named = list(dict.fromkeys(swap.get(k, k) for k in named))
    if tpl_key == 'cinema':
        # 28 Nov: "two hundred seats ... staring at a white screen" drew kitchen chairs and a television in a waiting room
        swap = dict(chair='cinema_seats', bench_in='cinema_seats', stool='cinema_seats', tv='projector_screen', monitor='projector_screen', screen='projector_screen')
        named = list(dict.fromkeys(swap.get(k, k) for k in named))
    rural = tpl_key in ('farm', 'park', 'forest', 'suburb', 'mountain', 'beach', 'school_yard') or tpl_key.startswith('invented_')
    if rural and out:
        # 28 Nov orchard: "the pen gate" drew a steel road gate with hazard stripes; a gate in the country is in a fence
        named = ['fence' if k == 'road_gate' else k for k in named]
    for k in dict.fromkeys(list(named) + list(learned)):
        sp = kit.item(k)
        if not sp or k in banned or sp.get('at') == 'ceil':
            continue
        if k in SHOP_SHELVES and tpl_key not in SHOP_PLACES:
            continue        # 26 Nov: "a jar of milk powder" put a supermarket gondola in a nursery
        if sp.get('door') or k in BLOCKER_KINDS:
            if k not in musts and k not in named_doors:
                named_doors.append(k)       # 26 Nov: the story's "heavy iron shutters" were dropped for the template door
            continue
        if k in musts:
            continue
        if tpl_key in ('rooftop', 'balloon', 'chairlift', 'bridge') and k in ('boat', 'car', 'bus', 'tractor', 'truck', 'van', 'train', 'plane'):
            continue        # 28 Nov: "a boat flashes its light" put a sailboat on the hotel roof; what is down there is not up here
        if tpl.get('ground') == 'air' and not k.startswith(('lift_', 'balloon_')):
            continue        # 26 Nov: nothing stands in the air beside a chairlift seat ("The Hanging Chair" also put a kitchen chair there)
        (wall_named if sp.get('at') == 'wall' else floor_named).append(k)
    for k in named_doors:
        plain = [i for i, m in enumerate(musts) if m in ('door', 'double_door')]
        if plain:
            musts[plain[0]] = k
        else:
            musts.append(k)
    items = []
    # doors first: one a third in, one two thirds in (corridors), so every view of the room has a way out
    doors = [k for k in musts if k not in banned]
    door_x = []
    for i, k in enumerate(doors):
        sp = kit.item(k)
        x = width * ((i + 1) / (len(doors) + 1)) + r.uniform(-.8, .8) + (.9 if len(doors) == 1 else 0)
        items.append(dict(kind=k, x=round(x, 2), at='floor'))
        door_x.append((x - .15, x + sp['w'] + .15))
    # the named things in the middle third, then the pool around them
    order = []
    counts = {}
    look = _norm(place.get('look'))
    for k in floor_named:
        n = 1
        for name in kit.names_of(k):       # "twelve small beds": more than one, as many as fit (at most four)
            m = re.search(r'(?<![a-z])(' + '|'.join(NUMBERS) + r')\s+(?:[a-z]+\s+){0,2}' + re.escape(name.lower()) + r's?(?![a-z])', look)
            if m:
                n = max(n, min(4, NUMBERS[m.group(1)]))
        for _ in range(n):
            order.append((k, True))
        counts[k] = counts.get(k, 0) + n
    filler = []
    total = sum(kit.item(k)['w'] for k, _ in order)
    last = None
    while total < width * tpl.get('fill', 1.05):       # 26 Nov: the references' walls are full, ours had wide gaps
        k = _pick([(k, w) for k, w in tpl['pool'] if k not in banned], r, counts, avoid=last)
        if not k:
            break
        sp = kit.item(k)
        if sp.get('at') == 'wall':
            counts[k] = 9
            continue
        filler.append((k, False))
        counts[k] = counts.get(k, 0) + 1
        total += sp['w'] + .16
        last = k
    half = len(filler) // 2
    seq = filler[:half] + order + filler[half:]
    # walk along the floor, stepping over doors
    x = .3
    for k, is_named in seq:
        sp = kit.item(k)
        w = sp['w'] if 'w' in sp else 1.
        gap = r.uniform(.04, .28)
        for a, b in door_x:
            if x < b and x + w > a:
                x = b + .05
        if x + w > width - .2:
            if is_named:
                x = max(.3, width / 2 - w / 2)       # a named thing is never left out
            else:
                continue        # 29 Nov science fair: a break here dropped the volcano that came after the filler
        items.append(dict(kind=k, x=round(x, 2), at='floor', named=is_named))
        x += w + gap
    # wall things above the low furniture
    def free_at(x0, x1, y0):
        for it in items:
            sp = kit.item(it['kind'])
            if it.get('at') != 'floor' or sp is None:
                continue
            w = it.get('w', sp.get('w', 1.))
            h = sp.get('h', 1.)
            if it['x'] < x1 + .05 and it['x'] + w > x0 - .05 and h > y0 - .05:
                return False
        for it in items:
            if it.get('at') == 'wall':
                sp = kit.item(it['kind'])
                w = sp.get('w', .5)
                if it['x'] < x1 + .15 and it['x'] + w > x0 - .15:
                    return False
        return True

    wall_pool = [(k, w) for k, w in tpl.get('walls') or () if k not in banned]
    said_signs = [x for x in story_signs if x][:2] if not out else []
    wanted = list(wall_named) + ['label_sign'] * len(said_signs) + [None] * int(width / (1.7 if not out else 99))
    signs = list(tpl.get('signs') or ())
    r.shuffle(signs)
    signs += list(reversed(said_signs))        # popped first: the story's own signs go up before the template's
    used_signs = 0
    for k in wanted:
        # 29 Nov: with one or two wall kinds the filler hung nine EXIT signs or six fuse boxes; only pictures and windows repeat
        k = k or _pick([(a, w) for a, w in wall_pool if not counts.get(a) or (len(wall_pool) <= 2 and a in WALL_REPEAT and counts.get(a, 0) < 4)], r, counts)
        if not k:
            continue
        sp = kit.item(k)
        y = float(sp.get('y', 1.) or 1.)
        for attempt in range(25):
            x0 = r.uniform(.2, width - sp['w'] - .2) if k not in wall_named or attempt > 12 else r.uniform(width * .3, width * .7 - sp['w'])
            if free_at(x0, x0 + sp['w'], y):
                it = dict(kind=k, x=round(x0, 2), at='wall', y=y)
                if k == 'label_sign':
                    if not signs and used_signs >= 1:
                        break           # 28 Nov: a bus interior got five STAFF ONLY signs once its own two were used
                    it['text'] = signs.pop() if signs else 'STAFF ONLY'
                    used_signs += 1
                    it['hang'] = tpl_key == 'supermarket'
                    it['y'] = 1.75
                items.append(it)
                counts[k] = counts.get(k, 0) + 1
                break
        else:
            if k in wall_named:
                # 28 Nov: "You pull the curtains shut across the glass" in a lobby whose wall had no room left for the
                # curtained window: a thing the story names is never left out; unnamed filler in front of it makes room
                def in_way(it, x0, x1):
                    q = kit.item(it['kind']) or {}
                    w_ = it.get('w', q.get('w', 1.))
                    tall = it.get('at') == 'wall' or q.get('h', 1.) > y - .05
                    return it.get('at') in ('floor', 'wall') and tall and it['x'] < x1 + .05 and it['x'] + w_ > x0 - .05
                spots = sorted((width * i / 40 for i in range(1, 40) if width * i / 40 + sp['w'] < width - .2), key=lambda q: abs(q + sp['w'] / 2 - width / 2))
                for x0 in spots:
                    way = [it for it in items if in_way(it, x0, x0 + sp['w'])]
                    if all(not it.get('named') and not (kit.item(it['kind']) or {}).get('door') and it['kind'] not in musts for it in way):
                        items[:] = [it for it in items if it not in way]
                        items.append(dict(kind=k, x=round(x0, 2), at='wall', y=y))
                        counts[k] = counts.get(k, 0) + 1
                        break
    if tpl.get('window_band'):
        x = .6
        while x < width - 1:
            items.append(dict(kind='window', x=round(x, 2), at='wall', y=1.0, w=.9, h=.55))
            x += 1.6
    # ceiling
    for k in tpl.get('ceil') or ():
        if k == 'pipe':
            items.append(dict(kind='pipe', x=0, at='ceil', w=width))
        elif k in ('tube', 'bulb'):
            x = r.uniform(1., 2.)
            while x < width - 1:
                items.append(dict(kind=k, x=round(x, 2), at='ceil'))
                x += r.uniform(3.2, 4.4)
            break
    if out:
        # 29 Nov station: "a clock" hung a wall clock in the open sky; out of doors nothing hangs on a wall that is not there
        items = [it for it in items if it.get('at') != 'wall' or it['kind'] in ('label_sign', 'departure_board', 'scoreboard')]
    if tpl_key == 'station_platform':
        for it in items:
            if it['kind'] == 'departure_board':
                it['train'] = True
    for i, it in enumerate(items):
        it['id'] = f"{it['kind']}{i}"
    desc = dict(template=tpl_key, out=out, width=width, ambient=tpl.get('ambient', .8), wall=tpl.get('wall', 'plain'),
                wall_colour=r.choice(tpl['wall_colour']) if tpl.get('wall_colour') else None, floor=tpl.get('floor', 'tiles'),
                ground=tpl.get('ground'), below=tpl.get('below'), sky=tpl.get('sky'), far=tpl.get('far'), snow=bool(tpl.get('snow')), items=items, seed=seed)
    for k in ('wall', 'wall_colour', 'floor', 'ground', 'sky', 'far'):
        if variant.get(k):
            desc[k] = variant[k]
    look = _norm(place.get('look'))
    if out:
        if re.search(r'\b(night|midnight|dark|moon|stars)\b', look):
            desc['sky'] = 'night'
        elif re.search(r'\b(dusk|sunset|evening|dawn|sunrise)\b', look):
            desc['sky'] = 'dusk'
        if desc.get('ground') == 'water' and re.search(r'\b(frozen|ice|icy|iced over)\b', look):
            desc['ground'] = 'ice'        # 29 Nov: a frozen pond is walked on, not rowed on
            desc['snow'] = True
        elif re.search(r'\b(snow|snowy|winter|frozen|ice)\b', look) and desc.get('ground') not in ('air', 'water'):
            desc['ground'] = 'snow'
            desc['snow'] = True
    elif re.search(r'\b(dark|dim|power cut|blackout|abandoned|night)\b', look):
        desc['ambient'] = min(desc['ambient'], .45)
    return desc


INSIDE_LOOK = r"\b(?:inside(?=,| there| it | are | is | sit| stand| hang)|interior\b|indoors\b|in(?:side)? the (?:cabin|hut|shed|lodge)\b)"
HUT_TOOLS = r"\b(tool|tools|toolbox|toolboxes|maintenance|workshop|repair|spare parts|gear|engine|machinery)\b"


def indoor_of(place):
    """The indoor template for a place whose look describes its inside: the best indoor match, else a workshop for a
    place full of tools, else a cosy room."""
    look = _norm(VIEW_CLAUSE.sub(' ', str(place.get('look', ''))))
    head = _norm(f"{place.get('name', '')} {place.get('id', '').replace('_', ' ')}")
    best, score = None, 0.
    for key, tpl in TEMPLATES.items():
        if tpl.get('out'):
            continue
        s = _score(tpl, head, look)
        if s > score:
            best, score = key, s
    if best and score >= 1:
        return best
    return 'hut' if re.search(HUT_TOOLS, look) or re.search(r'\b(hut|cabin|lodge|shed)\b', head) else 'living'


WORLD_SNOW = r"\b(snow|snowy|ski|skiing|frozen|freezing|blizzard|winter|glacier|arctic|antarctic|ice field|avalanche|sub-zero|subzero)\b"
WORLD_NIGHT = r"\b(night|midnight|overnight|after dark|nightfall)\b"


def world_climate(desc, context):
    """One world for the whole video (26 Nov: the base station of a frozen mountain lift stood on green grass): a snowy
    story's open-air places lie in snow, a night story's skies are dark."""
    if not desc.get('out'):
        return desc
    ctx = str(context or '').lower()
    if re.search(WORLD_SNOW, ctx) and desc.get('ground') in ('grass', 'dirt', None):
        desc['ground'] = 'snow'
        desc['snow'] = True
    if re.search(WORLD_NIGHT, ctx) and not re.search(r"\b(morning|dawn|sunrise|day ?light|noon|afternoon)\b", ctx):
        desc['sky'] = 'night'
    return desc


OUT_LOOK = re.compile(r"\b(asphalt|road|roads|street ?lamps?|streetlights?|lamp ?posts?|sky|skies|stars|moon|grass|gravel|dirt|mud|driveway|porch|lawn|yard|"
                      r"sidewalk|pavement|curb|kerb|verge|bridge deck|river|sea|ocean|lake|water below|open air|outdoors|outside|horizon|trees|forest|field|"
                      r"parking|car park|rain|drizzle|wind|fence|hedge|traffic|cars|sun|sunlight|moonlight|cobblestones?|soil|crops?|vegetables?|"
                      r"apple trees?|fruit trees?|orchards?|fallen fruit|pastures?|meadows?|paddocks?|hay bales?|leafy greens|garden beds?)s?\b", re.I)


def outdoors(place):
    """True when the look describes open air (27 Nov: "A dark asphalt road ... under a flickering streetlamp" was drawn as a
    server room with a door, and "a porch light on a suburban driveway" as a living room)."""
    look = NEAR_CLAUSE.sub(' ', VIEW_CLAUSE.sub(' ', str(place.get('look', ''))))
    if re.search(INSIDE_LOOK, look, re.I):
        return False
    return len(set(m.lower() for m in OUT_LOOK.findall(look))) >= 2 or bool(re.search(r"\b(outdoors|open air|in the open)\b", look, re.I))


def outdoor_of(place, context=''):
    """The best outdoor template for a place, else a street."""
    look = _norm(VIEW_CLAUSE.sub(' ', str(place.get('look', ''))))
    head = _norm(f"{place.get('name', '')} {place.get('id', '').replace('_', ' ')}")
    ctx = _norm(VIEW_CLAUSE.sub(' ', context)) if context else ''
    best, score = None, 0.
    for key, tpl in TEMPLATES.items():
        if not tpl.get('out'):
            continue
        s = _score(tpl, head, look, ctx)
        if s > score:
            best, score = key, s
    return best if best and score >= 1 else 'street'


def plan_place(place, sentences=(), absent=(), seed=1, kind='long', context=''):
    """Everything the studio needs before drawing one place: the template (None: paint it), the named kit things and the
    nouns the kit cannot draw yet. A place no template names but the story's world does ("The Front Counter" in a post
    office story) is drawn as that world: one look for the whole video (26 Nov: a FLUX room among drawn ones broke it)."""
    tpl, score = match(place, context)
    chosen = str(place.get('drawn_as') or '')
    # what the place IS is the end of its name: "Maze Bus Stop" is a bus stop, not the maze
    head = _norm(' '.join(name_head(place)[-2:]))
    # 30 Nov check video: "a white tent in a gap in the corn" and "a yellow bus beside a shelter" scored 4.5 for the corn maze
    # from their looks and the bus stop was drawn as corn; only the place's own NAME saying another template beats the writer
    if chosen in TEMPLATES and chosen != tpl and not (tpl and _score(TEMPLATES[tpl], head, head) >= 3 and _score(TEMPLATES[chosen], head, head) < 3):
        # 30 Nov: the writer picks the drawable place itself (a bike shop's counter was matched as an office, a pool's
        # equipment bay as a storeroom); the words still win when the place's own name says it plainly
        tpl, score = chosen, max(score, 3.)
    if not tpl or score < 1.5:
        world = world_of(context)
        look = _norm(VIEW_CLAUSE.sub(' ', str(place.get('look', ''))))
        if world and not (tpl and TEMPLATES[tpl].get('out') and score >= 1.5) and not outdoors(place) and not re.search(r'\b(sky|outdoors|open air|crater|desert|space)\b', look):
            tpl, score = world, max(score, 1.)
    if not tpl:
        return dict(template=None)
    if tpl == 'corridor' and world_of(context) in HOMES:
        tpl = 'hallway_home'
    if tpl and not TEMPLATES[tpl].get('out') and outdoors(place):
        tpl, score = outdoor_of(place, context), max(score, 1.5)
    if tpl and TEMPLATES[tpl].get('out') and re.search(INSIDE_LOOK, str(place.get('look', '')), re.I):
        tpl, score = indoor_of(place), max(score, 1.5)      # 26 Nov: "The Maintenance Hut ... Inside, there are shelves" was drawn as a snowy slope
    out = bool(TEMPLATES[tpl].get('out'))
    texts = [place.get('look', '')] + list(sentences)
    named = kinds_in(' '.join(texts), out=out)
    if tpl != 'bathroom':
        # a toilet the story only mentions ("you were mopping the toilets") is not in the departure hall (28 Nov)
        own = kinds_in(str(place.get('look', '')), out=out)
        named = [k for k in named if k not in ('toilet', 'shower', 'bathtub', 'sink_counter') or k in own]
    if 'lion_statue' in named and 'statue' in named:
        named.remove('statue')          # "a golden statue" and "the Golden Lion" are the same one (28 Nov)
    # what the place's own look names comes first when only ten fit (29 Nov wedding: "a steel hotel kitchen with big
    # stoves" had no stove because the story's sentences named ten other things before it)
    own_look = kinds_in(str(place.get('look', '')), out=out)
    named = [k for k in own_look if k in named] + [k for k in named if k not in own_look]
    missing = unknown_nouns(texts)
    return dict(template=tpl, score=score, named=named[:10], missing=missing)
